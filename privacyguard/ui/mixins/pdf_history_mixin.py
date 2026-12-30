# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""PDF 工作版本、撤销与延迟写入的会话草稿。"""
from datetime import datetime

import fitz
from PyQt6.QtCore import QTimer
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import QMessageBox

from privacyguard.session_store import SessionStore, finish_draft
from privacyguard.ui import watermark_review
from privacyguard.utils import pdf_workspace
from privacyguard.utils.helpers_pdf import push_undo_snapshot, snapshot_page_data
from privacyguard.utils.logger import get_logger
from privacyguard.utils.pdf_owner import retire_pdf_worker
from privacyguard.utils.scan_state import advance_generation, document_busy
from .review_mixin import ReviewMixin

logger = get_logger("history")


def _move_history(window, *, redo):
    """cp83: 只有目标版本验证并恢复成功后，才将前一版本移至另一栈。"""
    if document_busy(window):
        window._set_info_bar_message("文档正在处理，请稍候再操作。")
        return
    if getattr(window, "word_doc", None) is not None:
        return window.word_review_undo(redo=True) if redo else window.word_review_undo()
    source, destination = window._undo_stack, window._redo_stack
    if redo:
        source, destination = destination, source
    depth = 1 if redo else 2
    if len(source) < depth:
        return
    target = source[-depth]
    if (getattr(window, "_extract_active", False) and any(window._extract_segments or ())
            and target.get("_layout_generation") != getattr(window, "_document_generation", None)):
        window._set_info_bar_message("这一步会改变提取来源。请先保存提取结果并退出提取，再撤销或恢复。")
        return
    if not window._apply_snapshot(target):
        return
    push_undo_snapshot(destination, source.pop(), window._UNDO_MAX)
    window._refresh_undo_redo_buttons()
    window._sweep_undo_spill_files()
    window._set_info_bar_message("↷ 已恢复到上一步" if redo else "↶ 已撤销上一步")


