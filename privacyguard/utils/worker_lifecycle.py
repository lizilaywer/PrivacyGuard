# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Qt shutdown guard: never destroy a parent while its native threads run."""

from PyQt6 import sip
from PyQt6.QtCore import QThread, QTimer, Qt


def connect_current_worker(window, attribute, worker, signal, slot):
    """Ignore results already queued when a task or document was replaced."""
    revision = getattr(window, "_source_revision", None)
    generation = getattr(window, "_document_generation", 0)

    def deliver(*args):
        if (not getattr(window, "_closing", False)
                and getattr(window, attribute, None) is worker
                and getattr(window, "_source_revision", None) is revision
                and getattr(window, "_document_generation", 0) == generation):
            slot(*args)

    signal.connect(deliver, Qt.ConnectionType.QueuedConnection)


def defer_close_for_workers(window, event):
    running = [w for w in window.findChildren(QThread)
               if not sip.isdeleted(w) and w.isRunning()]
    if not running:
        return False
    window._closing = True
    event.ignore()
    window.setEnabled(False)
    from .pdf_owner import retire_pdf_worker
    for worker in running:
        worker.requestInterruption()
        retire_pdf_worker(worker)
        # Retain QObject destruction and finished/deleteLater connections.
        # Queued document callbacks check _closing and the job generation.
        if hasattr(worker, "provide_error_decision"):
            worker.provide_error_decision("stop")
    QTimer.singleShot(100, window.close)
    return True
