# -*- coding: utf-8 -*-
# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""cp88: 脱敏会话草稿存储（会话恢复 A1）。

设计（D1 铁律：纯逻辑不依赖 GUI/Qt）：
- 草稿集中存放于应用数据目录 sessions/ 下，不在用户 PDF 旁生成 sidecar
- 指纹 = 路径 + 文件大小 + mtime；草稿文件名 = sha1(路径)[:16] + .pgdraft.json
- 轻重分离：遮罩数据（元组结构，来自 snapshot_page_data）只写轻量 JSON；
  页面结构被修改过（旋转/插入/删除）时 doc 字节流写同名 .pdfsnap 旁文件
- 损坏 JSON 容错返回 None，不抛异常
"""
import hashlib
import json
import logging
import os
import time
import tempfile
import re
from functools import lru_cache

logger = logging.getLogger(__name__)


DRAFT_VERSION = 1


def _default_base_dir():
    """应用数据目录（延迟计算，测试可注入 base_dir 覆盖）。"""
    if os.name == "nt":
        root = os.environ.get("APPDATA") or os.path.expanduser("~")
    else:
        root = os.path.expanduser("~/Library/Application Support") \
            if os.uname().sysname == "Darwin" else os.path.expanduser("~/.local/share")
    return os.path.join(root, "PrivacyGuard", "sessions")


@lru_cache(maxsize=32)
def _file_digest(path, identity):
    digest = hashlib.sha256()
    with open(path, "rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def build_fingerprint(pdf_path):
    """Cache by file identity and nanosecond timestamps, never by path alone."""
    try:
        st = os.stat(pdf_path)
        identity = (st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns)
        return {"size": st.st_size, "mtime": int(st.st_mtime),
                "sha256": _file_digest(os.path.abspath(pdf_path), identity)}
    except OSError:
        return None


def _atomic_write(path, data):
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), prefix=".pgdraft-")
    try:
        with os.fdopen(fd, "wb") as file:
            file.write(data)
            file.flush()
            os.fsync(file.fileno())
        os.replace(tmp, path)
    finally:
        try:
            os.remove(tmp)
        except FileNotFoundError:
            pass


def _discard(path):
    try:
        os.remove(path)
    except FileNotFoundError:
        return True
    except OSError as error:
        logger.warning("[cp88] 草稿未清除: %s", type(error).__name__)
        return False
    return True


def flush_pending_draft(window):
    """cp88: 打开下一份或退出前，只提交还在等待自动保存的变更。"""
    timer = getattr(window, "_draft_timer", None)
    if timer is not None and timer.isActive():
        timer.stop()
        window._flush_session_draft()


def finish_draft(window):
    """Only invoked after publication, reset or explicit rejection of this draft."""
    timer = getattr(window, "_draft_timer", None)
    if timer is not None:
        timer.stop()
    # If another mask is added later, the removed structural snapshot needs
    # to be created from the current working copy, not an obsolete sidecar.
    window._draft_pdf_bytes_pending = bool(getattr(window, "_pdf_modified", False))
    if getattr(window, "_draft_unresolved", False):
        return "旧草稿尚未恢复，仍保存在本机。"
    if not getattr(window, "file_path", None) or not hasattr(window, "_session_store"):
        return ""
    try:
        if window._session_store.delete_draft(window.file_path) is not False:
            return ""
    except (OSError, ValueError, RuntimeError) as error:
        logger.warning("[cp88] 草稿清理异常: %s", type(error).__name__)
    return "本机草稿未完全清除，可能含有原文。请关闭占用程序后使用“清理使用痕迹”。"


def _draft_key(pdf_path):
    normalized = os.path.abspath(pdf_path or "").lower()
    return hashlib.sha1(normalized.encode("utf-8", "replace")).hexdigest()[:16]


class SessionStore:
    """草稿读写（每个 PDF 路径一份草稿，新的覆盖旧的）。"""

    def __init__(self, base_dir=None):
        self.base_dir = base_dir or _default_base_dir()

    # --- 路径 ---

    def _draft_path(self, pdf_path):
        return os.path.join(self.base_dir, _draft_key(pdf_path) + ".pgdraft.json")

    def _snap_path(self, pdf_path):
        return os.path.join(self.base_dir, _draft_key(pdf_path) + ".pdfsnap")

    # --- 写 ---

    def _slots(self, pdf_path):
        base = self._snap_path(pdf_path)
        return base, base[:-8] + ".next.pdfsnap"

    def _bound_snap(self, pdf_path, draft):
        # Only ever open the two paths derived locally from the source key.
        return next((p for p in self._slots(pdf_path)
                     if draft.get("pdf_snap") == os.path.basename(p)), None)

    def save_draft(self, pdf_path, page_data_snapshot, current_page=0,
                   mask_color=(0, 0, 0), pdf_modified=False, pdf_bytes=None,
                   processed_pages=(), bookmarks=None, targeted_incomplete=False):
        """cp88: Publish the JSON pointer last. A failed commit leaves the last pair intact."""
        fp = build_fingerprint(pdf_path)
        if fp is None:
            return None
        fresh = None
        try:
            os.makedirs(self.base_dir, mode=0o700, exist_ok=True)
            try:
                os.chmod(self.base_dir, 0o700)
            except OSError:
                pass
            prior, match = self.load_draft(pdf_path)
            prior = prior or {}
            old = self._bound_snap(pdf_path, prior)
            snap_file = digest = None
            if pdf_bytes:
                fresh = next(p for p in self._slots(pdf_path) if p != old)
                _atomic_write(fresh, pdf_bytes)
                digest = hashlib.sha256(pdf_bytes).hexdigest()
                snap_file = fresh
            elif pdf_modified:
                if match != "exact" or not old or not os.path.isfile(old):
                    return None
                digest = prior.get("snap_sha256")
                if not digest:
                    return None
                snap_file = old
            draft = {
                "version": DRAFT_VERSION,
                "fingerprint": fp,
                "saved_at": time.time(),
                "current_page": int(current_page),
                "mask_color": list(mask_color),
                "pdf_modified": bool(pdf_modified),
                "pdf_snap": os.path.basename(snap_file) if snap_file else None,
                "snap_sha256": digest,
                "processed_pages": sorted(processed_pages),
                "targeted_incomplete": bool(targeted_incomplete),
                "bookmarks": bookmarks,
                "page_data": {str(pn): entry for pn, entry in (page_data_snapshot or {}).items()},
            }
            path = self._draft_path(pdf_path)
            _atomic_write(path, json.dumps(draft, ensure_ascii=False, allow_nan=False).encode("utf8"))
            for file in self._slots(pdf_path):
                if file != snap_file:
                    _discard(file)
            return path
        except (OSError, ValueError, TypeError) as error:
            if fresh:
                _discard(fresh)
            logger.warning("[cp88] 草稿保存失败: %s", type(error).__name__)
            return None

    def has_draft(self, pdf_path):
        return os.path.isfile(self._draft_path(pdf_path))

    def load_draft(self, pdf_path):
        """加载草稿并核对指纹。

        Returns:
            (draft_dict, match) — match 为 "exact"（指纹全匹配）或
            "path_only"（路径匹配但 size/mtime 变化）；无草稿/损坏返回 (None, None)。
            draft_dict["page_data"] 已还原为 {int页码: {"ocr": [(x,y,w,h,replace)...]}}。
        """
        path = self._draft_path(pdf_path)
        try:
            with open(path, "r", encoding="utf-8") as f:
                draft = json.load(f)
        except (OSError, json.JSONDecodeError, UnicodeDecodeError):
            return None, None
        if not isinstance(draft, dict) or draft.get("version") != DRAFT_VERSION:
            return None, None

        current_fp = build_fingerprint(pdf_path)
        saved_fp = draft.get("fingerprint") or {}
        if not isinstance(saved_fp, dict):
            return None, None
        if current_fp is None:
            return None, None
        match = "exact" if (saved_fp.get("size") == current_fp["size"]
                            and saved_fp.get("mtime") == current_fp["mtime"]
                            and ("sha256" not in saved_fp or saved_fp["sha256"] == current_fp["sha256"])) else "path_only"

        try:
            restored = {}
            for pn_str, entry in (draft.get("page_data") or {}).items():
                restored[int(pn_str)] = {
                    k: ([tuple(t) for t in items] if k in ("ocr", "manual", "_pending") else items) for k, items in entry.items()
                }
            draft["page_data"] = restored
        except (ValueError, TypeError, AttributeError):
            return None, None
        return draft, match

    def load_pdf_snap(self, pdf_path, draft=None):
        """Bind the selected bytes to the exact JSON revision being restored."""
        if draft is None:
            draft, _ = self.load_draft(pdf_path)
        path = self._bound_snap(pdf_path, draft or {})
        if not path:
            return None
        try:
            with open(path, "rb") as f:
                data = f.read()
            if "snap_sha256" in draft and hashlib.sha256(data).hexdigest() != draft["snap_sha256"]:
                return None
            return data
        except OSError:
            return None

    def delete_draft(self, pdf_path):
        # Always attempt both snapshot slots even when the first file is locked.
        return all([_discard(p) for p in (self._draft_path(pdf_path), *self._slots(pdf_path))])

    def list_drafts(self):
        """返回 [(草稿路径, saved_at)]，按时间降序；目录不存在返回空。"""
        try:
            names = os.listdir(self.base_dir)
        except OSError:
            return []
        out = []
        for name in names:
            if not re.fullmatch(r"[a-f0-9]{16}\.pgdraft\.json", name):
                continue
            full = os.path.join(self.base_dir, name)
            try:
                with open(full, "r", encoding="utf-8") as f:
                    record = json.load(f)
                    saved_at = float(record.get("saved_at", 0)) if isinstance(record, dict) else 0
            except (OSError, json.JSONDecodeError, UnicodeDecodeError, ValueError, TypeError):
                saved_at = 0
            out.append((full, saved_at))
        out.sort(key=lambda t: t[1], reverse=True)
        return out

    def prune_drafts(self, keep=20):
        """LRU 淘汰：保留最近 keep 份，删除更旧的（含其 pdfsnap 旁文件）。"""
        removed = 0
        for full, _saved in self.list_drafts()[keep:]:
            snap = full.removesuffix(".pgdraft.json") + ".pdfsnap"
            for p in (full, snap, snap[:-8] + ".next.pdfsnap"):
                try:
                    os.remove(p)
                    removed += 1
                except OSError:
                    pass
        return removed

    def clear_all(self):
        """清空全部草稿，返回删除的草稿份数。"""
        count = 0
        for full, _saved in self.list_drafts():
            snap = full.removesuffix(".pgdraft.json") + ".pdfsnap"
            if all([_discard(p) for p in (full, snap, snap[:-8] + ".next.pdfsnap")]):
                count += 1
        return count
