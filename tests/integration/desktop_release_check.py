# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Run once per QT_SCALE_FACTOR on a Windows or macOS desktop. Only synthetic inputs."""

import argparse
import faulthandler
import os
import sys
import tempfile
import webbrowser
from contextlib import ExitStack, chdir
from pathlib import Path
from unittest.mock import patch

import fitz
from PyQt6.QtCore import QEvent, QPointF, Qt
from PyQt6.QtGui import QDesktopServices, QFont, QMouseEvent
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QFileDialog, QMessageBox


def sample(path):
    with fitz.open() as doc:
        for number in (1, 2):
            page = doc.new_page(width=595, height=842)
            page.insert_text((170, 98), "授权委托书（示例）", fontsize=24, fontname="china-s")
            for y, text in [(200, "A. Retain this line"), (320, "B. Remove this line"),
                            (490, "DEMO"), (650, f"Page {number}")]:
                page.insert_text((100, y), text, fontsize=18)
        doc.save(path)


def reachable(w, button):
    assert button.isVisible() and button.isEnabled(), button.objectName()
    point = button.mapTo(w, button.rect().center())
    target = w.childAt(point)
    assert target == button or (target and button.isAncestorOf(target)), (button.objectName(), point)
    assert button.width() >= button.fontMetrics().horizontalAdvance(button.text())


def snap(w, output, name):
    QTest.qWait(120)
    image = w.grab()
    assert image.save(str(output / (name + ".png")))
    print(name, w.width(), w.height(), "DPR", image.devicePixelRatio(), flush=True)
    expected = (800, 600) if name.endswith("-small") else (1440, 900)
    assert (w.width(), w.height()) == expected, (name, w.size(), expected)
    assert image.deviceIndependentSize().toSize() == w.size(), (name, image.size(), w.size())
    if w.doc:
        for b in (w.btn_extract, w.btn_crop):
            reachable(w, b)
            assert not b.icon().isNull()
        assert w.canvas_left.isVisible()
    else:
        reachable(w, w.btn_idle_open)


def drag(w, start, end, preview=None):
    """Deliver a real canvas gesture without moving the host's desktop pointer."""
    c = w.canvas_left
    scale = c.zoom_scale
    a, b = [(QPointF(*p) * scale).toPoint() for p in (start, end)]
    for p in (a, b):
        assert w.childAt(c.mapTo(w, p)) == c, (p, c.size(), scale)
    QTest.mousePress(c, Qt.MouseButton.LeftButton, pos=a)
    event = QMouseEvent(QEvent.Type.MouseMove, QPointF(b), QPointF(c.mapToGlobal(b)),
                        Qt.MouseButton.NoButton, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
    QApplication.sendEvent(c, event)
    if preview:
        preview()
    QTest.mouseRelease(c, Qt.MouseButton.LeftButton, pos=b)
    QTest.qWait(120)
    return a.y() / scale, b.y() / scale


def check_pdf(w, output):
    from privacyguard.utils.helpers_pdf import _hit_rect

    w.fit_page()
    QTest.qWait(120)
    w.manual_replace_prompt = False
    w._sync_manual_replace_prompt_to_canvases()
    y0, y1 = drag(w, (90, 460), (170, 505))
    box = _hit_rect(w.page_data[0]["manual"][0])
    assert abs(box.top() - y0) < 0.01 and abs(box.bottom() - y1) < 0.01
    assert box.contains(QPointF(125, 480)) and not box.contains(QPointF(185, 480))
    snap(w, output, "mask")

    w.btn_extract.click()
    QTest.qWait(200)
    assert w._extract_active
    a, b = drag(w, (85, 390), (165, 570))
    region = w._extract_segments[0][0]
    assert abs(region["y_min"] - a) < 0.01 and abs(region["y_max"] - b) < 0.01
    snap(w, output, "extract")
    action = w.btn_result_export
    assert w.btn_save.isHidden()
    reachable(w, action)
    result = Path.cwd() / "region.pdf"
    with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.No) as ask, \
            patch.object(QFileDialog, "getSaveFileName", return_value=(str(result), "")) as save:
        action.click()
        assert ask.call_args.args[1] == "提取的是原文" and not save.called
        ask.return_value = QMessageBox.StandardButton.Yes
        action.click()
        assert w._extract_saved and result.is_file()
    with fitz.open(result) as extracted:
        text = extracted[0].get_text()
        assert len(extracted) == 1 and "DEMO" in text and "Remove" not in text
    w.resize(800, 600)
    snap(w, output, "extract-small")
    w.btn_crop.click()
    QTest.qWait(180)
    assert w._crop_active and not w._extract_active
    w.fit_page()
    snap(w, output, "crop-small")
    drag(w, (85, 266), (150, 365))
    assert w.doc[0].rect.height == 842
    w.resize(1440, 900)
    QTest.qWait(180)
    w.fit_page()
    QTest.qWait(180)
    with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes) as ask:
        low, high = drag(w, (85, 266), (150, 365), lambda: snap(w, output, "crop"))
        assert ask.call_args.args[1] == "确认截去"
    assert abs(w.doc[0].rect.height - (842 - high + low)) < 0.1
    moved = _hit_rect(w.page_data[0]["manual"][0])
    assert abs(moved.top() - (y0 - high + low)) < 0.1 and w.doc[1].rect.height == 842
    snap(w, output, "cropped")
    w.undo()
    QTest.qWait(120)
    assert w.doc[0].rect.height == 842 and _hit_rect(w.page_data[0]["manual"][0]) == box
    w.btn_crop.click()
    w.resize(800, 600)
    snap(w, output, "pdf-small")


