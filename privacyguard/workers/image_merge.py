# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""
图片合并 Worker

v36.5: 模块化拆分，从 main.py 提取
"""

import os
from PyQt6.QtCore import QThread, pyqtSignal
import fitz
from privacyguard.utils.image_import import image_page
from privacyguard.utils.export_transaction import write_pdf_file


class ImageMergeWorker(QThread):
    """图片合并为PDF的后台线程"""
    finished_signal = pyqtSignal(str)
    progress_signal = pyqtSignal(int)
    error_signal = pyqtSignal(str)

    def __init__(self, image_paths, output_path, parent=None):
        super().__init__(parent)
        self.image_paths = image_paths
        self.output_path = output_path
        self._reservation = None
        if os.path.exists(output_path):
            info = os.lstat(output_path)
            self._reservation = info.st_dev, info.st_ino

    def run(self):
        """执行图片合并"""
        doc = None
        try:
            from privacyguard.utils.pdf_owner import owner_for
            doc = owner_for(self)
            doc.open(lambda: fitz.open())  # 创建新PDF

            total = len(self.image_paths)
            for i, img_path in enumerate(self.image_paths):
                # 安全修复: 支持取消（与 OCRWorker/WordWorker 一致）
                if self.isInterruptionRequested():
                    # P2: 取消时发 terminal signal（空路径），避免 UI 进度条/标志搁浅
                    self.finished_signal.emit("")
                    return

                try:
                    data, width, height = image_page(img_path)
                    def insert(pdf):
                        page = pdf.new_page(width=width, height=height)
                        page.insert_image(page.rect, stream=data, overlay=True)
                    doc.read(insert)

                    # 5. 进度更新
                    progress = int((i + 1) / total * 100)
                    self.progress_signal.emit(progress)

                except (IOError, OSError, ValueError) as e:
                    self.error_signal.emit(f"处理图片 {os.path.basename(img_path)} 失败: {str(e)}")
                    return

            # 6. 保存PDF
            doc.read(lambda pdf: write_pdf_file(pdf, self.output_path, self._reservation))
            doc.close()
            doc = None
            self.finished_signal.emit(self.output_path)

        except Exception as e:
            # cp118: 扩大为 Exception 兜底——PyMuPDF save 失败抛 FzErrorSystem 等
            # 自有异常，不在原 (IOError, OSError, ValueError, RuntimeError) 范围内，
            # 会导致异常穿透且 finally 外无 error_signal 通知用户。
            self.error_signal.emit(f"合并失败: {type(e).__name__}: {str(e)}")
        finally:
            # cp118: 确保 PyMuPDF Document 在任何路径下都被释放（不靠 GC），
            # 修复 doc.save() 抛异常或取消时 doc.close() 被跳过的资源泄漏
            if doc is not None:
                try:
                    doc.close()
                except Exception:
                    pass
