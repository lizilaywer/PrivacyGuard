# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""设置对话框 - v37.0: 支持配置持久化"""

import sys

from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QFrame, QCheckBox, QComboBox, QSpinBox, QSlider,
    QGridLayout, QPlainTextEdit, QLineEdit,
)
from PyQt6.QtCore import Qt

from .form_chrome import action, label as caption
from privacyguard.utils.pdf_navigation import PdfNavigationPreferences
from privacyguard.ui.mixins.settings_layout_mixin import DetectionExample, SettingsLayoutMixin
from privacyguard.ui.mixins.settings_actions_mixin import SettingsActionsMixin
from privacyguard.utils.helpers_word_rules import (
    normalize_word_replace_rules,
    normalize_custom_keyword_rules,
    migrate_custom_keywords_to_rules,
)



class _NavigationComboBox(QComboBox):
    def wheelEvent(self, event):
        # The settings pane scrolls; the popup list still handles its own wheel input.
        event.ignore()


class SettingsDialog(SettingsLayoutMixin, SettingsActionsMixin, QDialog):
    """设置对话框 - v37.0: 支持配置持久化"""

    def __init__(self, parent=None, current_rules=None, use_enhance=False, custom_keywords="",
                 scan_level=2.0, offset_x=0, offset_w=0, replacement_text="[已脱敏]",
                 word_replace_rules=None,
                 config_manager=None,
                 custom_keyword_rules=None,
                 manual_replace_prompt=False,
                 bookmark_redact_enabled=False,
                 doc_context=None,
                 default_rules=None,
                 pdf_navigation=None,
                 navigation_platform=None):
        super().__init__(parent)
        self.config = config_manager
        self._navigation_platform = navigation_platform or sys.platform
        self.pdf_navigation = pdf_navigation or PdfNavigationPreferences.from_value(
            self.config.get("ui.pdf_navigation") if self.config else None)
        # v40.1.4 修复：cp_bookmark 起 main.py open_settings 传 bookmark_redact_enabled=
        # 但本签名无此形参 → 设置对话框构造即 TypeError（打不开）。开关暂无独立 UI
        # 控件，值仅来自 config（redaction.bookmark_redact_enabled），此处透传保往返。
        self.bookmark_redact_enabled = bool(bookmark_redact_enabled)
        # DEFAULT_RULES: passed from caller (main.py module-level constant)
        self._default_rules = default_rules if default_rules is not None else {}
        # cp62: 当前打开的文档类型（'pdf'=PDF/图片、'word'=Word、None=未打开），
        # 用于按文档类型隐藏逻辑上用不到的设置模块
        self.doc_context = doc_context if doc_context in ("pdf", "word") else None
        # v37.7.13 cp43: 自定义关键词规则（持久化到 config.json）
        # custom_keywords 旧字符串字段保留作迁移源；新逻辑以 custom_keyword_rules 为准
        self.custom_keyword_rules = normalize_custom_keyword_rules(
            custom_keyword_rules if custom_keyword_rules else
            migrate_custom_keywords_to_rules(custom_keywords)
        )
        self.manual_replace_prompt = bool(manual_replace_prompt)

        # v37.4.1: 修复 Windows 深色模式下对话框显示问题
        # 设置窗口标志，确保对话框在深色系统主题下使用浅色样式
        self.setWindowFlags(
            Qt.WindowType.Dialog |
            Qt.WindowType.WindowTitleHint |
            Qt.WindowType.WindowCloseButtonHint
        )
        self.selected_rules = []
        self.use_enhance = use_enhance
        self.custom_keywords = custom_keywords
        self.scan_level = scan_level
        self.offset_x = offset_x
        self.offset_w = offset_w
        self.replacement_text = replacement_text if isinstance(replacement_text, str) and replacement_text else "[已脱敏]"
        self.word_replace_rules = normalize_word_replace_rules(word_replace_rules or [], self.replacement_text)
        self.default_replacement_text = "[已脱敏]"
        self.recommended_rule_names = ["身份证号", "手机号码"]

        self._load_scan_options()
        self.setWindowTitle("高级设置 · Word" if self.doc_context == "word" else "高级设置")
        self.setWindowModality(Qt.WindowModality.ApplicationModal)
        self._build_settings_shell()
        self._settings_sections = [
            self._rules_page(current_rules), self._keyword_page(),
            self._precision_page(), self._detection_page(), self._create_pdf_navigation_section(),
        ]
        for page in self._settings_sections:
            self.content_widget.layout().addWidget(page)
            page.hide()
        self.content_widget.layout().addStretch(1)
        self.settings_nav.currentRowChanged.connect(self._show_settings_page)
        self._apply_doc_context_visibility()
        self.settings_nav.setCurrentRow(0)
        self._show_settings_page(0)
        self._refresh_word_rule_summary()
        self._refresh_rule_summary()
        self._refresh_precision_summary()
        self._refresh_ocr_summary()

    def _load_scan_options(self):
        # v37.0: 从配置读取范围和标签
        # v37.7.18 cp50: 兜底默认值与 DEFAULT_CONFIG 对齐（1.0/1.5/2.0，默认 1.0）
        # 修复配置漂移：旧兜底为 1.5/2.0/3.0，与 config.json 不一致
        if self.config:
            offset_config = self.config.get("redaction.offset", {})
            x_range = offset_config.get("x_range", [-20, 20])
            w_range = offset_config.get("w_range", [-20, 20])
            scan_config = self.config.get("redaction.scan", {})
            available_levels = scan_config.get("available_levels", [1.0, 1.5, 2.0])
            level_labels = scan_config.get("level_labels", {
                "1.0": "普通 (1.0x)",
                "1.5": "标准 (1.5x 推荐)",
                "2.0": "高精 (2.0x)"
            })
        else:
            x_range = [-20, 20]
            w_range = [-20, 20]
            available_levels = [1.0, 1.5, 2.0]
            level_labels = {
                "1.0": "普通 (1.0x)",
                "1.5": "标准 (1.5x 推荐)",
                "2.0": "高精 (2.0x)"
            }

        self.x_range = x_range
        self.w_range = w_range
        self.available_levels = available_levels
        self.level_labels = level_labels


    def _rules_page(self, current_rules):
        page, layout = self._page()
        title = QHBoxLayout()
        title.addWidget(caption("选择识别内容", "settingsSectionTitle"))
        title.addStretch()
        title.addWidget(caption("按文档需要勾选", "settingsFieldNote"))
        layout.addLayout(title)
        actions = QHBoxLayout()
        recommended = action("恢复推荐勾选", self._apply_recommended_rules, "reset", "emphasis")
        recommended.setToolTip("勾选后的规则会作为默认智能识别规则。第一次使用建议至少保留身份证号和手机号。")
        actions.addWidget(recommended)
        actions.addWidget(action("全部勾选", self._select_all_rules, role="link"))
        actions.addWidget(action("全部清空", self._clear_all_rules, role="danger"))
        actions.addStretch()
        layout.addSpacing(1)
        layout.addLayout(actions)
        self.rules_grid = QGridLayout()
        self.rules_grid.setContentsMargins(0, 17, 0, 12)
        self.rules_grid.setVerticalSpacing(23)
        self.checks = {}
        for name, pattern in self._default_rules.items():
            cb = QCheckBox(name)
            if name in ("印章", "签名手印"):
                cb.setText(name + "（PDF）")
                cb.setToolTip("自动遮盖识别到的印章，疑似淡章请在复核栏确认。黑白章、残章需手工检查。"
                              if name == "印章" else
                              "自动遮盖识别到的手印，签字栏附近的笔迹需看原图确认。请手工检查其他签字和灰色手印。")
            # None 才是首次默认。显式空列表表示仅用关键词或手工遮罩。
            cb.setChecked(pattern in current_rules if current_rules is not None else name in self.recommended_rule_names)
            self.checks[name] = cb
            cb.toggled.connect(self._refresh_rule_summary)
        layout.addLayout(self.rules_grid)
        layout.addWidget(self._create_settings_divider())
        self.lbl_rules_summary = caption("", "settingsSectionSummary", wrap=True)
        layout.addWidget(self.lbl_rules_summary)
        layout.addWidget(caption("需要精确匹配姓名、单位或案号时，可在「自定义关键词」中逐行添加。",
                                 "settingsFieldNote", wrap=True))
        return page

    def _keyword_page(self):
        page, layout = self._page()
        self.settings_left_field_card = QFrame()
        left_panel = QVBoxLayout(self.settings_left_field_card)
        left_panel.setContentsMargins(0, 0, 0, 0)
        left_panel.setSpacing(12)
        header = QHBoxLayout()
        header.addWidget(caption("关键词列表", "settingsSectionTitle"))
        header.addStretch()
        header.addWidget(action("导入 JSON", self._import_custom_keyword_rules_json, role="link"))
        header.addWidget(action("导出 JSON", self._export_custom_keyword_rules_json, role="link"))
        left_panel.addLayout(header)
        self.settings_left_field_note = caption(
            "每行一个词组，用 | 隔开原词和替换词，如 2025年|2026。未填替换词时，PDF 仅遮罩。",
            "settingsFieldNote", wrap=True)
        left_panel.addWidget(self.settings_left_field_note)
        # v37.7.13 cp43: 关键词文本框（每行 "find|replace"，无 | 表示纯遮罩）
        self.txt_custom_rules = QPlainTextEdit()
        self.txt_custom_rules.setFixedHeight(126)
        self.txt_custom_rules.setPlaceholderText("每行一个关键词\n张三|张某某\n李四\n案号2024-001|案件XXX")
        left_panel.addWidget(self.txt_custom_rules)
        # 加载已有规则到文本框
        self._load_custom_keyword_rules_to_text()
        # 文本变更触发摘要刷新
        self.txt_custom_rules.textChanged.connect(self._refresh_custom_summary)
        # v40.1.4（用户反馈）：输入框正下方单行——左侧两个勾选框紧贴输入框
        # （去掉中间整行留白），右侧"清空"按钮顶部与第一个勾选框上沿平齐
        self.cb_manual_replace_prompt = QCheckBox("手动框选时输入替换文本（取消则纯遮罩）")
        self.cb_manual_replace_prompt.setChecked(self.manual_replace_prompt)
        self.cb_manual_replace_prompt.stateChanged.connect(self._refresh_custom_summary)
        # v40.1.4 恢复：书签栏脱敏开关（v40.1.0 cp_bookmark 原有，08a2c51 重写
        # 设置布局时随 prompt_row 简化被误删；Word 上下文隐藏见 settings_actions_mixin）
        self.cb_bookmark_redact = QCheckBox("支持搜索识别书签栏")
        self.cb_bookmark_redact.setChecked(self.bookmark_redact_enabled)
        self.cb_bookmark_redact.setToolTip(
            "勾选后：导出 PDF 时，把上方关键词规则应用到书签（目录）标题——\n"
            "设置了\"记录|下载\"则书签中\"记录\"改写为\"下载\"；\n"
            "仅设关键词（无替换文本）则从书签中删除该词。"
        )
        self.cb_bookmark_redact.stateChanged.connect(self._refresh_custom_summary)
        checks_box = QVBoxLayout()
        checks_box.setContentsMargins(0, 0, 0, 0)
        checks_box.setSpacing(8)
        checks_box.addWidget(self.cb_manual_replace_prompt)
        checks_box.addWidget(self.cb_bookmark_redact)
        # v40.1.4（用户反馈 #3）：一键清空关键词输入框（顶格与左侧勾选框上沿平齐）
        btn_clear_kw = QPushButton("清空")
        btn_clear_kw.setProperty("pgRole", "danger")
        btn_clear_kw.setToolTip("清空上方关键词输入框的全部内容（保存设置后生效）")
        btn_clear_kw.clicked.connect(self._clear_custom_keywords)
        opts_row = self.keyword_options = QHBoxLayout()
        opts_row.setContentsMargins(0, 0, 0, 0)
        opts_row.setSpacing(8)
        opts_row.addLayout(checks_box, 1)
        opts_row.addWidget(btn_clear_kw, 0, Qt.AlignmentFlag.AlignTop)
        left_panel.addLayout(opts_row)
        layout.addWidget(self.settings_left_field_card)
        self.settings_right_field_card = self._word_rules()
        layout.addWidget(self.settings_right_field_card)
        self.lbl_custom_summary = caption("", "settingsSectionSummary", wrap=True)
        layout.addWidget(self.lbl_custom_summary)
        return page

    def _word_rules(self):
        card = QFrame()
        right_panel = QVBoxLayout(card)
        right_panel.setContentsMargins(0, 0, 0, 0)
        right_panel.setSpacing(10)
        right_panel.addWidget(self._create_settings_divider())
        right_panel.addWidget(caption("Word 替换规则", "settingsSectionTitle"))
        replacement_row = QHBoxLayout()
        replacement_row.addWidget(caption("统一替换文本"))
        self.input_replacement_text = QLineEdit(self.replacement_text)
        self.input_replacement_text.setPlaceholderText("[已脱敏]")
        self.input_replacement_text.textChanged.connect(self._refresh_custom_summary)
        replacement_row.addWidget(self.input_replacement_text, 1)
        right_panel.addLayout(replacement_row)
        buttons = QHBoxLayout()
        self.btn_edit_word_rules = action("打开替换规则设置", self._open_word_rules_editor, "list", "emphasis")
        buttons.addWidget(self.btn_edit_word_rules)
        buttons.addWidget(action("恢复默认替换词", self._reset_replacement_text, "reset", "link"))
        buttons.addStretch()
        right_panel.addLayout(buttons)
        self.lbl_word_rule_count = QLabel("")
        self.lbl_word_rule_count.setObjectName("settingsFieldNote")
        self.lbl_word_rule_count.setWordWrap(True)
        right_panel.addWidget(self.lbl_word_rule_count)
        word_rules_hint = QLabel("批量 Word 替换会直接复用这里的规则结构，不需要另外维护一套。")
        word_rules_hint.setWordWrap(True)
        word_rules_hint.setObjectName("settingsFieldNote")
        right_panel.addWidget(word_rules_hint)
        right_panel.addStretch()
        return card

    def _precision_page(self):
        page, layout = self._page()
        layout.addWidget(caption("扫描模式", "settingsSectionTitle"))
        h_precision = QHBoxLayout()
        h_precision.addWidget(caption("识别精度"))
        h_precision.addStretch()
        self.combo_precision = _NavigationComboBox()
        # v37.0: 从配置动态添加扫描级别选项
        for level in self.available_levels:
            label = self.level_labels.get(str(level), f"{level}x")
            self.combo_precision.addItem(label, level)
        idx = self.combo_precision.findData(self.scan_level)
        self.combo_precision.setCurrentIndex(idx if idx >= 0 else 1)
        self.combo_precision.currentIndexChanged.connect(self._refresh_precision_summary)
        h_precision.addWidget(self.combo_precision)
        layout.addLayout(h_precision)
        layout.addWidget(caption("正常情况下保持默认即可。模式越高越细，但速度也会更慢。", "settingsFieldNote", wrap=True))
        layout.addWidget(self._create_settings_divider())
        title = QHBoxLayout()
        title.addWidget(caption("覆盖微调", "settingsSectionTitle"))
        title.addStretch()
        title.addWidget(action("恢复推荐值", self._reset_precision_defaults, "reset", "link"))
        layout.addLayout(title)
        h_calibrate = QHBoxLayout()
        v_cal_1 = QVBoxLayout()
        label_offset_x = QLabel("向左修正(pt):")
        label_offset_x.setObjectName("settingsFieldLabel")
        v_cal_1.addWidget(label_offset_x)
        self.spin_offset_x = QSpinBox()
        self.spin_offset_x.setRange(*self.x_range[:2])
        self.spin_offset_x.setValue(self.offset_x)
        self.spin_offset_x.valueChanged.connect(self._refresh_precision_summary)
        v_cal_1.addWidget(self.spin_offset_x)

        v_cal_2 = QVBoxLayout()
        label_offset_w = QLabel("宽度收缩(pt):")
        label_offset_w.setObjectName("settingsFieldLabel")
        v_cal_2.addWidget(label_offset_w)
        self.spin_offset_w = QSpinBox()
        self.spin_offset_w.setRange(*self.w_range[:2])
        self.spin_offset_w.setValue(self.offset_w)
        self.spin_offset_w.valueChanged.connect(self._refresh_precision_summary)
        v_cal_2.addWidget(self.spin_offset_w)

        h_calibrate.addLayout(v_cal_1)
        h_calibrate.addLayout(v_cal_2)
        layout.addLayout(h_calibrate)
        calibrate_tip = QLabel("提示：对扫描区域 / 嵌入图片区域生效")
        calibrate_tip.setObjectName("settingsFieldNote")
        calibrate_tip.setWordWrap(True)
        layout.addWidget(calibrate_tip)

        self.cb_enhance = QCheckBox("图像增强补读（含手写文字）")
        self.cb_enhance.setToolTip("先识别原图，再补读部分漏行和低置信文字。新增位置须在脱敏复核中对照原图确认。")
        self.cb_enhance.setChecked(self.use_enhance)
        self.cb_enhance.toggled.connect(self._refresh_precision_summary)
        layout.addWidget(self.cb_enhance)
        self.lbl_precision_summary = caption("", "settingsSectionSummary", wrap=True)
        layout.addWidget(self.lbl_precision_summary)
        return page

    def _detection_page(self):
        page, layout = self._page()
        title = QHBoxLayout()
        title.addWidget(caption("检测框调节", "settingsSectionTitle"))
        title.addStretch()
        title.addWidget(action("恢复 0%", self._reset_ocr_adjustment, "reset", "link"))
        layout.addLayout(title)

        # v37.3.5: 检测框大小调节（支持负值扩大、正值收缩）
        # 读取当前配置值（新配置名）
        adjust_ratio = self.config.get("ocr.box_adjust_ratio", 0.0) if self.config else 0.0

        # v37.7.18 cp50: 滑块范围动态读取 ocr.box_adjust_range 配置（修复死配置）
        box_adjust_range = self.config.get("ocr.box_adjust_range", [-0.3, 0.5]) if self.config else [-0.3, 0.5]
        slider_min = round(box_adjust_range[0] * 100)  # -0.3 -> -30
        slider_max = round(box_adjust_range[1] * 100)  # 0.5 -> 50

        self.slider_adjust = QSlider(Qt.Orientation.Horizontal)
        self.slider_adjust.setRange(slider_min, slider_max)
        # 整数百分比回读，避免 ±0.29 的浮点误差被直接截断成 ±28%。
        self.slider_adjust.setValue(round(adjust_ratio * 100))
        self.slider_adjust.valueChanged.connect(self._on_adjust_changed)
        example = DetectionExample(self.slider_adjust)
        layout.addWidget(example)
        row = QHBoxLayout()
        row.addWidget(caption("扩大", "settingsFieldNote"))
        row.addStretch()
        self.label_adjust_value = caption(f"{self.slider_adjust.value()}%", "settingsSectionSummary")
        row.addWidget(self.label_adjust_value)
        row.addStretch()
        row.addWidget(caption("收缩", "settingsFieldNote"))
        layout.addLayout(row)
        self.slider_adjust.setAccessibleName("检测框调节")
        layout.addWidget(self.slider_adjust)
        layout.addWidget(caption("负值扩大，正值收缩。保持 0% 时使用原始范围。", wrap=True))
        layout.addWidget(caption("框线为位置示意，实际范围请在原页核对。使用 RapidOCR 引擎。",
                                 "settingsFieldNote", wrap=True))
        self.lbl_ocr_summary = caption("", "settingsSectionSummary", wrap=True)
        layout.addWidget(self.lbl_ocr_summary)
        return page

    def _create_pdf_navigation_section(self):
        card, layout = self._page()
        layout.addWidget(caption("浏览与手势", "settingsSectionTitle"))
        lead = QLabel("仅调整 PDF 和图片工作台。页内滚动仍由系统控制，不改变遮罩或导出内容。")
        lead.setObjectName("settingsSectionLead")
        lead.setWordWrap(True)
        layout.addWidget(lead)

        levels = (("gentle", "柔和"), ("balanced", "标准（推荐）"), ("fast", "灵敏"))
        windows = self._navigation_platform == "win32"
        options = []
        if not windows:
            options.append(("pinch", "触控板双指捏合", levels))
        options.extend((
            ("wheel", "Ctrl + 滚轮缩放" if windows else "Ctrl / ⌘ + 滚轮缩放", levels),
            ("edge", "页边滚动翻页", (("guarded", "稳健（推荐）"), ("quick", "灵敏"), ("off", "关闭自动翻页"))),
        ))
        fields = QGridLayout()
        fields.setHorizontalSpacing(12)
        fields.setVerticalSpacing(22)
        fields.setColumnStretch(0, 1)
        self._pdf_navigation_inputs = {}
        for row, (key, title, choices) in enumerate(options):
            combo = _NavigationComboBox()
            combo.setMinimumWidth(172)
            for value, label in choices:
                combo.addItem(label, value)
            combo.setCurrentIndex(combo.findData(getattr(self.pdf_navigation, key)))
            label = QLabel(title)
            label.setBuddy(combo)
            fields.addWidget(label, row, 0)
            fields.addWidget(combo, row, 1)
            self._pdf_navigation_inputs[key] = combo
        layout.addLayout(fields)

        if windows:
            windows_hint = QLabel("如果触控板的捏合由 Windows 转成 Ctrl + 滚轮，也使用上面的缩放档位。")
            windows_hint.setObjectName("settingsFieldNote")
            windows_hint.setWordWrap(True)
            layout.addWidget(windows_hint)
        hint = QLabel("关闭自动翻页后，仍可用上一页 / 下一页、PageUp / PageDown 或 Shift + 滚轮翻页。")
        hint.setObjectName("settingsFieldNote")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        return card
