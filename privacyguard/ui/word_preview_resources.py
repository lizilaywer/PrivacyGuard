# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Private, in-process WebEngine resources for each Word preview session."""

from pathlib import Path
from uuid import uuid4
from weakref import ref

from PyQt6 import sip
from PyQt6.QtCore import QBuffer, QByteArray, QFile, QIODevice, QObject, Qt, QTimer, QUrl
from PyQt6.QtWebEngineWidgets import QWebEngineView
from PyQt6.QtWidgets import QApplication
from PyQt6.QtWebEngineCore import (
    QWebEngineLoadingInfo, QWebEnginePage, QWebEngineProfile, QWebEngineSettings, QWebEngineUrlRequestInterceptor,
    QWebEngineUrlRequestJob, QWebEngineUrlScheme, QWebEngineUrlSchemeHandler,
)

SCHEME = b"pgword"
SCHEME_TEXT = SCHEME.decode("ascii")
_IMAGE_TYPES = {
    ".png": b"image/png", ".jpg": b"image/jpeg", ".gif": b"image/gif",
    ".tiff": b"image/tiff", ".bmp": b"image/bmp", ".webp": b"image/webp",
    ".svg": b"image/svg+xml",
}


def register_preview_scheme():
    if not QWebEngineUrlScheme.schemeByName(SCHEME).name():
        scheme = QWebEngineUrlScheme(SCHEME)
        scheme.setSyntax(QWebEngineUrlScheme.Syntax.Host)
        scheme.setFlags(QWebEngineUrlScheme.Flag.SecureScheme)
        QWebEngineUrlScheme.registerScheme(scheme)


class WordPreviewResources(QWebEngineUrlSchemeHandler):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.clear()

    def clear(self):
        self._host = uuid4().hex
        self._root = None
        self._documents = {}
        self._images = {}

    def begin(self, directory):
        self.clear()
        self._root = Path(directory).resolve()

    def add_image(self, name):
        if (self._root is None or Path(name).name != name
                or Path(name).suffix not in _IMAGE_TYPES):
            return False
        self._images["/" + name] = self._root / name
        return True

    def document_url(self, panel):
        return QUrl(f"{SCHEME_TEXT}://{self._host}/{panel}.html")

    def set_document(self, panel, html):
        url = self.document_url(panel)
        self._documents[url.path()] = QByteArray(html.encode("utf-8"))
        return url

    def contains(self, url):
        return (url.scheme() == SCHEME_TEXT and url.host() == self._host
                and not url.hasQuery() and not url.userInfo() and url.port() == -1)

    def is_document(self, url):
        return self.contains(url) and url.path() in self._documents

    def requestStarted(self, job):
        url = job.requestUrl()
        if job.requestMethod() != b"GET" or not self.contains(url):
            job.fail(QWebEngineUrlRequestJob.Error.RequestDenied)
            return
        document = self._documents.get(url.path())
        if document is not None:
            buffer = QBuffer(job)
            buffer.setData(document)
            buffer.open(QIODevice.OpenModeFlag.ReadOnly)
            job.reply(b"text/html", buffer)
            return
        image = self._images.get(url.path())
        if image is not None and not image.is_symlink() and image.is_file():
            file = QFile(str(image), job)
            if file.open(QIODevice.OpenModeFlag.ReadOnly):
                job.reply(_IMAGE_TYPES[image.suffix], file)
                return
        job.fail(QWebEngineUrlRequestJob.Error.UrlNotFound)


class _OfflinePreviewRequests(QWebEngineUrlRequestInterceptor):
    def interceptRequest(self, info):
        url = info.requestUrl()
        if (url.scheme() not in {SCHEME_TEXT, "about", "data"}
                and url.toString() != "qrc:///qtwebchannel/qwebchannel.js"):
            info.block(True)


class _WordPreviewPage(QWebEnginePage):
    def __init__(self, profile, resources, view):
        super().__init__(profile, view)
        self._resources = resources

    def acceptNavigationRequest(self, url, _nav_type, is_main_frame):
        return is_main_frame and (url.toString() == "about:blank" or self._resources.is_document(url))


