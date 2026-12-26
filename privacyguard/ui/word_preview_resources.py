# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Private, in-process WebEngine resources for each Word preview session."""

from pathlib import Path
from uuid import uuid4

from PyQt6.QtCore import QBuffer, QByteArray, QFile, QIODevice, QUrl
from PyQt6.QtWebEngineCore import (
    QWebEnginePage, QWebEngineProfile, QWebEngineSettings, QWebEngineUrlRequestInterceptor,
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


def stop_word_preview(window):
    """Stop callbacks and release buffers before pages and the profile go away."""
    from PyQt6 import sip
    for name in ("word_preview", "word_preview_replaced"):
        view = getattr(window, name, None)
        if view is not None and not sip.isdeleted(view):
            view.stop()
            view.page().setWebChannel(None)
    resources = getattr(window, "_word_preview_resources", None)
    if resources is not None and not sip.isdeleted(resources):
        resources.clear()


def install_word_preview_pages(app, *views):
    profile = QWebEngineProfile(app)
    resources = WordPreviewResources(profile)
    profile.installUrlSchemeHandler(SCHEME, resources)
    resources.request_interceptor = _OfflinePreviewRequests(profile)
    profile.setUrlRequestInterceptor(resources.request_interceptor)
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
