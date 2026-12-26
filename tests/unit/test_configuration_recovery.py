# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Damaged local configuration must not silently disable redaction."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from main import SimpleConfig
from privacyguard.utils.config import DEFAULT_CONFIG, ConfigManager


class LocalManager(ConfigManager):
    _instance = None


class ConfigurationRecovery(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "config.json"

    def test_corrupt_input_recoverable_with_both_readers(self):
        for constructor in (SimpleConfig, LocalManager):
            for content in (b'{"redaction":', b'\xfe\xff', b'null', b'{}',
                            b'{"redaction":{"person_name_titles":false}}'):
                with self.subTest(constructor=constructor, size=len(content)):
                    LocalManager._instance = None
                    self.path.write_bytes(content)
                    cfg = constructor(str(self.path))
                    self.assertEqual(self.path.read_bytes(), content)
                    self.assertTrue(cfg.recovery_notice)
                    self.assertIsInstance(cfg.get("redaction.person_name_titles"), list)
                    self.assertEqual(set(cfg.get_redaction_rules()),
                                     set(DEFAULT_CONFIG["redaction"]["default_rules"]))
                    for rule in cfg.get("ui.scan_preferences.rule_names"):
                        self.assertTrue(cfg.get_redaction_rules()[rule]["pattern"])

    def test_valid_preferences_preserved_and_malformed_rule_repaired(self):
        prefs = {"rule_names": ["称谓人名"], "enhance": True}
        values = {"ui": {"scan_preferences": prefs},
                  "redaction": {"default_rules": {"手机号码": {"pattern": "("}},
                                "custom_keywords": "测试甲", "person_name_titles": 4}}
        self.path.write_text(json.dumps(values), "utf8")
        previous = self.path.read_bytes()
        cfg = SimpleConfig(str(self.path))
        self.assertEqual(cfg.get("ui.scan_preferences"), prefs)
        self.assertEqual(cfg.get("redaction.custom_keywords"), "测试甲")
        self.assertEqual(cfg.get("redaction.default_rules.手机号码.pattern"),
                         DEFAULT_CONFIG["redaction"]["default_rules"]["手机号码"]["pattern"])
        self.assertTrue(cfg.save())
        backups = list(self.path.parent.glob("config.json.invalid-*"))
        self.assertEqual(len(backups), 1)
        self.assertEqual(backups[0].read_bytes(), previous)
        self.assertEqual(SimpleConfig(str(self.path)).get("ui.scan_preferences"), prefs)

    def test_intentionally_empty_rules_are_not_reenabled(self):
        self.path.write_text('{"ui":{"scan_preferences":{"rule_names":[],"enhance":true}}}', "utf8")
        self.assertEqual(SimpleConfig(str(self.path)).get("ui.scan_preferences.rule_names"), [])

    def test_failed_backup_never_overwrites_bad_input(self):
        self.path.write_bytes(b'{"private":')
        cfg = SimpleConfig(str(self.path))
        with patch("tempfile.mkstemp", side_effect=PermissionError):
            self.assertFalse(cfg.save())
        self.assertEqual(self.path.read_bytes(), b'{"private":')
