# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Shared, non-destructive configuration recovery for both runtime readers."""
import copy
import json
import math
import os
from pathlib import Path
import re
import tempfile


def _fill(settings, defaults, errors, prefix=""):
    for key, default in defaults.items():
        path = f"{prefix}.{key}" if prefix else key
        if key not in settings:
            settings[key] = copy.deepcopy(default)
            continue
        value = settings[key]
        if isinstance(default, dict) and isinstance(value, dict):
            # A partial navigation profile is itself a valid user preference.
            if path != "ui.pdf_navigation":
                _fill(value, default, errors, path)
            continue
        if type(default) in (int, float):
            valid = type(value) in (int, float) and abs(value) < 1e9 and math.isfinite(value)
        else:
            valid = isinstance(value, type(default))
        if not valid:
            errors.append(path)
            settings[key] = copy.deepcopy(default)


def _validate(settings, defaults, errors):
    rules = settings["redaction"]["default_rules"]
    for name, rule in list(rules.items()):
        pattern = rule.get("pattern") if isinstance(rule, dict) else rule
        try:
            if isinstance(pattern, str) and pattern.strip():
                re.compile(pattern)
                continue
        except (re.error, RecursionError, OverflowError):
            pass
        errors.append("rule")
        if name in defaults["redaction"]["default_rules"]:
            rules[name] = copy.deepcopy(defaults["redaction"]["default_rules"][name])
        else:
            del rules[name]

    prefs = settings["ui"]["scan_preferences"]
    if any(not isinstance(name, str) or name not in rules for name in prefs["rule_names"]):
        errors.append("rule_names")
        prefs["rule_names"] = list(defaults["ui"]["scan_preferences"]["rule_names"])
    redaction = settings["redaction"]
    for field in ("person_name_titles", "custom_keyword_rules"):
        if field == "person_name_titles":
            good = [s for s in redaction[field] if isinstance(s, str) and s.strip()]
        else:
            good = [r for r in redaction[field] if isinstance(r, dict)
                    and isinstance(r.get("find"), str) and isinstance(r.get("replace", ""), str)
                    and isinstance(r.get("enabled", True), bool)]
        if len(good) != len(redaction[field]):
            errors.append(field)
            redaction[field] = good
    scan = redaction["scan"]
    if not 0.5 <= scan["default_level"] <= 4:
        scan["default_level"] = defaults["redaction"]["scan"]["default_level"]
        errors.append("default_level")
    if not scan["available_levels"] or any(
            type(x) not in (int, float) or not 0.5 <= x <= 4 for x in scan["available_levels"]):
        scan["available_levels"] = list(defaults["redaction"]["scan"]["available_levels"])
        errors.append("available_levels")
    for field in ("x_range", "w_range"):
        values = redaction["offset"][field]
        if (len(values) != 2 or any(type(x) is not int for x in values)
                or not -1000 <= values[0] <= values[1] <= 1000):
            redaction["offset"][field] = list(defaults["redaction"]["offset"][field])
            errors.append(field)


def read_settings(reader, defaults):
    """Read once. Preserve broken bytes until an explicit save has a backup."""
    path = Path(reader._config_path)
    reader.recovery_notice = ""
    reader._invalid_original = None
    reader._read_error = False
    if not path.exists():
        return copy.deepcopy(defaults)
    try:
        original = path.read_bytes()
    except OSError:
        reader.recovery_notice = "原配置无法读取，已临时使用默认设置。请核对扫描规则。"
        reader._read_error = True
        return copy.deepcopy(defaults)
    errors = []
    try:
        data = json.loads(original.decode("utf-8-sig"))
        if not isinstance(data, dict) or not data:
            raise ValueError
    except (ValueError, RecursionError):
        data = {}
        errors.append("json")
    _fill(data, defaults, errors)
    _validate(data, defaults, errors)
    if errors:
        reader._invalid_original = original
        reader.recovery_notice = ("配置不完整或损坏，异常项已采用默认值。请核对设置中的规则和关键词。"
                                  "下次保存设置时会在本机保留原配置备份。")
    return data


def save_settings_file(reader):
    """Never clobber unreadable bytes, a failed backup, or an existing temp file."""
    if getattr(reader, "_read_error", False):
        return False
    path = Path(reader._config_path)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    payload = json.dumps(reader._config, indent=2, ensure_ascii=False, allow_nan=False).encode("utf8")
    original = getattr(reader, "_invalid_original", None)
    if original is not None:
        if path.read_bytes() != original:
            return False
        fd, _ = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".invalid-")
        with os.fdopen(fd, "wb") as f:
            f.write(original)
            f.flush()
            os.fsync(f.fileno())
        reader._invalid_original = None
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix="pg_config_", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(payload)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
        reader.recovery_notice = ""
        return True
    finally:
        try:
            os.unlink(tmp)
        except FileNotFoundError:
            pass
