# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Keep the native PDF engine on its owning thread throughout a GUI job.

A task posts a single, bounded operation at a time. Results are ordinary
Python / Qt values or copied pixels. No live page, pixmap, or document is
passed to a worker. Synchronous tools use the identical operations inline.
"""

from concurrent.futures import CancelledError, Future
from threading import Lock, get_ident

from PyQt6.QtCore import QObject, Qt, pyqtSignal, pyqtSlot


class PdfOwner(QObject):
    _requested = pyqtSignal(object, object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._owner = get_ident()
        self._guard = Lock()
        self._retired = False
        self._pending = None
        self._document = None
        self._requested.connect(self._execute, Qt.ConnectionType.QueuedConnection)

    @pyqtSlot(object, object)
    def _execute(self, result, operation):
        if not result.set_running_or_notify_cancel():
            return
        try:
            value = operation()
        except BaseException as error:
            # Drop native frames here, before resolving the request. A saved
            # traceback could retain a Page until GC runs on the OCR thread.
            if isinstance(error, InterruptedError):
                result.set_exception(InterruptedError())
            else:
                result.set_exception(RuntimeError(type(error).__name__))
        else:
            result.set_result(value)

    def call(self, operation):
        """Dispatch synchronously from a worker, never wait on the GUI thread."""
        if get_ident() == self._owner:
            if self._retired:
                raise InterruptedError
            return operation()
        with self._guard:
            if self._retired:
                raise InterruptedError
            if self._pending is not None:
                raise RuntimeError("PDF operation already pending")
            result = Future()
            self._pending = result
            self._requested.emit(result, operation)
        try:
            return result.result()
        except CancelledError:
            raise InterruptedError from None
        finally:
            with self._guard:
                self._pending = None

    def open(self, opener):
        def load():
            if self._document is not None:
                raise RuntimeError("PDF already open")
            self._document = opener()

        self.call(load)

    def read(self, operation):
        return self.call(lambda: operation(self._document))

    def page(self, index, operation):
        return self.read(lambda doc: operation(doc[index]))

    def __len__(self):
        return self.read(len)

    def _release(self):
        doc, self._document = self._document, None
        if doc is not None:
            doc.close()

    def close(self):
        try:
            self.call(self._release)
        except InterruptedError:
            # retire() has already detached the document on the owner thread.
            pass

    def retire(self):
        """Called on the owner thread before any GUI wait or window shutdown."""
        if get_ident() != self._owner:
            raise RuntimeError("Wrong PDF owner")
        with self._guard:
            self._retired = True
            if self._pending is not None:
                self._pending.cancel()
        self._release()


def start_pdf_worker(worker):
    """Attach on the GUI thread before QThread.start(), not from run()."""
    worker._pdf_owner = PdfOwner(worker)
    worker.start()


def owner_for(worker):
    owner = getattr(worker, "_pdf_owner", None)
    return owner if owner is not None else PdfOwner()


def retire_pdf_worker(worker):
    owner = getattr(worker, "_pdf_owner", None)
    if owner is not None:
        owner.retire()
