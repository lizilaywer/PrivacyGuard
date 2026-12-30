# -*- coding: utf-8 -*-
# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""cp123: 提取功能 Mixin —— 框选纵向区域累积提取到独立结果文档。

cp123 重构要点（相对 cp122-fix）：
- 按钮改 toggle（main.py 的 _on_extract_toggle 控制 enter/exit）
- 去掉 toolbar_edit_layout 的动态"新页/完成提取"按钮 → 改用右侧 ExtractSidePanel
- 所有片段可选可操作（左键点击右侧选中，不再只有最新片段可选）
- 导出弹窗统一（OK + 打开文档 + 显示详细信息/导出报告，仿 save_pdf）
- 支持多结果页查看（右侧工具栏翻页 + _extract_view_page）

接口契约（需 MainWindow 提供）：
    - self.doc, self.canvas_left, self.canvas_right, self.extract_side_panel
    - self._safe_canvas_update, self._safe_canvas_set_mask_color, self.current_color
    - self._set_info_bar_message, self.file_path, self._source_revision
"""
import math
import os

import fitz
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QFileDialog, QMessageBox

from privacyguard.ui.extract_preview import placeholder, preview_page
from privacyguard.utils.helpers_pdf import build_result_doc_from_segments, build_extract_report
from privacyguard.utils.helpers_ui import open_path_in_system
from privacyguard.utils.export_transaction import ExportValidationError, save_report_copy, save_verified_pdf
from privacyguard.utils.pdf_structure import pdf_export_error_message


class ExtractMixin:
    """cp123: 默认追加至最后一页，浏览、导出和报告共用连续页码。"""

    def enter_extract_mode(self):
        """进入提取模式：初始化片段模型 + 结果文档 + 右侧分屏 + 工具栏面板。"""
        if not self.doc:
            return
        # cp133: 防重入（重复调用会清空已提取片段）
        if getattr(self, "_extract_active", False):
            return
        if not self._ensure_edit_permission(for_copy=True):
            self.btn_extract.blockSignals(True)
            self.btn_extract.setChecked(False)
            self.btn_extract.blockSignals(False)
            return
        # cp133: 退出页面视图（网格 canvas 无 vertical_select_mode，框选会失效）
        if getattr(self, "page_view_mode", False):
            self.set_page_view_mode(False)
        # 仅末页可以是待填充的空页，导出和报告自动略过它。
        self._extract_saved = False
        self._extract_segments = [[]]
        self._extract_replace_target = None
        self._extract_selected = -1     # 选中片段的全局序号（-1=未选中）
        self._extract_view_page = 0     # 当前查看的结果页序号
        self._extract_active = True
        self._extract_result_doc = fitz.open()
        # 左侧纵向框选
        self.canvas_left.vertical_select_mode = True
        self.canvas_left.manual_replace_prompt = False
        try:
            self.canvas_left.vertical_region_selected.disconnect(self._on_extract_region_selected)
        except TypeError:
            pass
        self.canvas_left.vertical_region_selected.connect(self._on_extract_region_selected)
        # 右侧分屏 + 右键菜单 + 左键选中
        self.canvas_right.show()
        # cp129: 禁用右侧手动框选遮罩（提取模式下不解决脱敏问题，仅做提取）
        self.canvas_right.interaction_disabled = True
        self.canvas_right.manual_replace_prompt = False
        # cp123-fix: 右侧 size policy 与左侧对称（避免又小又偏上）
        from PyQt6.QtWidgets import QSizePolicy
        self.canvas_right.setSizePolicy(QSizePolicy.Policy.Expanding,
                                        QSizePolicy.Policy.Expanding)
        self.canvas_right.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignHCenter)
        self.canvas_right.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        try:
            self.canvas_right.customContextMenuRequested.disconnect(self._on_extract_context_menu)
        except TypeError:
            pass
        self.canvas_right.customContextMenuRequested.connect(self._on_extract_context_menu)
        # cp123: 左键点击右侧 → 选中片段
        try:
            self.canvas_right.canvas_clicked.disconnect(self._on_extract_left_click)
        except TypeError:
            pass
        self.canvas_right.canvas_clicked.connect(self._on_extract_left_click)
        # 右侧工具栏面板（信号在 main.py 面板创建时一次性连接，避免重复连接导致多次触发）
        # cp124/cp125: 浮动可拖动面板——用 centralWidget 做 parent（QMainWindow 本身会
        # 被 central widget 遮挡，v40.1.2 修复）。拖动后位置在会话内持久（_last_floating_pos），
        # exit 时清除记忆 → 重新进入恢复默认位置。
        panel = self.extract_side_panel
        panel.show_as_floating(self.centralWidget(), stage=getattr(self, "scroll", None))
        self._extract_note("在左侧上下拖选，追加到结果页 1")
        self._refresh_extract_preview()
        if hasattr(self, "fit_page") and self.canvas_left.sizeHint().width() * 2 > self.scroll.width() - 180:
            self.fit_page()

    def _extract_note(self, message):
        """浏览和编辑片段时都说明原文边界，保留导出时独立的默认取消确认。"""
        self._set_info_bar_message(f"{message}  ·  提取原文，不含本次遮罩和导出密码。")

    def _confirm_discard_extraction(self):
        """Use the same choice when changing modes, replacing the source, or closing."""
        if not self._extract_has_unsaved():
            return True
        reply = QMessageBox.question(
            self, "退出提取模式",
            "当前有未导出的提取内容，退出后将丢失。\n确定退出？",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No)
        return reply == QMessageBox.StandardButton.Yes

    def exit_extract_mode(self):
        """退出提取模式：隐藏分屏 + 面板，清理状态。"""
        self._extract_active = False
        if hasattr(self, "region_context"):
            self.region_context.refresh()
        self.canvas_left.vertical_select_mode = False
        try:
            self.canvas_left.vertical_region_selected.disconnect(self._on_extract_region_selected)
        except TypeError:
            pass
        self.canvas_right.hide()
        self.canvas_right.clear()
        self.canvas_right.setMinimumHeight(0)
        self.canvas_right.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        # cp129: 恢复右侧交互（退出提取模式后可正常遮罩）
        self.canvas_right.interaction_disabled = False
        try:
            self.canvas_right.customContextMenuRequested.disconnect(self._on_extract_context_menu)
        except TypeError:
            pass
        try:
            self.canvas_right.canvas_clicked.disconnect(self._on_extract_left_click)
        except TypeError:
            pass
        # cp133: 替换与普通提取共用单次接线，退出时清理目标及命中区域。
        self._extract_replace_target = None
        self._extract_bands = ()
        for canvas in (self.canvas_left, self.canvas_right):
            canvas.manual_replace_prompt = getattr(self, "manual_replace_prompt", False)
        self.extract_side_panel.hide()
        # cp125: 清除浮动面板记忆位置 → 下次进入恢复默认位置
        self.extract_side_panel._last_floating_pos = None
        doc = getattr(self, "_extract_result_doc", None)
        if doc is not None and not doc.is_closed:
            try:
                doc.close()
            except Exception:
                pass
        self._extract_result_doc = None
        self._extract_segments = None
        self._extract_selected = -1
        self._extract_view_page = 0
        self._set_info_bar_message("")

    # === 片段操作 ===

    def _on_extract_region_selected(self, page_idx, y_min, y_max):
        """普通提取总是追加到末页。只有显式进入替换时才修改已选片段。"""
        if not self.doc or not 0 <= page_idx < len(self.doc) or not self._extract_segments:
            return
        if not math.isfinite(y_min) or not math.isfinite(y_max):
            return
        y_min = max(0.0, float(y_min))
        y_max = min(float(y_max), self.doc[page_idx].rect.height)
        if y_max - y_min < 1.0:
            self._set_info_bar_message("片段高度不足 1pt，请在原稿页面内重新拖选。")
            return
        seg = {"src_pno": page_idx, "y_min": y_min, "y_max": y_max,
               "label": f"P{page_idx+1}:{y_min:.0f}-{y_max:.0f}"}
        pages = [p.copy() for p in self._extract_segments]
        if self._extract_replace_target is not None:
            page, pos = self._extract_replace_target
            pages[page][pos] = seg
            if self._apply_extraction(pages, page, pos):
                self._extract_note(f"已替换片段（结果页 {page+1} 第 {pos+1} 片）")
            return
        pages[-1].append(seg)
        if self._apply_extraction(pages, len(pages) - 1, len(pages[-1]) - 1):
            self._extract_note(
                f"已提取第 {page_idx+1} 页区域（高 {y_max - y_min:.0f}pt）→ "
                f"拼接到结果页 {len(pages)}（共 {sum(map(len, pages))} 片段）")

    def _start_new_result_page(self):
        """显示待填充的结果页。尚未添加内容时不重建 PDF 或更改已保存标记。"""
        if not getattr(self, "_extract_active", False) or self._extract_replace_target is not None:
            return
        if self._extract_segments[-1]:
            self._extract_segments.append([])
        self._extract_selected = -1
        self._extract_view_page = len(self._extract_segments) - 1
        self._refresh_extract_preview()
        self._extract_note(f"下一片将追加到结果页 {self._extract_view_page + 1}，空白页不参与导出")

    def _apply_extraction(self, pages, page, pos=None):
        """片段候选构建成功才替换预览、页码和选择。失败可直接重试。"""
        try:
            candidate = build_result_doc_from_segments(self.doc, pages)
        except Exception as e:
            QMessageBox.warning(self, "重建结果失败", f"{type(e).__name__}: {e}")
            return False
        old_doc = self._extract_result_doc
        self._extract_segments = pages
        self._extract_result_doc = candidate
        self._extract_saved = False
        self._extract_replace_target = None
        self._extract_view_page = page
        self._extract_selected = -1 if pos is None else sum(len(p) for p in pages[:page]) + pos
        if old_doc is not None and not old_doc.is_closed:
            old_doc.close()
        self._refresh_extract_preview()
        return True

    # === 选中片段操作（从右侧工具栏按钮触发）===

    def _selected_segment(self):
        if self._extract_selected < 0:
            return None
        page = self._extract_view_page
        parts = self._extract_segments
        index = self._extract_selected - sum(len(p) for p in parts[:page])
        if 0 <= index < len(parts[page]):
            return page, index, parts[page][index]
        return None

    def _delete_selected_segment(self):
        """删除空掉的整页，始终保留一个可开始提取的结果页。"""
        selected = self._selected_segment()
        if selected is None:
            return
        page, pos, seg = selected
        pages = [p.copy() for p in self._extract_segments]
        del pages[page][pos]
        if not pages[page] and len(pages) > 1:
            del pages[page]
        if self._apply_extraction(pages, min(page, len(pages) - 1)):
            self._extract_note(f"已删除片段（{seg['label']}） · 下一片将追加到结果页 {len(pages)}")

    def _move_selected_segment(self, direction):
        """上移(-1)/下移(+1)选中片段。"""
        selected = self._selected_segment()
        if selected is None:
            return
        page, pos, _ = selected
        other = pos + direction
        if not 0 <= other < len(self._extract_segments[page]):
            return
        pages = [p.copy() for p in self._extract_segments]
        parts = pages[page]
        parts[pos], parts[other] = parts[other], parts[pos]
        if self._apply_extraction(pages, page, other):
            self._extract_note(f"已{'上移' if direction < 0 else '下移'}片段")

    def _replace_selected_segment(self):
        """替换期间保持目标位置不变。再次点击或 Esc 取消，避免信号重复连接。"""
        if self._extract_replace_target is not None:
            self._extract_replace_target = None
            self._refresh_extract_preview()
            self._extract_note(f"已取消替换，下一片将追加到结果页 {len(self._extract_segments)}")
            return
        selected = self._selected_segment()
        if selected is None:
            return
        page, pos, _ = selected
        self._extract_replace_target = (page, pos)
        self._extract_selected = -1
        self._refresh_extract_preview()
        self._set_info_bar_message(
            f"请在左侧拖选新区域，替换结果页 {page+1} 第 {pos+1} 片。按 Esc 取消。")

    # === 右侧预览渲染（含片段分隔线 + 选中高亮）===

    def _refresh_extract_preview(self):
        """界面包含空白末页，PDF 只含已填充的页面，两者不用转换中间页码。"""
        pages = self._extract_segments
        if not pages:
            return
        idx = self._extract_view_page
        target = self._extract_replace_target
        zoom = float(getattr(self, "zoom_level", 1.0))
        self._extract_bands = ()
        if not pages[idx]:
            pixmap = placeholder(self.canvas_left, idx + 1)
        else:
            try:
                pixmap, self._extract_bands = preview_page(
                    self._extract_result_doc, self.doc, pages, idx, zoom,
                    self.canvas_right, self._extract_selected, target)
            except Exception:
                # cp133: 渲染失败时清除原有选中和命中区，避免操作不可见片段。
                self._extract_selected = -1
                pixmap = placeholder(self.canvas_left, idx + 1, failed=True)
        self._safe_canvas_update(self.canvas_right, pixmap, zoom, [], [])
        self.canvas_right.setMinimumHeight(pixmap.deviceIndependentSize().toSize().height())
        selected = self._selected_segment()
        self.extract_side_panel.update_result(
            idx, len(pages), len(pages[idx]), selected[1] if selected else None, target)
        if hasattr(self, "region_context"):
            self.region_context.refresh()

    # === 右侧点击选中 + 右键菜单 ===

    def _on_extract_right_click(self, pos):
        """左键/右键共用。空白处不沿用旧选择弹出删除菜单。"""
        if self._extract_replace_target is not None:
            return False
        width = self.canvas_right.pixmap().deviceIndependentSize().width()
        x = max(0., (self.canvas_right.width() - width) / 2)
        for index, top, bottom in self._extract_bands:
            if x <= pos.x() < x + width and top <= pos.y() < bottom:
                self._extract_selected = index
                self._refresh_extract_preview()
                selected = self._selected_segment()
                if selected:
                    page, pos, seg = selected
                    self._extract_note(
                        f"结果页 {page+1} 第 {pos+1} 片，来自原稿第 {seg['src_pno']+1} 页 "
                        f"{seg['y_min']:.0f}–{seg['y_max']:.0f} pt")
                return selected is not None
        return False

    def _on_extract_left_click(self, pos):
        """cp123: 左键点击右侧结果页 → 选中片段（复用右键选中逻辑）。"""
        self._on_extract_right_click(pos)

    def _on_extract_context_menu(self, pos):
        """右侧右键菜单。"""
        if not self._on_extract_right_click(pos):
            return
        from PyQt6.QtWidgets import QMenu
        page, index, seg = self._selected_segment()
        menu = QMenu(self.canvas_right)
        act_delete = menu.addAction(f"删除选中片段（{seg['label']}）")
        menu.addSeparator()
        act_up = menu.addAction("上移")
        act_up.setEnabled(index > 0)
        act_down = menu.addAction("下移")
        act_down.setEnabled(index + 1 < len(self._extract_segments[page]))
        menu.addSeparator()
        act_replace = menu.addAction("重新提取替换…")
        action = menu.exec(self.canvas_right.mapToGlobal(pos))
        menu.deleteLater()
        if action == act_delete:
            self._delete_selected_segment()
        elif action == act_up:
            self._move_selected_segment(-1)
        elif action == act_down:
            self._move_selected_segment(1)
        elif action == act_replace:
            self._replace_selected_segment()

    def _change_view_page(self, delta):
        """浏览结果页不改变下一次追加或替换的目标。"""
        new_idx = self._extract_view_page + delta
        count = len(self._extract_segments or ())
        if 0 <= new_idx < count:
            self._extract_view_page = new_idx
            self._extract_selected = -1
            self._refresh_extract_preview()
            if self._extract_replace_target is None:
                self._extract_note(f"正在查看结果页 {new_idx+1} · 下一片将追加到结果页 {count}")

    # === 导出（统一弹窗：OK + 打开文档 + 显示详细信息/导出报告）===

    def _finish_extract(self):
        """导出提取结果（弹窗与 save_pdf 一致）。"""
        doc = getattr(self, "_extract_result_doc", None)
        if doc is None or len(doc) == 0:
            QMessageBox.information(self, "提示", "还没有提取任何内容。")
            return
        source = self.doc
        if (any(item.get("manual") or item.get("ocr") or item.get("_pending") for item in self.page_data.values())
                or self.pdf_open_password or self.pdf_edit_password
                or getattr(self, "_source_restricted", False) or getattr(self, "_source_had_password", False)):
            choice = QMessageBox.question(
                self, "提取的是原文", "提取结果不含当前遮罩和导出密码，选中区域内的原文仍可读取。\n"
                "可在保存后点“回炉打开”继续脱敏。确定保存原文吗？",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No)
            if choice != QMessageBox.StandardButton.Yes:
                return
        fname, _ = QFileDialog.getSaveFileName(
            self, "保存提取结果", "", "PDF Files (*.pdf)")
        if not fname:
            return
        try:
            if self.doc is not source or doc is not self._extract_result_doc:
                raise ExportValidationError("提取内容已变化，请重新核对后导出。")
            self._source_revision.verify()
            # 先按当前原稿核对片段来源和报告，防止文件写出后才发现页码失效。
            if len(doc) != sum(1 for page in self._extract_segments if page):
                raise ExportValidationError("提取结果页码与预览不一致，请重新提取。")
            report_text = build_extract_report(self._extract_segments, src_doc=source)
            save_verified_pdf(doc, fname, {"garbage": 4, "deflate": True, "clean": True}, {},
                              self.file_path, source_revision=self._source_revision)
        except Exception as e:
            QMessageBox.warning(self, "保存失败", pdf_export_error_message(e))
            return
        # cp123: 统一弹窗（OK + 打开文档 + 详细信息/导出报告）
        self._extract_saved = True
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Information)
        box.setWindowTitle("提取完成")
        box.setTextFormat(Qt.TextFormat.PlainText)
        box.setText(
            f"已提取 {len(doc)} 页内容保存到：\n{fname}\n\n"
            f"点\"显示详细信息\"可查看提取报告。")
        from privacyguard.ui.office_style import set_report_details
        set_report_details(box, report_text)
        btn_export_report = box.addButton("导出报告", QMessageBox.ButtonRole.ActionRole)
        btn_open_doc = box.addButton("打开文档", QMessageBox.ButtonRole.ActionRole)
        btn_reload = box.addButton("回炉打开", QMessageBox.ButtonRole.ActionRole)
        box.addButton(QMessageBox.StandardButton.Ok)
        box.exec()
        clicked = box.clickedButton()
        box.deleteLater()
        if clicked is btn_open_doc:
            ok, err = open_path_in_system(fname)
            if not ok:
                QMessageBox.warning(self, "打开失败", f"无法打开导出的文档：\n{err}")
        elif clicked is btn_reload:
            # cp128: 回炉打开——用本软件打开提取结果，继续脱敏（逻辑闭环）
            self._reload_extracted_file(fname)
            return
        elif clicked is btn_export_report:
            try:
                report_fname = save_report_copy(fname, report_text, extraction=True)
                QMessageBox.information(self, "报告已导出", f"提取报告已保存到：\n{report_fname}")
            except Exception as e:
                QMessageBox.warning(self, "导出报告失败", f"{type(e).__name__}: {e}")
        self._set_info_bar_message(f"⬆ 提取结果已保存：{os.path.basename(fname)}")

    def _reload_extracted_file(self, fname):
        """cp128: 回炉打开——退出提取模式后用本软件打开提取结果，继续脱敏。

        顺序很重要：先退出提取模式（取消 toggle、关闭 _extract_result_doc、
        隐藏浮动面板），再调 _open_pdf_file 打开新文件（避免 _extract_result_doc
        与重新打开的 doc 冲突，避免浮动面板残留）。
        """
        # 退出提取模式（含取消 toggle 按钮选中态，blockSignals 防回环）
        if hasattr(self, "btn_extract"):
            self.btn_extract.blockSignals(True)
            self.btn_extract.setChecked(False)
            self.btn_extract.blockSignals(False)
        self.exit_extract_mode()
        # 安全审计 v40.1.4（P2-2）：回炉打开走与常规打开一致的完整清理，
        # 防止上一文档的 _ocr_processed_pages/_search_ocr_cache/_targeted_toc_rules
        # 跨文档残留（绕过未扫描告警 / 污染搜索与书签预览）。
        try:
            self._open_pdf_file(fname)
            self._set_info_bar_message(f"🔄 已回炉打开提取结果：{os.path.basename(fname)}，可继续脱敏")
        except Exception as e:
            QMessageBox.warning(self, "打开失败", f"回炉打开失败：{type(e).__name__}: {e}")
