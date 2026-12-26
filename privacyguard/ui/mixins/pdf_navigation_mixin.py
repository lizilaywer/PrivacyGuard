# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Route preview gestures without changing document contents or mask geometry."""

import math
import sys
import time

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QInputDevice
from PyQt6.QtWidgets import QApplication, QWidget

from privacyguard.utils.pdf_navigation import Gesture, PdfNavigationPreferences


class PdfNavigationMixin:
    def _init_pdf_navigation(self, config):
        self._pdf_navigation_platform = sys.platform
        self.pdf_navigation = PdfNavigationPreferences.from_value(config.get("ui.pdf_navigation") if config else None)
        self._pinch_input = Gesture()
        self._wheel_zoom_input = Gesture()
        self._edge_input = Gesture()
        self._result_edge_input = Gesture()
        self._pending_preview_zoom = None
        self._previous_page_end = None
        self._preview_zoom_timer = QTimer(self)
        self._preview_zoom_timer.setSingleShot(True)
        self._preview_zoom_timer.setInterval(24)
        self._preview_zoom_timer.timeout.connect(self._apply_preview_zoom)
        self._pending_fit = None
        self._preview_fit_timer = QTimer(self)
        self._preview_fit_timer.setSingleShot(True)
        self._preview_fit_timer.timeout.connect(self._apply_queued_fit)
        self._density_timer = QTimer(self)
        self._density_timer.setSingleShot(True)
        self._density_timer.setInterval(80)
        self._density_timer.timeout.connect(self._refresh_preview_density)

    def _queue_density_refresh(self):
        if hasattr(self, "_density_timer") and not getattr(self, "_closing", False):
            self._density_timer.start()

    def _refresh_preview_density(self):
        """Re-render after Qt has updated the window DPI, preserving user zoom."""
        if (getattr(self, "_closing", False) or not self.doc
                or self.current_ui_mode != "pdf" or getattr(self, "_pdf_export_running", False)):
            return
        if self.page_view_mode:
            self._refresh_visible_grid_thumbs()
            return
        self.render_view()
        if getattr(self, "_extract_active", False):
            self._refresh_extract_preview()

    def _cancel_pending_zoom(self):
        self._preview_zoom_timer.stop()
        self._pending_preview_zoom = None
        self._preview_fit_timer.stop()
        self._pending_fit = None

    def _reset_pdf_navigation(self):
        self._cancel_pending_zoom()
        self._density_timer.stop()
        self._clear_previous_page_end()
        self._pinch_input.reset()
        self._wheel_zoom_input.reset()
        self._edge_input.reset()
        self._result_edge_input.reset()

    def _preview_navigation_blocked(self):
        return (getattr(self, "_closing", False) or getattr(self, "_pdf_export_running", False)
                or QApplication.activeModalWidget() is not None
                or bool(QApplication.mouseButtons() & Qt.MouseButton.LeftButton)
                or any(getattr(canvas, "drawing", False) for canvas in (self.canvas_left, self.canvas_right)))

    def _preview_zoom_context(self):
        return (self.doc, self.current_page, self.zoom_level, self.dual_view, self.page_view_mode,
                getattr(self, "_extract_active", False), getattr(self, "_crop_active", False),
                getattr(self, "_document_generation", None))

    def _queue_preview_fit(self):
        """Allow the panels to settle, without superseding a later user action."""
        self._cancel_pending_zoom()
        self._pending_fit = self._preview_zoom_context()
        self._preview_fit_timer.start(0)

    def _apply_queued_fit(self):
        context, self._pending_fit = self._pending_fit, None
        if (context is None or not self.doc or self.current_ui_mode != "pdf" or self.page_view_mode
                or self._pending_preview_zoom is not None or self._preview_navigation_blocked()
                or context != self._preview_zoom_context()):
            return
        self._apply_fit_page()

    def _queue_preview_zoom(self, amount, *, relative, first, source):
        self._preview_fit_timer.stop()
        self._pending_fit = None
        self._clear_previous_page_end()
        context = self._preview_zoom_context()
        pending = self._pending_preview_zoom
        if pending is not None and pending[0] == context and pending[1] == source:
            target, first = pending[2], pending[3] or first
        else:
            target = self.zoom_level
        # Scale gently from small fit ratios without amplifying input near maximum zoom.
        target += math.expm1(amount) * min(2.0, target) if relative else amount
        self._pending_preview_zoom = (context, source, max(-1.0, min(target, 2 * max(5.0, self.zoom_level))), first)
        if not self._preview_zoom_timer.isActive():
            self._preview_zoom_timer.start()

    def _apply_preview_zoom(self):
        pending, self._pending_preview_zoom = self._pending_preview_zoom, None
        if (pending is None or self.current_ui_mode != "pdf" or not self.doc
                or self._preview_navigation_blocked() or pending[0] != self._preview_zoom_context()):
            return
        delta = pending[2] - self.zoom_level
        if abs(delta) > 1e-6:
            self.handle_zoom_request(delta, new_gesture=pending[3])

    def _handle_pdf_native_gesture(self, receiver, event):
        if self._pdf_navigation_platform == "win32" or self.current_ui_mode != "pdf" or not self.doc:
            return False
        kind = event.gestureType()
        if kind == Qt.NativeGestureType.EndNativeGesture:
            self._pinch_input.reset()
            return False
        if kind not in (Qt.NativeGestureType.BeginNativeGesture, Qt.NativeGestureType.ZoomNativeGesture):
            return False
        if ((isinstance(receiver, QWidget) and receiver.window() is not self)
                or (not isinstance(receiver, QWidget) and receiver is not self.windowHandle())):
            return False
        grid = self.page_view_mode
        viewport = (self.page_grid_scroll if grid else self.scroll).viewport()
        if not viewport.isVisible() or not viewport.rect().contains(viewport.mapFromGlobal(event.globalPosition()).toPoint()):
            return False
        if kind == Qt.NativeGestureType.BeginNativeGesture:
            self._pinch_input.observe(time.monotonic(), begin=True)
            return False
        if self._preview_navigation_blocked():
            return True
        delta = self.pdf_navigation.pinch_log_delta(event.value())
        if delta:
            self._pinch_input.observe(time.monotonic(), phased=True)
            if grid:
                step = self._pinch_input.step(delta, 0.16)
                if step:
                    self._on_grid_ctrl_wheel(step, new_gesture=self._pinch_input.take_first())
            else:
                self._queue_preview_zoom(delta, relative=True, first=self._pinch_input.take_first(), source="pinch")
        return True

    def _handle_pdf_wheel(self, event, *, grid=False):
        if self.current_ui_mode != "pdf" or not self.doc or grid != self.page_view_mode:
            return False
        if self._preview_navigation_blocked():
            return True
        self._clear_previous_page_end()
        pixels, angles = event.pixelDelta(), event.angleDelta()
        axis = pixels if not pixels.isNull() else angles
        phase = event.phase()
        begin = phase == Qt.ScrollPhase.ScrollBegin
        phased = phase != Qt.ScrollPhase.NoScrollPhase
        momentum = phase == Qt.ScrollPhase.ScrollMomentum
        now = time.monotonic()
        mods = event.modifiers()

        if self._is_preview_zoom_modifier(mods):
            gesture = self._wheel_zoom_input
            gesture.observe(now, begin=begin, phased=phased, momentum=momentum)
            if momentum or abs(axis.x()) > abs(axis.y()) or not axis.y():
                return True
            amount = self.pdf_navigation.wheel_delta(pixels.y(), angles.y())
            if grid:
                step = gesture.step(amount, 0.095)
                if step:
                    self._on_grid_ctrl_wheel(step, new_gesture=gesture.take_first())
            else:
                self._queue_preview_zoom(amount, relative=False, first=gesture.take_first(), source="wheel")
            return True

        if mods not in (Qt.KeyboardModifier.NoModifier, Qt.KeyboardModifier.ShiftModifier):
            return False
        if grid:
            return self._scroll_preview_pixels(pixels, self.page_grid_scroll)
        explicit = mods == Qt.KeyboardModifier.ShiftModifier
        right = self.canvas_right
        result_page = (getattr(self, "_extract_active", False) and right.isVisible()
                       and right.rect().contains(right.mapFromGlobal(event.globalPosition()).toPoint()))
        gesture = self._result_edge_input if result_page else self._edge_input
        gesture.observe(now, begin=begin, phased=phased, momentum=momentum)
        device = event.pointingDevice()
        precise = (phased or not pixels.isNull() or
                   (device is not None and device.type() == QInputDevice.DeviceType.TouchPad))
        if self._pdf_navigation_platform == "win32" and not phased:
            # Windows may expose a precision trackpad as a mouse with fractional wheel packets.
            if not precise and abs(angles.x()) <= abs(angles.y()) and 0 < abs(angles.y()) < 120:
                gesture.fine_wheel = True
            precise = precise or gesture.fine_wheel
        if abs(axis.x()) > abs(axis.y()):
            gesture.travel = 0.0
            return self._scroll_preview_pixels(pixels, self.scroll)
        if precise and gesture.turned:
            return True
        if momentum or not axis.y():
            return self._scroll_preview_pixels(pixels, self.scroll)

        threshold = self.pdf_navigation.edge_distance
        if threshold is None and not explicit:
            return self._scroll_preview_pixels(pixels, self.scroll)
        bar = self.scroll.verticalScrollBar()
        direction = -1 if axis.y() > 0 else 1
        at_edge = bar.value() == (bar.minimum() if direction < 0 else bar.maximum())
        if not explicit and not result_page and not at_edge:
            gesture.travel = 0.0
            return self._scroll_preview_pixels(pixels, self.scroll)
        if not result_page:
            if direction < 0 and self.current_page == 0:
                return explicit or self._scroll_preview_pixels(pixels, self.scroll)
            if direction > 0 and self.current_page + (2 if self.dual_view else 1) >= len(self.doc):
                return explicit or self._scroll_preview_pixels(pixels, self.scroll)

        # A mouse notch is discrete; precise gestures need deliberate extra travel at the edge.
        if precise:
            distance = pixels.y() if not pixels.isNull() else angles.y() / 3
            if not gesture.step(distance, 42 if explicit else threshold):
                return explicit or self._scroll_preview_pixels(pixels, self.scroll)
            gesture.turned = True
        elif not gesture.step(angles.y(), 60 if explicit or self.pdf_navigation.edge == "quick" else 120):
            return explicit

        if result_page:
            self._change_view_page(direction)
            return True
        self.change_page(direction)
        if direction < 0 and not explicit:
            self._previous_page_end = self._preview_zoom_context()
            self._sync_previous_page_end()
        return True

    def _clear_previous_page_end(self, *_args):
        self._previous_page_end = None

    def _sync_previous_page_end(self, *_range):
        if self._previous_page_end is None:
            return
        if (self.current_ui_mode != "pdf" or self._preview_navigation_blocked()
                or self._previous_page_end != self._preview_zoom_context()):
            self._clear_previous_page_end()
            return
        # The previous page can change the scroll range after its layout settles.
        bar = self.scroll.verticalScrollBar()
        bar.setValue(bar.maximum())

    def _is_preview_zoom_modifier(self, modifiers):
        return (modifiers == Qt.KeyboardModifier.ControlModifier
                or (self._pdf_navigation_platform != "win32" and modifiers == Qt.KeyboardModifier.MetaModifier))

    @staticmethod
    def _scroll_preview_pixels(pixels, area):
        if pixels.isNull():
            return False  # Let Qt apply the platform's ordinary mouse wheel behavior.
        # Some precision devices send pixel deltas with no angle delta.
        if abs(pixels.x()) > abs(pixels.y()):
            bar, step = area.horizontalScrollBar(), pixels.x()
        else:
            bar, step = area.verticalScrollBar(), pixels.y()
        bar.setValue(bar.value() - step)
        return True

    def _route_preview_child_wheel(self, receiver, event):
        if self.current_ui_mode != "pdf" or not isinstance(receiver, QWidget):
            return False
        area = self.page_grid_scroll if self.page_view_mode else self.scroll
        if not area.viewport().isAncestorOf(receiver):
            return False
        # Deliver once even when Qt targets a QLabel or a card inside the viewport.
        area.wheelEvent(event)
        event.accept()
        return True
