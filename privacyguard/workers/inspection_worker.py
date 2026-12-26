# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Optional current-page inspection; isolated document and lazy shared OCR."""
from PyQt6.QtCore import QThread, pyqtSignal


class InspectionWorker(QThread):
    result = pyqtSignal(int, list, str)
    failed = pyqtSignal(str)

    def __init__(self, pdf_bytes, page_index, parent=None):
        super().__init__(parent)
        self.pdf_bytes, self.page_index = pdf_bytes, page_index

    def run(self):
        try:
            import fitz
            from privacyguard.ocr.financial_candidates import collect_financial_candidates

            from privacyguard.utils.pdf_owner import owner_for
            doc = owner_for(self)
            try:
                doc.open(lambda: fitz.open(stream=self.pdf_bytes, filetype="pdf"))
                financial, note = [], ""
                try:
                    financial, limited = doc.page(self.page_index, lambda page: collect_financial_candidates(page))
                    if limited:
                        note = "账票补查达到上限，部分文字未检查。"
                except Exception:
                    note = "账票文字补查未完成，请手工复核。"
                if self.isInterruptionRequested():
                    candidates, status = [], "已取消，保留已找到的候选"
                else:
                    try:
                        from privacyguard.ocr.rapidocr import RapidOCREngine
                        from privacyguard.ocr.local_inspection import inspect_page

                        engine = RapidOCREngine()
                        if not engine.is_available():
                            raise RuntimeError("OCR unavailable")
                        candidates, status = inspect_page(
                            None, engine, self.isInterruptionRequested, read_page=lambda fn: doc.page(self.page_index, fn))
                    except Exception:
                        candidates, status = [], "小字和二维码补查未完成，请手工复核。"
            finally:
                doc.close()
            self.result.emit(self.page_index, financial + candidates, "\n".join(filter(None, (status, note))))
        except Exception as error:
            self.failed.emit("本页补查未完成（" + type(error).__name__ + "），请手工复核。")
