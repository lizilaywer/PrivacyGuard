# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""
临时文件管理器

v36.5: 模块化拆分，从 main.py 提取
安全特性:
- 使用 atexit 注册退出清理钩子
- 类级别注册表追踪所有实例
- 线程锁保护
"""

import os
import shutil
import stat
import threading
import atexit
import tempfile
from weakref import WeakSet

# cp90: 应用专属临时文件前缀（PrivacyGuard User Data），用于安全识别崩溃残留，
# 避免“清理使用痕迹”误伤其他程序的 temp 文件
TEMP_PREFIX = "pgud_"


def _identity(info):
    return info.st_dev, info.st_ino


def _release_owned(path, expected, *, directory):
    """同名替换、链接或 Windows 重解析点不属于正在清理的工作副本。"""
    try:
        info = os.lstat(path)
    except FileNotFoundError:
        return True
    if (expected != _identity(info) or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
            or not (stat.S_ISDIR(info.st_mode) if directory else stat.S_ISREG(info.st_mode))):
        return False
    if directory:
        shutil.rmtree(path)
    else:
        os.unlink(path)
    return True


class TempFileManager:
    """统一临时文件管理器，确保资源正确释放（v36.5: 线程安全版）

    安全特性:
    - 使用 atexit 注册退出清理钩子，确保程序退出时自动清理
    - 类级别注册表追踪所有实例
    - 使用具体异常类型处理删除错误 (OSError, IOError)
    - 防止临时文件泄露
    - v36.5: 添加线程锁保护，确保多线程安全

    使用示例:
        manager = TempFileManager()
        temp_file = manager.create_temp_file(suffix='.pdf')
        temp_dir = manager.create_temp_dir()
        # 文件在程序退出时自动清理（无需手动调用 cleanup）
    """

    # 类级别注册表，跟踪所有实例
    _instances = WeakSet()
    _global_lock = threading.Lock()  # v36.5: 类级别锁

    def __init__(self):
        self.temp_files = []
        self.temp_dirs = []
        self._identities = {}
        self._instance_lock = threading.Lock()  # v36.5: 实例级别锁
        # 注册到类级别列表
        with TempFileManager._global_lock:
            TempFileManager._instances.add(self)
        # 注册 atexit 清理（只注册一次）
        self._register_atexit()

    @classmethod
    def _register_atexit(cls):
        """注册 atexit 清理函数（只注册一次）"""
        if not hasattr(cls, '_atexit_registered'):
            atexit.register(cls._cleanup_all)
            cls._atexit_registered = True

    @classmethod
    def _cleanup_all(cls):
        """清理所有实例的临时文件（atexit 回调）"""
        with cls._global_lock:
            instances = list(cls._instances)
        for instance in instances:
            try:
                instance.cleanup()
            except Exception:
                pass  # 清理失败不抛出异常

    def create_temp_file(self, suffix='', content=None):
        """创建临时文件并追踪（v36.5: 线程安全；cp90: 加应用专属前缀）"""
        temp = tempfile.NamedTemporaryFile(prefix=f"{TEMP_PREFIX}p{os.getpid()}_", suffix=suffix, delete=False)
        temp_name = temp.name
        with self._instance_lock:
            self.temp_files.append(temp_name)
            self._identities[temp_name] = _identity(os.fstat(temp.fileno()))
        try:
            with temp:
                if content:
                    temp.write(content)
        except BaseException:
            self.release_file(temp_name)
            raise
        return temp_name

    def create_temp_dir(self):
        """创建临时目录并追踪（v36.5: 线程安全；cp90: 加应用专属前缀）"""
        temp_dir = tempfile.mkdtemp(prefix=f"{TEMP_PREFIX}p{os.getpid()}_")

        # v36.5: 线程安全地添加到列表
        with self._instance_lock:
            self.temp_dirs.append(temp_dir)
            self._identities[temp_dir] = _identity(os.lstat(temp_dir))

        return temp_dir

    def _release(self, path, *, directory):
        paths = self.temp_dirs if directory else self.temp_files
        with self._instance_lock:
            if not path or path not in paths:
                return False
            try:
                if not _release_owned(path, self._identities.get(path), directory=directory):
                    return False
            except OSError:
                return False  # 保留登记，退出时可以重试
            paths.remove(path)
            self._identities.pop(path, None)
            return True

    def release_file(self, path):
        return self._release(path, directory=False)

    def release_dir(self, path):
        return self._release(path, directory=True)

    def cleanup(self):
        """v36.5: 只回收已登记的对象，错误信息不含用户路径。"""
        with self._instance_lock:
            files, dirs = self.temp_files[:], self.temp_dirs[:]
        errors = ["清理文件失败" for path in files if not self.release_file(path)]
        errors.extend("清理目录失败" for path in dirs if not self.release_dir(path))
        return errors

    def __del__(self):
        """析构时自动清理（作为后备）"""
        try:
            self.cleanup()
        except Exception:
            pass


def active_temp_entries():
    """cp90: 当前进程所有实例正在追踪的临时文件/目录绝对路径集合。"""
    active = set()
    with TempFileManager._global_lock:
        instances = list(TempFileManager._instances)
    for inst in instances:
        try:
            with inst._instance_lock:
                for p in inst.temp_files + inst.temp_dirs:
                    active.add(os.path.abspath(p))
        except Exception:
            continue
    return active


def list_stale_temp_entries():
    """cp90: 扫描系统 temp 目录下 pgud_ 前缀的残留条目（崩溃/异常退出遗留）。

    排除本进程活跃实例正在追踪的路径（避免删除正在使用的临时文件）。
    返回绝对路径列表。
    """
    tmp_root = tempfile.gettempdir()
    active = active_temp_entries()
    stale = []
    try:
        names = os.listdir(tmp_root)
    except OSError:
        return stale
    for name in names:
        if not name.startswith(TEMP_PREFIX):
            continue
        full = os.path.abspath(os.path.join(tmp_root, name))
        if full in active:
            continue
        if name.startswith(TEMP_PREFIX + "p"):
            pid = name[len(TEMP_PREFIX) + 1:].split("_", 1)[0]
            if pid.isdecimal():
                try:
                    from psutil import pid_exists
                    if pid_exists(int(pid)):
                        continue
                except (OSError, ValueError, OverflowError, ImportError):
                    continue
        stale.append(full)
    return stale
