# -*- coding: utf-8 -*-
# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""cp87(D2): 工具栏布局回归防护。

固化 cp84-86 修复的行为，防止"改一处挤一处"回归：
1. 溢出 → 强制 narrow 置位并触发重刷
2. 已置位再入 → 压 min 到屏幕上限
3. 跨屏（可用宽足够）→ 解除强制并重刷
4. 内容超窗口但屏幕够宽 → 抬 min + resize 拉宽兜底
全部用 QWidget stub + MethodType 绑定真实 MainWindow 方法（离屏可跑，
完整主窗口另由 test_pdf_navigation_gui 覆盖）。
"""
import os
import sys
import unittest
from types import MethodType, SimpleNamespace
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

try:
    from PyQt6.QtWidgets import QApplication, QWidget, QHBoxLayout, QPushButton
    import main as app_main
    _APP = QApplication.instance() or QApplication(["pg-tests"])  # 模块级持有，防 GC 后 QWidget 失效
    HAS_DEPS = True
except ImportError:
    HAS_DEPS = False


def _make_stub(content_width_each=300, count=6, avail_width=1000):
    """构造带真实 QHBoxLayout 的工具栏 stub。"""
    stub = QWidget()
    lay = QHBoxLayout()
    for _ in range(count):
        b = QPushButton("X")
        b.setFixedSize(content_width_each, 30)
        lay.addWidget(b)
    stub.setLayout(lay)  # layout 必须挂 widget，否则 sizeHint=0
    stub.toolbar_layout = lay
    stub._base_min_window_width = 1100
    stub._refresh_calls = []
    stub._refresh_toolbar_responsiveness = lambda: stub._refresh_calls.append(1)
    stub.screen = lambda: SimpleNamespace(
        availableGeometry=lambda: SimpleNamespace(width=lambda: avail_width))
    stub._enforce = MethodType(app_main.MainWindow._enforce_toolbar_min_width, stub)
    return stub


@unittest.skipUnless(HAS_DEPS, "PyQt6/main 不可用")
class TestToolbarOverflow(unittest.TestCase):
    def test_overflow_forces_narrow_once(self):
        stub = _make_stub(avail_width=1000)  # 内容 ~1800 > 1000
        stub._enforce()
        self.assertTrue(getattr(stub, "_toolbar_forced_narrow", False))
        self.assertEqual(len(stub._refresh_calls), 1)
        stub.deleteLater()

    def test_forced_reentry_clamps_to_screen(self):
        stub = _make_stub(avail_width=1000)
        stub._enforce()  # 置位
        stub._refresh_calls.clear()
        stub._enforce()  # 再入：不重刷，压 min 到 avail-20
        self.assertEqual(stub._refresh_calls, [])
        self.assertEqual(stub.minimumWidth(), 980)
        stub.deleteLater()

    def test_naturally_narrow_layout_keeps_forced_state_until_screen_fits(self):
        stub = _make_stub(avail_width=1000)
        self.addCleanup(stub.deleteLater)
        stub.toolbar = stub
        stub.current_ui_mode = "word"
        stub._get_display_scale_factor = lambda: 1
        stub._has_word_replacement_candidates = lambda: False
        stub._count_enabled_word_rules = lambda: 0
        stub._refresh_toolbar_responsiveness = MethodType(app_main.MainWindow._refresh_toolbar_responsiveness, stub)

        def apply_density(density):
            # Exercise the real re-entry point at the end of the layout pass
            # without constructing QtWebEngine in the unit-test process.
            self.assertTrue(stub._toolbar_forced_narrow)
            self.assertEqual(density, "narrow")
            stub._enforce()
            raise StopIteration

        stub._refresh_windows_density_metrics = apply_density
        with patch.object(app_main, "resolve_workspace_density_mode", return_value="narrow"):
            stub._enforce()
        self.assertEqual(stub.minimumWidth(), 980)

    def test_wider_screen_releases_forced_narrow(self):
        stub = _make_stub(avail_width=1000)
        stub._enforce()
        stub.screen = lambda: SimpleNamespace(
            availableGeometry=lambda: SimpleNamespace(width=lambda: 2600))
        stub._refresh_calls.clear()
        stub._enforce()
        self.assertFalse(stub._toolbar_forced_narrow)
        self.assertEqual(len(stub._refresh_calls), 1)
        stub.deleteLater()

    def test_resize_fallback_when_screen_fits(self):
        stub = _make_stub(avail_width=2600)  # 屏幕够宽
        stub.resize(1300, 800)
        stub._enforce()
        self.assertFalse(getattr(stub, "_toolbar_forced_narrow", False))
        self.assertGreaterEqual(stub.minimumWidth(), 1800)  # 内容+边距
        self.assertGreaterEqual(stub.width(), stub.minimumWidth())  # 主动拉宽兜底
        stub.deleteLater()


@unittest.skipUnless(HAS_DEPS, "PyQt6/main 不可用")
class TestToolbarStructure(unittest.TestCase):
    """静态断言：cp84/86 的布局规则不被回退。"""

    def test_dual_stretch_in_source(self):
        # cp86: tb_layout 恰有 2 个 addStretch（左组后 / nav 组后）
        with open(os.path.join(os.path.dirname(app_main.__file__), "main.py"),
                  encoding="utf-8") as f:
            src = f.read()
        self.assertEqual(src.count("tb_layout.addStretch"), 2)
        # cp86: zoom/nav 强制同宽已移除
        self.assertNotIn("shared_group_width", src)

    def test_group_spacing_floor(self):
        # cp84: 组内间距下限 >= 6
        from privacyguard.ui import workbench_layout

        names = ("primary", "word", "pdf", "edit", "utility")
        groups = {"toolbar_" + key + "_layout": QHBoxLayout() for key in names}
        window = SimpleNamespace(toolbar=QWidget(), toolbar_layout=QHBoxLayout(), **groups)
        for dpi in (1, 1.25, 1.5, 2):
            for mode in ("idle", "pdf", "word", "batch", "image_merge"):
                for density in ("wide", "compact", "narrow"):
                    for height in (720, 850, 1024):
                        with self.subTest(dpi=dpi, mode=mode, density=density, height=height):
                            metrics = workbench_layout._measure(dpi, density, 1420, height, mode)
                            workbench_layout._toolbar(window, metrics)
                            for group in groups.values():
                                self.assertEqual(group.spacing(), max(6, metrics.spacing - 2))

    def test_card_grid_switches_without_duplicates(self):
        from PyQt6.QtWidgets import QGridLayout
        from privacyguard.ui.workbench_layout import layout_cards

        for count in (3, 4):
            cards = [QWidget() for _ in range(count)]
            layout = QGridLayout()
            for density, cols in (("wide", count), ("compact", 2), ("narrow", 1), ("wide", count)):
                layout_cards(layout, iter(cards), density, wide_columns=count)
                self.assertEqual(layout.count(), count)
                for i, card in enumerate(cards):
                    self.assertIs(layout.itemAtPosition(*divmod(i, cols)).widget(), card)
                    self.assertEqual(layout.columnStretch(i), int(i < cols))

    def test_pdf_room_for_pinned_buttons_preserves_other_modes_and_custom_floor(self):
        from PyQt6.QtCore import QRect
        from privacyguard.utils.toolbar_geometry import fit_window_minimum

        stub = QWidget()
        self.addCleanup(stub.deleteLater)
        stub._base_min_window_height = 600
        screen = SimpleNamespace(availableGeometry=lambda: QRect(0, 0, 1920, 1080))
        for mode, configured, expected in (("pdf", 1120, 800), ("word", 1120, 1120),
                                            ("batch", 1120, 1120), ("pdf", 930, 930),
                                            ("pdf", 700, 700), ("idle", 1120, 550)):
            with self.subTest(mode=mode, configured=configured):
                stub.current_ui_mode = mode
                stub._base_min_window_width = configured
                fit_window_minimum(stub, idle=mode == "idle", screen=screen)
                self.assertEqual(stub.minimumWidth(), expected)
                self.assertEqual(stub._base_min_window_width, configured)

    def test_wide_workspace_resize_preserves_toolbar_and_adjusts_stage(self):
        from privacyguard.ui import workbench_layout

        # The context bar consumes the measured DPI margin before the workspace
        # is arranged. Wide screens adjust the document area independently.
        for mode, outer in (("pdf", "pdf_workspace_outer_layout"), ("word", "word_compare_outer_layout"),
                            ("batch", "batch_outer_layout"), ("image_merge", "merge_outer_layout")):
            stage = QHBoxLayout()
            window = SimpleNamespace(current_ui_mode=mode, toolbar=QWidget(), toolbar_layout=QHBoxLayout(),
                                     workbench_layout=QHBoxLayout(), **{outer: stage})
            for dpi, bar in ((1, 18), (1.25, 17), (1.5, 16), (2, 16)):
                for width, margin in ((1759, 8), (1760, 6), (2140, 4), (2460, 3), (1759, 8)):
                    with self.subTest(mode=mode, width=width, dpi=dpi):
                        metrics = workbench_layout._measure(dpi, "wide", width, 1080, mode)
                        workbench_layout._toolbar(window, metrics)
                        workbench_layout._workspace(window, metrics)
                        self.assertEqual(metrics.workbench_h_margin, bar)
                        for layout, side in ((window.workbench_layout, bar), (stage, margin)):
                            margins = layout.contentsMargins()
                            self.assertEqual((margins.left(), margins.right()), (side, side))


if __name__ == "__main__":
    unittest.main()