def run(output, stack):
    backend = {"win32": "windows", "darwin": "cocoa"}[sys.platform]
    os.environ["QT_QPA_PLATFORM"] = backend
    for name in ("HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA", "TMPDIR", "TEMP", "TMP", "XDG_CONFIG_HOME"):
        folder = Path.cwd() / name
        folder.mkdir()
        os.environ[name] = str(folder)
    tempfile.tempdir = os.environ["TEMP"]
    root = str(Path(__file__).resolve().parents[2])
    sys.path.insert(0, root)
    # Resolve assets from the checkout while all working files live in the temporary home.
    stack.enter_context(patch.object(sys, "_MEIPASS", root, create=True))
    stack.enter_context(patch("privacyguard.utils.app_paths.default_config_path",
                              return_value=str(Path.cwd() / "config.json")))
    import main

    app = QApplication(["desktop-release-check"])
    app.setQuitOnLastWindowClosed(False)
    assert app.platformName() == backend
    print("Qt", backend, "scale", os.getenv("QT_SCALE_FACTOR", "1"),
          "screen", app.primaryScreen().availableGeometry(), flush=True)
    if sys.platform == "win32":
        font = QFont()
        font.setFamilies(["Segoe UI Variable", "Segoe UI", "Microsoft YaHei UI", "Microsoft YaHei", "Arial"])
        font.setPointSize(10)
        app.setFont(font)
    path = Path.cwd() / "demo.pdf"
    sample(path)
    original = path.read_bytes()
    external = stack.enter_context(patch.object(QDesktopServices, "openUrl", return_value=False))
    browser = stack.enter_context(patch.object(webbrowser, "open", return_value=False))
    for name in ("critical", "warning", "exec", "information", "question"):
        stack.enter_context(patch.object(QMessageBox, name, return_value=QMessageBox.StandardButton.No))
    w = main.MainWindow()
    w.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
    w.show()
    try:
        QTest.qWait(160)
        for width, height, view in [(800, 600, "home-small"), (1440, 900, "home")]:
            w.resize(width, height)
            snap(w, output, view)
        with patch.object(QFileDialog, "getOpenFileNames", return_value=([str(path)], "")):
            w.btn_idle_open.click()
        QTest.qWait(250)
        assert len(w.doc) == 2
        check_pdf(w, output)
        assert path.read_bytes() == original and not external.called and not browser.called
    finally:
        w._draft_timer.stop()
        # An earlier failure could have left unsaved synthetic fragments open.
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes):
            w.close()
        app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        QTest.qWait(150)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run without -O to keep assertions enabled")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    dest = parser.parse_args().output.resolve()
    dest.mkdir(parents=True, exist_ok=True)
    if any(dest.iterdir()):
        parser.error("Choose a new or empty output directory")
    faulthandler.enable()
    faulthandler.dump_traceback_later(120, exit=True)
    try:
        with tempfile.TemporaryDirectory(prefix="pg-desktop-") as work, chdir(work), ExitStack() as contexts:
            run(dest, contexts)
    finally:
        faulthandler.cancel_dump_traceback_later()
    print("Desktop checks passed")