class PdfHistoryMixin:
    """工作台提供 doc、file_path、page_data、temp_manager 和当前页、书签、复核状态。
    在 PDF 所在线程调用。宿主负责 render_view、网格/搜索缓存和信息栏，
    Word 复核继续使用独立的 word_review_undo 和 refresh_word_review_buttons。
    """

    def _init_pdf_history(self):
        self._undo_baseline = None
        self._draft_unresolved = False
        # cp83: 撤销/恢复状态快照栈（全文档统一，深 20）
        self._undo_stack = []
        self._redo_stack = []
        self._UNDO_MAX = 20
        # v40.1.4（F2 内存）：结构快照字节流的内存预算（192MB）。超预算时最旧的
        # 字节流落盘（mkstemp 0600），撤销时读回——大 PDF 撤销栈不再 GB 级驻留。
        self._UNDO_BYTES_BUDGET = 192 * 1024 * 1024
        self._undo_spill_files = set()  # 落盘文件注册表（清扫用）
        self._restoring_snapshot = False  # 重入守卫：恢复快照时不再捕捉
        # cp88: 会话草稿（防崩溃/误关丢进度）：5s 节流自动保存
        self._session_store = SessionStore()
        self._draft_timer = QTimer(self)
        self._draft_timer.setSingleShot(True)
        self._draft_timer.setInterval(5000)
        self._draft_timer.timeout.connect(self._flush_session_draft)
        self._draft_pdf_bytes_pending = False  # 结构变更待写字节流标记

    # === cp83: 撤销/恢复 ===

    def _build_undo_snapshot(self, structural, *, prepared=None):
        """cp83: 构造一份当前状态快照。structural=True 时含 doc 字节流。

        安全审计 v40.1.4（S1）：mask-only 快照（structural=False）继承栈中最近
        结构快照的 pdf_bytes 引用——遮罩变更必然发生在某次结构快照之后、下一次
        结构变更之前，字节引用与当时 doc 结构严格一致。此前 mask-only 快照不带
        字节流，撤销跨结构快照落到 mask-only 快照时 doc 保持新结构而 page_data
        回到旧结构（页数不齐/遮罩整体错位一页，错遮+漏遮）。bytes 不可变，
        引用复用零拷贝、零额外内存。
        """
        pdf_bytes = None
        inherited = {"_layout_generation": getattr(self, "_document_generation", 0)}
        if structural and self.doc is not None and not self.doc.is_closed:
            try:
                new_bytes = prepared if prepared is not None else self.doc.tobytes(encryption=fitz.PDF_ENCRYPT_KEEP)
            except Exception as e:
                logger.error("[cp83] doc.tobytes 失败: %s", type(e).__name__)
                new_bytes = None
            # P2 内存优化：若与栈顶快照字节流完全相同（长度预检 O(1) 后才 memcmp），
            # 复用同一引用，避免大 PDF 下最多 20 份重复字节流驻留。
            if new_bytes is not None and self._undo_stack:
                prev_bytes = self._undo_stack[-1].get("pdf_bytes")
                if (prev_bytes is not None and len(prev_bytes) == len(new_bytes)
                        and prev_bytes == new_bytes):
                    pdf_bytes = prev_bytes
                else:
                    pdf_bytes = new_bytes
            else:
                pdf_bytes = new_bytes
        elif not structural and self._undo_stack:
            # F2: 只能继承上一版本的快照，包括已落盘的整组引用。
            previous = self._undo_stack[-1]
            pdf_bytes = previous.get("pdf_bytes")
            inherited = {k: previous[k] for k in ("pdf_spill_path", "spill_digest", "_layout_generation") if k in previous}
        return {
            **inherited,
            "page_data": snapshot_page_data(self.page_data),
            "pdf_bytes": pdf_bytes,
            "current_page": self.current_page,
            "page_count": len(self.doc),
            "processed_pages": sorted(getattr(self, "_ocr_processed_pages", ())),
            "targeted_incomplete": bool(getattr(self, "_targeted_incomplete", False)),
            "bookmarks": pdf_workspace.bookmark_state(self),
            "pdf_modified": getattr(self, "_pdf_modified", False),
        }

    def _capture_undo_state(self, structural=False, *, prepared=None):
        """cp83: 变更完成后压入快照，清空 redo 栈。

        重入守卫：_apply_snapshot 期间产生的变更不再捕捉。
        仅 PDF 模式（self.doc 存在）生效。
        """
        if self._restoring_snapshot or self.doc is None:
            return
        watermark_review.dismiss(self)
        if structural:
            advance_generation(self)
            ReviewMixin.invalidate_pdf_positions(self)
        snap = (self._build_undo_snapshot(structural) if prepared is None else
                self._build_undo_snapshot(structural, prepared=prepared))
        push_undo_snapshot(self._undo_stack, snap, self._UNDO_MAX)
        self._redo_stack.clear()
        self._refresh_undo_redo_buttons()
        # v40.1.4（F2）：压栈后做内存预算检查 + 落盘文件清扫（淘汰快照的文件删除）
        self._spill_oversized_undo_bytes()
        self._sweep_undo_spill_files()
        # cp88: 遮罩变更后节流写会话草稿；结构变更（旋转/插入/删除页）不可重建，
        # 按 Spec 立即落盘字节流（不等节流窗口，避免崩溃窗口内丢结构快照）
        if structural:
            self._draft_pdf_bytes_pending = True
            self._draft_timer.stop()
            # v40.1.4（性能 #8）：复用快照刚算出的字节流——此前这里会让
            # _flush_session_draft 再做一次 doc.tobytes() 全档序列化
            #（同一变更两次 tobytes + 主线程同步写盘，大文档冻结 0.5-1s）。
            self._flush_session_draft(pdf_bytes=snap.get("pdf_bytes"))
        else:
            self._draft_timer.start()

    def _spill_oversized_undo_bytes(self):
        """v40.1.4（F2 内存）：撤销栈字节流总量超预算时，把最旧的结构字节流落盘。

        mask-only 快照与结构快照共享同一 bytes 引用（S1 修复），故按"引用身份"
        整组转换：同引用的全部快照一并改为磁盘路径，内存才真正释放。
        落盘走 tempfile.mkstemp（POSIX 0600），最近 2 组字节流始终常驻内存，
        保证近期撤销步骤零磁盘 IO。
        """
        try:
            budget = getattr(self, "_UNDO_BYTES_BUDGET", 192 * 1024 * 1024)
            groups = {}   # id(bytes) -> {"bytes": bytes, "snaps": [snap...]}
            order = []    # 首次出现顺序（undo 栈底 → 栈顶 → redo 栈）
            for snap in pdf_workspace.history_snapshots(self):
                b = snap.get("pdf_bytes")
                if b is None:
                    continue
                key = id(b)
                if key not in groups:
                    groups[key] = {"bytes": b, "snaps": []}
                    order.append(key)
                groups[key]["snaps"].append(snap)
            total = sum(len(g["bytes"]) for g in groups.values())
            if total <= budget or len(order) <= 2:
                return
            import hashlib
            spilled = 0
            for key in order:
                if total <= budget or len(order) - spilled <= 2:
                    break
                g = groups[key]
                try:
                    path = self.temp_manager.create_temp_file(suffix=".pdf", content=g["bytes"])
                    digest = hashlib.sha256(g["bytes"]).hexdigest()
                except OSError:
                    continue  # 写盘失败保底留在内存（宁可占内存不丢撤销能力）
                for snap in g["snaps"]:
                    snap["pdf_bytes"] = None
                    snap["pdf_spill_path"] = path
                    snap["spill_digest"] = digest
                self._undo_spill_files.add(path)
                total -= len(g["bytes"])
                spilled += 1
        except Exception as e:
            logger.warning("[undo] 快照落盘检查失败: %s", type(e).__name__)

    def _sweep_undo_spill_files(self):
        """删除不再被任何快照引用的落盘文件（栈淘汰/清栈/重置后调用）。"""
        registry = getattr(self, "_undo_spill_files", None)
        if not registry:
            return
        referenced = {snap["pdf_spill_path"] for snap in pdf_workspace.history_snapshots(self)
                      if snap.get("pdf_spill_path")}
        for p in list(registry - referenced):
            if self.temp_manager.release_file(p):
                registry.discard(p)

    def _seed_undo_baseline(self):
        """cp83: 打开文档/扫描完成后压入基线快照（保证首次撤销有底）。"""
        if self.doc is None:
            return
        pdf_workspace.reset_history(self, self._build_undo_snapshot(structural=True))

    def _apply_snapshot(self, snap, *, disk=False, data=None):
        """cp83: 先整体验证，成功以后才切换活动文档。"""
        try:
            prepared = pdf_workspace.validate_restore(self, snap, disk=disk, data=data)
        except Exception as exc:
            logger.warning("[cp83] 快照未恢复: %s", type(exc).__name__)
            QMessageBox.warning(self, "未恢复脱敏进度",
                                "页面副本缺失、已损坏或与遮罩不匹配。没有套用旧遮罩，原有记录已保留。")
            return False
        advance_generation(self)
        watermark_review.dismiss(self)
        self._restoring_snapshot = True
        try:
            previous = self.doc
            self.doc, self.page_data, self.current_page, self._ocr_processed_pages, bookmarks = prepared
            self._targeted_incomplete = bool(snap.get("targeted_incomplete", False))
            self._pdf_modified = bool(snap.get("pdf_modified", False))
            if previous is not self.doc:
                previous.close()
            self._invalidate_grid_cache()
            self._search_ocr_cache.clear()
            self._refresh_derived_state_after_restore()
            pdf_workspace.restore_bookmarks(self, bookmarks)
            if hasattr(self, "btn_save") and (self._pdf_modified or bookmarks or any(
                    p.get("ocr") or p.get("manual") or p.get("_pending") for p in self.page_data.values())):
                self.btn_save.setEnabled(True)
            if getattr(self, "page_view_mode", False):
                self._rebuild_page_grid()
            else:
                self.render_view()
        finally:
            self._restoring_snapshot = False
        if not disk:
            snap["_layout_generation"] = self._document_generation
            self._draft_pdf_bytes_pending = self._pdf_modified
            self._draft_timer.start()
        self._refresh_undo_redo_buttons()
        return True

    def _refresh_derived_state_after_restore(self):
        """v40.1.4 P2-1: 清除旧结构搜索结果，覆盖页与书签从快照准确恢复。"""
        ReviewMixin.invalidate_pdf_positions(self)
        self.grid_selected_pages = set()
        try:
            worker = getattr(self, "_search_worker", None)
            if worker is not None and worker.isRunning():
                worker.requestInterruption()
                retire_pdf_worker(worker)
            self._search_worker = None
        except Exception:
            pass

    def undo(self):
        return _move_history(self, redo=False)

    def redo(self):
        return _move_history(self, redo=True)

    def reset_document(self):
        """cp121: 重置文档——恢复到刚打开时的初始状态（清除所有遮罩与编辑）。

        _undo_baseline 是文档加载完成时 _seed_undo_baseline 压入的基线快照
        （无任何遮罩/编辑），恢复到它即可。恢复后重新 seed 栈（基线成为唯一快照），
        清空 redo，与刚打开文档时的状态完全一致。

        cp_bookmark: 书签栏的用户编辑（增删改/重命名）与手动框选全文遮罩触发的
        临时脱敏规则也一并清除——重新从 doc 读取原始 TOC 刷新面板，
        行为与"重新打开文档"完全一致。
        """
        if document_busy(self) or self.doc is None or not self._undo_stack:
            return
        if getattr(self, "_extract_active", False) and not self._confirm_discard_extraction():
            return
        # 弹出确认对话框（重置不可通过 redo 找回）
        revision = getattr(self, "_source_revision", None)
        reply = QMessageBox.question(
            self, "重置文档",
            "将清除当前文档的所有遮罩与编辑，恢复到刚打开时的状态。\n确定继续？",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No)
        if (reply != QMessageBox.StandardButton.Yes or document_busy(self)
                or getattr(self, "_source_revision", None) is not revision):
            return
        # v40.1.4（用户反馈）：重置 = 完整回到初始状态——先退出提取/截去模式，
        # 防止其持有的旧结构片段/预览在重置后错位
        if getattr(self, "_extract_active", False):
            try:
                if hasattr(self, "btn_extract"):
                    self.btn_extract.blockSignals(True)
                    self.btn_extract.setChecked(False)
                    self.btn_extract.blockSignals(False)
                self.exit_extract_mode()
            except Exception:
                pass
        if getattr(self, "_crop_active", False):
            try:
                if hasattr(self, "btn_crop"):
                    self.btn_crop.blockSignals(True)
                    self.btn_crop.setChecked(False)
                    self.btn_crop.blockSignals(False)
                self.exit_crop_mode()
            except Exception:
                pass
        baseline = getattr(self, "_undo_baseline", None) or self._undo_stack[0]
        if not self._apply_snapshot(baseline):
            return
        draft_note = finish_draft(self)

        # 重新 seed：基线成为唯一快照，清空 redo
        pdf_workspace.reset_history(self, baseline)
        # cp_bookmark: 重置书签状态——清临时脱敏规则 + 从 doc 重读原始 TOC 刷新面板
        # （等价于"重新打开文档"：用户的手动编辑 toc_edited / 全文遮罩临时脱敏全部丢弃；
        # v40.1.4 去掉 _toc_loaded 门控——面板存在即强制重读，杜绝残留被替换的标题）
        self._targeted_toc_rules = None
        # v40.1.4（用户反馈）：重置清"书签脱敏已应用"标志——显示计算
        # 据此回到原始标题（此前勾选还开着时重置后仍显示脱敏标题）
        self._bookmark_redact_applied = False
        if hasattr(self, "_load_pdf_toc"):
            try:
                self._load_pdf_toc()
            except Exception as e:
                logger.warning("[重置] 刷新书签面板失败: %s", type(e).__name__)
        # v40.1.4：导出按钮回落禁用（基线无修改），会话草稿一并清除
        # （否则崩溃恢复会把已重置掉的遮罩/结构草稿又带回来）
        if hasattr(self, "btn_save"):
            self.btn_save.setEnabled(False)
        self._set_info_bar_message("↺ 已重置到初始状态" + (" · " + draft_note if draft_note else ""))

    def _refresh_undo_redo_buttons(self):
        if document_busy(self):
            watermark_review.dismiss(self)
            for name in ("btn_undo", "btn_redo", "btn_reset"):
                if hasattr(self, name):
                    getattr(self, name).setEnabled(False)
            return
        if getattr(self, "word_doc", None) is not None:
            self.refresh_word_review_buttons()
            return
        """cp83/cp121: 按栈状态启用/禁用撤销/恢复/重置按钮。"""
        if hasattr(self, "btn_undo"):
            self.btn_undo.setEnabled(len(self._undo_stack) >= 2)
        if hasattr(self, "btn_redo"):
            self.btn_redo.setEnabled(bool(self._redo_stack))
        # cp121: 重置按钮——有文档且栈里不止基线（有可清除的编辑）时启用
        if hasattr(self, "btn_reset"):
            self.btn_reset.setEnabled(self.doc is not None and len(self._undo_stack) >= 2)

    # === cp88: 会话草稿（防丢进度） ===

    def _flush_session_draft(self, pdf_bytes=None):
        """cp88: 把当前遮罩进度写入草稿（轻量 JSON；结构变更时附带字节流）。

        v40.1.4（性能 #8）：pdf_bytes 可由调用方传入（_capture_undo_state 刚算出
        的快照字节流直接复用），避免同一变更做两次 doc.tobytes() 全档序列化。
        """
        if (getattr(self, "_draft_unresolved", False) or self.doc is None or not self.file_path or self.doc_type != 'pdf'
                or getattr(self, "_image_source", None) == self.file_path):
            return
        try:
            if getattr(self, "_source_revision", None) is not None:
                self._source_revision.verify()
            if pdf_bytes is None and self._draft_pdf_bytes_pending and not self.doc.is_closed:
                pdf_bytes = self.doc.tobytes(encryption=fitz.PDF_ENCRYPT_KEEP)
            c = self.current_color
            path = self._session_store.save_draft(
                self.file_path,
                snapshot_page_data(self.page_data),
                current_page=self.current_page,
                mask_color=(c.red(), c.green(), c.blue()),
                pdf_modified=getattr(self, "_pdf_modified", False),
                pdf_bytes=pdf_bytes,
                processed_pages=self._ocr_processed_pages,
                bookmarks=pdf_workspace.bookmark_state(self, disk=True),
                targeted_incomplete=getattr(self, "_targeted_incomplete", False),
            )
            if not path:
                self._draft_pdf_bytes_pending = self._pdf_modified
                self._set_info_bar_message("草稿未能更新，请另存当前文档。")
                return
            self._draft_pdf_bytes_pending = False
            self._session_store.prune_drafts(keep=20)
        except Exception as e:
            # 草稿保存失败不影响主流程
            logger.warning("[cp88] 草稿保存异常: %s", type(e).__name__)
            self._set_info_bar_message("草稿未能更新，请另存当前文档。")

    def _maybe_restore_session_draft(self):
        """cp88: 打开 PDF 后检查草稿，提示恢复/放弃。

        返回是否执行了恢复（供调用方决定是否重建撤销基线）。
        """
        try:
            draft, match = self._session_store.load_draft(self.file_path)
        except Exception as e:
            logger.warning("[cp88] 草稿读取异常: %s", type(e).__name__)
            self._draft_unresolved = True
            self._set_info_bar_message("未能读取旧草稿，已保留原记录。")
            return False
        if not draft:
            if hasattr(self._session_store, "has_draft") and self._session_store.has_draft(self.file_path):
                self._draft_unresolved = True
                QMessageBox.warning(self, "未恢复脱敏进度", "无法读取草稿，已保留原记录。请重新检查后另存。")
            return False
        try:
            total_masks, pending = pdf_workspace.draft_mask_count(draft)
            description = f"{total_masks} 处遮罩" + (f"，另有 {pending} 处待确认" if pending else "")
            saved_str = datetime.fromtimestamp(draft.get("saved_at", 0)).strftime("%m-%d %H:%M")
        except (TypeError, ValueError, OverflowError, OSError, AttributeError):
            self._draft_unresolved = True
            QMessageBox.warning(self, "未恢复脱敏进度", "草稿记录不完整，已保留原记录。")
            return False
        if total_masks + pending <= 0 and not draft.get("pdf_modified") and not draft.get("bookmarks"):
            return False
        if match != "exact":
            self._draft_unresolved = True
            QMessageBox.warning(self, "原件已变化", "旧草稿已保留，未套用旧位置。本次请重新检查并另存。")
            return False
        warn = ""
        reply = QMessageBox.question(
            self, "发现未完成的脱敏进度",
            f"检测到该文档未完成的脱敏进度（{description}，保存于 {saved_str}）。\n\n"
            f"是否恢复？{warn}",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.Yes)
        if reply != QMessageBox.StandardButton.Yes:
            draft_note = finish_draft(self)
            if draft_note:
                self._set_info_bar_message(draft_note)
            return False
        # 结构快照：先换 doc
        data = self._session_store.load_pdf_snap(self.file_path, draft) if draft.get("pdf_snap") else None
        if not self._apply_snapshot(draft, disk=True, data=data):
            self._draft_unresolved = True
            return False
        mc = draft.get("mask_color") or [0, 0, 0]
        try:
            self.current_color = QColor(int(mc[0]), int(mc[1]), int(mc[2]))
        except (ValueError, TypeError, IndexError):
            pass
        self.render_view()
        if pending:
            self.show_pending_review()
        self._set_info_bar_message(f"↩ 已恢复脱敏进度（{description}）")
        return True