class WordPreviewLoad(QObject):
    """Observe one panel. Only the current in-memory document may finish or retry."""

    FAILED = "Word 预览未加载成功。请重新打开文件后再复核和导出。"

    def __init__(self, window, panel, page):
        super().__init__(page)
        self._window = ref(window)
        self._original = panel == "original"
        self._panel = panel
        self._url = QUrl()
        self._pending = False
        self._attempted = False
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._retry)
        page.loadingChanged.connect(self._changed)
        page.renderProcessTerminated.connect(self._stopped)

    def load(self, content):
        resources = self._window()._word_preview_resources
        url = resources.document_url(self._panel)
        page = self.parent()
        if url != self._url:
            self._url = url
            self._timer.stop()
            self._attempted = False
        elif self._timer.isActive() or (page.isLoading() and page.requestedUrl() == url):
            return
        self._pending = True
        page.load(resources.set_document(self._panel, content or ""))

    def _current(self):
        w = self._window()
        if (w is None or sip.isdeleted(w) or sip.isdeleted(self) or getattr(w, "_closing", False) or not w.word_doc
                or (not self._original and not w.word_compare_mode)
                or not w._word_preview_resources.is_document(self._url)):
            return None
        target = w._word_preview_target_source_path if self._original else w._word_replaced_target_source_path
        return w if target and target == w.file_path else None

    def _ready(self, w):
        return w._word_preview_ready if self._original else w._word_replaced_ready

    def _finish(self, w, ok):
        self._pending = False
        if self._original:
            w._on_word_preview_load_finished(ok)
        else:
            w._on_word_replaced_load_finished(ok)
        if not ok:
            w._set_info_bar_message(self.FAILED)
        elif (w.info_bar_message == self.FAILED and w._word_preview_ready
              and (not w.word_compare_mode or w._word_replaced_ready)):
            w._clear_info_bar_message()

    def _changed(self, info):
        if not self._pending or info.url() != self._url:
            return
        w = self._current()
        statuses = QWebEngineLoadingInfo.LoadStatus
        if w is not None and info.status() in (statuses.LoadSucceededStatus, statuses.LoadFailedStatus):
            self._finish(w, info.status() == statuses.LoadSucceededStatus)

    def dom_loaded(self, url):
        # Qt may coalesce two navigations and report success for about:blank
        # alone. The page's own load event must agree with the current Qt URL.
        if not self._pending or url != self._url.toString():
            return
        w = self._current()
        if w is not None and self.parent().url() == self._url:
            self._finish(w, True)

    def _stopped(self, reason, _code):
        status = QWebEnginePage.RenderProcessTerminationStatus
        if reason == status.NormalTerminationStatus or self._timer.isActive():
            return
        w = self._current()
        page = self.parent()
        if w is None or self._url not in (page.requestedUrl(), page.url()):
            return
        if (not self._pending or self._ready(w) or self._attempted
                or reason not in (status.CrashedTerminationStatus, status.AbnormalTerminationStatus)):
            self._finish(w, False)
            return
        self._pending = False
        self._attempted = True
        self._timer.start(180)

    def _retry(self):
        w = self._current()
        if w is None or self._ready(w):
            return
        page = self.parent()
        if self._url not in (page.requestedUrl(), page.url()):
            self._finish(w, False)
            return
        self._pending = True
        page.load(self._url)


def clear_word_view(view):
    """Only navigate away from a real document. A fresh view is already empty."""
    page = view.page()
    blank = QUrl("about:blank")
    if any(not url.isEmpty() and url != blank for url in (page.url(), page.requestedUrl())):
        view.stop()
        view.load(blank)


def stop_word_preview(window):
    """Stop callbacks and release buffers before pages and the profile go away."""
    for name in ("word_preview", "word_preview_replaced"):
        view = getattr(window, name, None)
        if view is not None and not sip.isdeleted(view):
            view.stop()
            view.page().setWebChannel(None)
    resources = getattr(window, "_word_preview_resources", None)
    if resources is not None and not sip.isdeleted(resources):
        resources.clear()


def ensure_word_views(window):
    """Create both pages together, before replacing the validated workspace."""
    if window.word_preview is not None:
        return
    views = []
    try:
        for layout in (window.original_panel_layout, window.replaced_panel_layout):
            view = QWebEngineView(layout.parentWidget())
            views.append(view)
            view.hide()
            layout.addWidget(view)
        views[1].setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
        resources = install_word_preview_pages(QApplication.instance(), *views,
                                               resources=window._word_preview_resources)
        if window._word_preview_resources is None:
            window.destroyed.connect(resources.parent().deleteLater)
            window._word_preview_resources = resources
        loads = {name: WordPreviewLoad(window, name, view.page())
                 for name, view in zip(("original", "replaced"), views)}
    except Exception:
        for view in views:
            view.deleteLater()
        raise
    window._word_loads = loads
    window.word_preview, window.word_preview_replaced = views


def reset_word_views(window, *, keep):
    """Retain pages for adjacent Word documents only. Detach callbacks before release."""
    if not keep:
        window._word_loads = {}
    for name in ("word_preview", "word_preview_replaced"):
        view = getattr(window, name, None)
        if view is None or sip.isdeleted(view):
            continue
        view.hide()
        if keep:
            clear_word_view(view)
        else:
            view.page().setWebChannel(None)
            view.stop()
            view.deleteLater()
            setattr(window, name, None)


def install_word_preview_pages(app, *views, resources=None):
    if resources is None:
        profile = QWebEngineProfile(app)
        resources = WordPreviewResources(profile)
        profile.installUrlSchemeHandler(SCHEME, resources)
        resources.request_interceptor = _OfflinePreviewRequests(profile)
        profile.setUrlRequestInterceptor(resources.request_interceptor)
    else:
        profile = resources.parent()
    for view in views:
        view.setPage(_WordPreviewPage(profile, resources, view))
        settings = view.settings()
        for attribute in (
            QWebEngineSettings.WebAttribute.LocalContentCanAccessFileUrls,
            QWebEngineSettings.WebAttribute.LocalContentCanAccessRemoteUrls,
            QWebEngineSettings.WebAttribute.JavascriptCanOpenWindows,
        ):
            settings.setAttribute(attribute, False)
    return resources
