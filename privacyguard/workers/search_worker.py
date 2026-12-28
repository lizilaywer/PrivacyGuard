# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""全文搜索 Worker（从 main.py 提取）。

cp81: PDF 文字层 + 扫描页 OCR 全文搜索，支持取消与会话级 OCR 缓存。
"""

import fitz  # PyMuPDF

from PyQt6.QtCore import QThread, pyqtSignal

from privacyguard.utils.logger import get_logger

logger = get_logger("search_worker")


class DocSearchWorker(QThread):
    """cp81: 全文搜索 worker（PDF 文字层 + 扫描页 OCR）。

    - 输入 pdf_bytes 快照（doc.tobytes()）：与旋转/删页/去水印后的当前状态
      及页序一致，PDF 队列管理独立快照，后台只处理复制的像素和命中数据
    - 文字层页直接搜；无文字层（扫描页）查 ocr_cache，缺失才 RapidOCR 全页
      识别并回写缓存（会话级，二次搜索免重复识别）
    - 支持 requestInterruption() 取消
    """

    progress_signal = pyqtSignal(int, int)   # (当前页序, 总页数)
    # cp82: 命中信号末位携带高亮矩形 (x, y, w, h) display 坐标元组或 None
    hit_signal = pyqtSignal(int, str, str, str, object)  # (页码, 前段, 关键词, 后段, rect)
    finished_signal = pyqtSignal(int)        # 总命中数（取消时为已找到数）
    error_signal = pyqtSignal(str)

    def __init__(self, pdf_bytes, keyword, ocr_cache, parent=None, normalize=False):
        # v40.1.4 修复：补 parent 形参——main.py 调用点传 parent=self（防 GC 销毁
        # 运行中线程的微秒级竞态），此前模块层无此形参导致全文搜索构造即 TypeError。
        super().__init__(parent)
        self.pdf_bytes = pdf_bytes
        self.keyword = keyword
        # 会话级 OCR 文本缓存 dict 引用（页码 -> 识别文本）；GIL 下单键读写原子，
        # 主线程仅在 worker 结束后的下次搜索读取
        self.ocr_cache = ocr_cache
        self.normalize = normalize

    def _read_page(self, page, matcher, cached):
        # cp82: one text-layer read on the PDF owner, in display coordinates.
        from privacyguard.ocr.mixed_pdf import collect_embedded_image_clip_rects
        from privacyguard.utils.text_candidates import collect_search_hits
        results = []
        text = page.get_text() or ""
        wraps = []
        if text.strip():
            wraps = matcher.pdf(page)
            used = {}
            found_by_text = {}
            for _idx, before, value, after in collect_search_hits(text, self.keyword, self.normalize):
                if "\n" in text[_idx:_idx+len(value)]:
                    continue
                if value not in found_by_text:
                    found_by_text[value] = page.search_for(value) or []
                found = found_by_text[value]
                occurrence = used.get(value.casefold(), 0)
                used[value.casefold()] = occurrence+1
                rect = found[occurrence] if occurrence < len(found) else None
                if rect is not None and page.rotation:
                    rect = (rect * page.rotation_matrix).normalize()
                bounds = (rect.x0, rect.y0, rect.width, rect.height) if rect is not None else None
                results.append((before, value, after, bounds))
        image_clips = collect_embedded_image_clip_rects(page.get_text("dict"))
        scan = bool(image_clips or (not text.strip() and (cached or page.get_drawings())))
        # Process separate scans independently even without a text layer.
        return results, wraps, bool(image_clips), scan

    def run(self):
        from privacyguard.ocr.search_content import (bind_document_cache, bind_model_cache,
                                                     cache_result, ocr_search_regions)
        from privacyguard.utils.pdf_owner import owner_for
        from privacyguard.utils.text_candidates import collect_search_hits
        from privacyguard.utils.literal_keywords import compile_keyword_patterns
        from privacyguard.ocr.line_wrap import WrapMatcher
        from privacyguard.ocr.wrapped_search import (cached_wraps, consume_same_position,
                                                     search_bounds, wrap_results)
        from privacyguard.ocr.search_watermark import SearchSupplements, supplementary_hits
        doc = None
        total_hits = 0
        success = True
        incomplete_pages = []
        try:
            bind_document_cache(self.ocr_cache, self.pdf_bytes)
            doc = owner_for(self)
            doc.open(lambda: fitz.open(stream=self.pdf_bytes, filetype="pdf"))
            matcher = WrapMatcher(compile_keyword_patterns([self.keyword]), normalize=self.normalize)
            engine = None
            model_bound = False
            total = len(doc)
            for i in range(total):
                if self.isInterruptionRequested():
                    break
                self.progress_signal.emit(i+1, total)
                try:
                    hits, wraps, mixed, scan = doc.page(i, lambda page: self._read_page(page, matcher, i in self.ocr_cache))
                except InterruptedError:
                    raise
                except Exception:
                    incomplete_pages.append(i+1)
                    continue
                for before, value, after, bounds in hits:
                    self.hit_signal.emit(i, before, value, after, bounds)
                    total_hits += 1
                extras, seen = (), []
                if scan:
                    try:
                        if not model_bound:
                            bind_model_cache(self.ocr_cache)
                            model_bound = True
                        cached = self.ocr_cache.get(i)
                        if cached is None:
                            if engine is None:
                                from privacyguard.ocr.rapidocr import RapidOCREngine
                                engine = RapidOCREngine()
                            if not engine.is_available():
                                raise RuntimeError("OCR unavailable")
                            regions, issues = [], []
                            supplements = SearchSupplements()
                            ocr_text, spans = ocr_search_regions(
                                None, engine, mixed, self.isInterruptionRequested, regions, issues,
                                read_page=lambda fn: doc.page(i, fn), supplements=supplements)
                            if self.isInterruptionRequested():
                                raise InterruptedError()
                            cached = {"text": ocr_text, "spans": spans, "mixed": mixed, "regions": regions}
                            if supplements.records:
                                cached["supplements"] = supplements.records
                            if issues:
                                incomplete_pages.append(i+1)
                            else:
                                cache_result(self.ocr_cache, i, cached)
                        text = cached.get("text", "") if isinstance(cached, dict) else str(cached)
                        if isinstance(cached, dict) and cached.get("supplements"):
                            extras = cached["supplements"]
                            # consume_same_position removes matched text-layer entries.
                            seen = [(bounds,) for _, _, _, bounds in hits if bounds]
                        for index, before, value, after in collect_search_hits(text, self.keyword, self.normalize):
                            if "\n" in text[index:index+len(value)]:
                                continue
                            bounds = search_bounds(cached, index, value)
                            if extras and bounds:
                                # Keep both positions even if the text layer wins.
                                seen.append((bounds,))
                            if consume_same_position(hits, value, bounds):
                                continue
                            self.hit_signal.emit(i, before, value, after, bounds)
                            total_hits += 1
                        wraps.extend(doc.call(lambda: cached_wraps(matcher, cached)))
                    except InterruptedError:
                        raise
                    except Exception:
                        incomplete_pages.append(i+1)
                if wraps:
                    for before, value, after, bounds in doc.call(lambda: list(wrap_results(wraps))):
                        self.hit_signal.emit(i, before, value, after, bounds)
                        total_hits += 1
                        if extras:
                            seen.append(bounds)
                if extras and not self.isInterruptionRequested():
                    try:
                        additions = supplementary_hits(
                            extras, matcher, self.keyword, self.normalize, seen, self.isInterruptionRequested, doc)
                    except InterruptedError:
                        raise
                    except Exception:
                        if i+1 not in incomplete_pages:
                            incomplete_pages.append(i+1)
                        continue
                    for hit in additions:
                        if self.isInterruptionRequested():
                            break
                        self.hit_signal.emit(i, *hit)
                        total_hits += 1
        except InterruptedError:
            pass
        except Exception as error:
            success = False
            self.error_signal.emit("搜索未完成（" + type(error).__name__ + "），请复核未检视的图片区域。")
        finally:
            if doc is not None:
                try:
                    doc.close()
                except Exception:
                    if success:
                        self.error_signal.emit("关闭搜索副本失败，请重新打开文档。")
                    success = False
        if success and incomplete_pages and not self.isInterruptionRequested():
            pages = "、".join(map(str, incomplete_pages[:8]))
            more = "等" if len(incomplete_pages) > 8 else ""
            self.error_signal.emit(f"第 {pages} {more}页部分内容未能检查。已保留 {total_hits} 处可定位结果，请人工复核。")
        elif success:
            self.finished_signal.emit(total_hits)
