# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Native Windows x64 release builder. Never cross-compile or hide a failed gate."""

from contextlib import contextmanager
import hashlib
import importlib.util
from importlib.metadata import version as distribution_version
import json
import os
import re
import shutil
import stat
import struct
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts"))
from release_inventory import build_inventory, private_input, verify_smoke_result  # noqa: E402


def extended_directory(path):
    """Avoid MAX_PATH when PyInstaller copies nested Qt libraries on Windows."""
    raw = str(path)
    if sys.platform != "win32" or raw.startswith("\\\\?\\") or len(raw) < 100:
        return path
    absolute = os.path.abspath(raw)
    if absolute.startswith("\\\\"):
        return Path("\\\\?\\UNC\\" + absolute[2:])
    return Path("\\\\?\\" + absolute)


def output_directory(root):
    """Never let a link redirect a build or cleanup outside this checkout."""
    dist = root / "dist/windows-portable"
    app = dist / "PrivacyGuard"
    for target in (dist.parent, dist, app):
        if target.is_symlink() or target.resolve() != target:
            raise ValueError(f"Unsafe build output: {target}")
    if app.exists() and any(app.iterdir()):
        if not (app / "PrivacyGuard.exe").is_file() or not (app / "_internal" / "version.txt").is_file():
            raise FileExistsError("Refusing to replace an unrecognized output folder")
    return extended_directory(dist)


def pe_machine(path):
    with Path(path).open("rb") as handle:
        header = handle.read(64)
        if len(header) != 64 or header[:2] != b"MZ":
            raise ValueError(f"Not a Windows PE file: {path}")
        offset = struct.unpack_from("<I", header, 60)[0]
        if not 64 <= offset <= 16 * 1024 * 1024:
            raise ValueError(f"Invalid PE header offset: {path}")
        handle.seek(offset)
        signature = handle.read(6)
        if len(signature) != 6 or signature[:4] != b"PE\0\0":
            raise ValueError(f"Invalid PE signature: {path}")
        return struct.unpack_from("<H", signature, 4)[0]


# Offscreen smoke tests alone cannot verify the native Windows platform or software renderer.
QT_RUNTIME = (
    "bin/QtWebEngineProcess.exe", "bin/Qt6WebEngineCore.dll", "bin/Qt6WebEngineWidgets.dll",
    "bin/Qt6WebChannel.dll", "bin/opengl32sw.dll", "bin/d3dcompiler_47.dll",
    "plugins/platforms/qwindows.dll", "plugins/platforms/qoffscreen.dll",
    "plugins/iconengines/qsvgicon.dll", "plugins/imageformats/qsvg.dll",
    "plugins/imageformats/qjpeg.dll", "plugins/imageformats/qtiff.dll", "plugins/imageformats/qwebp.dll",
    "resources/icudtl.dat", "resources/v8_context_snapshot.bin", "resources/qtwebengine_devtools_resources.pak",
    "resources/qtwebengine_resources.pak", "resources/qtwebengine_resources_100p.pak",
    "resources/qtwebengine_resources_200p.pak", "translations/qtwebengine_locales/zh-CN.pak",
    "translations/qtwebengine_locales/en-US.pak",
)


def _bundle_files(app_dir):
    """Check each directory before descending, including Windows junctions."""
    pending = [app_dir]
    while pending:
        path = pending.pop()
        info = path.lstat()
        if (stat.S_ISLNK(info.st_mode)
                or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
            raise ValueError(f"Unexpected symlink or reparse point: {path.relative_to(app_dir)}")
        if stat.S_ISDIR(info.st_mode):
            pending.extend(path.iterdir())
        elif stat.S_ISREG(info.st_mode):
            yield path
        else:
            raise ValueError(f"Unexpected file type: {path.relative_to(app_dir)}")


def validate_bundle(app_dir, version):
    errors, binaries = [], 0
    try:
        files = list(_bundle_files(app_dir))
    except (OSError, ValueError) as exc:
        return {"version": version, "target": "Windows-x64", "binary_count": 0, "errors": [str(exc)]}
    internal = app_dir / "_internal"
    for path in (app_dir / "PrivacyGuard.exe", internal / "version.txt",
                 internal / "config.json.template", internal / "assets/js/word_preview_interactive.js"):
        if not path.is_file():
            errors.append(f"Missing file: {path.relative_to(app_dir)}")
    # GPL 要求分发时附带许可证全文；NOTICE 是随代码的署名条款，两者缺一不可
    for path in (app_dir / "LICENSE", app_dir / "NOTICE"):
        if not path.is_file() or path.stat().st_size == 0:
            errors.append(f"Missing license file: {path.relative_to(app_dir)}")
    if (internal / "version.txt").exists() and (internal / "version.txt").read_text().strip() != version:
        errors.append("Embedded version.txt differs from source")
    for path in files:
        if path.name.lower() in {"icu.dll", "icuin.dll", "icuuc.dll"}:
            errors.append(f"Bundled file shadows Windows system ICU: {path.relative_to(app_dir)}")
        if private_input(path, bundle_resources=internal):
            errors.append(f"Private runtime data: {path.relative_to(app_dir)}")
        if path.suffix.lower() in {".exe", ".dll", ".pyd"}:
            try:
                if pe_machine(path) != 0x8664:
                    errors.append(f"Non-x64 binary: {path.relative_to(app_dir)}")
                binaries += 1
            except (ValueError, OSError) as exc:
                errors.append(str(exc))
    for name in ("PP-OCRv6_det_small.onnx", "PP-OCRv6_rec_small.onnx",
                 "ch_ppocr_mobile_v2.0_cls_mobile.onnx"):
        if not any(p.name == name and p.is_relative_to(internal) and p.stat().st_size for p in files):
            errors.append(f"Missing offline model: {name}")
    for name in ("vcruntime140.dll", "vcruntime140_1.dll", "msvcp140.dll"):
        if not (app_dir / name).is_file() and not (internal / name).is_file():
            errors.append(f"Missing portable VC++ runtime: {name}")
    for relative in QT_RUNTIME:
        asset = internal / "PyQt6/Qt6" / relative
        if not asset.is_file() or not asset.stat().st_size:
            errors.append(f"Missing Qt runtime: {relative}")
    return {"version": version, "target": "Windows-x64", "binary_count": binaries, "errors": errors}


def verify_onnx_binaries(source, bundled):
    """Reject missing or mixed-version native libraries before the smoke test."""
    def hashes(directory):
        result = {}
        for path in directory.iterdir():
            if path.is_file() and path.suffix.lower() in {".dll", ".pyd"}:
                with path.open("rb") as handle:
                    result[path.name] = hashlib.file_digest(handle, "sha256").hexdigest()
        return result

    expected = hashes(source)
    if not {"onnxruntime.dll", "onnxruntime_pybind11_state.pyd"}.issubset(expected):
        raise RuntimeError("Build interpreter lacks the required Windows ONNX Runtime libraries")
    if hashes(bundled) != expected:
        raise RuntimeError("Bundled ONNX Runtime libraries differ from the build interpreter")
    return expected


@contextmanager
def verification_workspace(prefix):
    """Only retry transient Windows locks in this run's unmodified scratch directory."""
    workspace = Path(tempfile.mkdtemp(prefix=prefix))
    original = workspace.lstat()
    location = workspace.resolve(strict=True)
    try:
        yield str(workspace)
    finally:
        delays = (0, .05, .1, .25, .5, 1, 2)
        for attempt, delay in enumerate(delays):
            if delay:
                time.sleep(delay)
            if (not os.path.samestat(workspace.lstat(), original)
                    or workspace.resolve(strict=True) != location):
                raise RuntimeError("Verification directory changed; refusing to remove it")
            try:
                shutil.rmtree(workspace)
            except OSError as exc:
                if getattr(exc, "winerror", None) not in (5, 32, 33, 145) or attempt == len(delays) - 1:
                    raise
            else:
                break


def verify_frozen_startup(executable, version, env, *, platform):
    """Run from an isolated directory without the build tree or Python on PATH."""
    with verification_workspace("pg-smoke-") as tmp:
        profile = Path(tmp)
        test_env = dict(env, APPDATA=tmp, LOCALAPPDATA=tmp, USERPROFILE=tmp,
                        HOME=tmp, TEMP=tmp, TMP=tmp, QT_QPA_PLATFORM=platform,
                        QTWEBENGINE_CHROMIUM_FLAGS="--disable-gpu")
        for key in ("PYTHONHOME", "PYTHONPATH", "VIRTUAL_ENV", "QT_PLUGIN_PATH",
                    "QML2_IMPORT_PATH", "QT_QPA_PLATFORM_PLUGIN_PATH", "QTWEBENGINEPROCESS_PATH"):
            test_env.pop(key, None)
        system = Path(test_env.get("SystemRoot", r"C:\Windows"))
        test_env["PATH"] = os.pathsep.join((str(system / "System32"), str(system)))
        report_path = profile / "result.json"
        result = subprocess.run([executable, "--self-test", f"--self-test-report={report_path}"],
                                cwd=profile, env=test_env, timeout=180, check=False)
        if not report_path.is_file():
            raise RuntimeError(f"Frozen self-test stopped before recording results (exit {result.returncode})")
        smoke = json.loads(report_path.read_text(encoding="utf-8"))
        verify_smoke_result(smoke, version, result.returncode)
        print(json.dumps(smoke, ensure_ascii=True), flush=True)
        return smoke


def archive_bundle(app_dir, destination, *, verify_unpacked=None):
    """Include _internal and hidden resource files, then CRC-check before publishing."""
    if destination.exists():
        raise FileExistsError(f"Refusing to overwrite release: {destination}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    fd, pending_name = tempfile.mkstemp(prefix="pg_windows_", suffix=".zip", dir=destination.parent)
    os.close(fd)
    pending = Path(pending_name)
    try:
        with zipfile.ZipFile(pending, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
            for path in sorted(_bundle_files(app_dir)):
                relative = path.relative_to(app_dir)
                # Directory data collected by PyInstaller can carry local
                # compile paths and pip's absolute wheel URL into a ZIP.
                parts = relative.parts
                if len(parts) >= 2 and parts[0] == "_internal" and (
                    "__pycache__" in parts
                    or (path.name == "direct_url.json" and path.parent.name.endswith(".dist-info"))
                    or (parts[1] in {"numpy", "shapely"} and "tests" in parts[2:-1])
                ):
                    continue
                if private_input(path, bundle_resources=app_dir / "_internal"):
                    raise ValueError("Private runtime data: archive cancelled")
                archive.write(path, (Path(app_dir.name) / relative).as_posix())
        with zipfile.ZipFile(pending) as archive:
            corrupt = archive.testzip()
            if corrupt:
                raise ValueError(f"ZIP CRC failure: {corrupt}")
            if verify_unpacked is not None:
                # Extract our own pending archive before publishing its final name or hash.
                with verification_workspace("pg-zip-") as tmp:
                    unpack = Path(tmp) / "便携 验证"
                    archive.extractall(extended_directory(unpack))
                    verify_unpacked(unpack / app_dir.name)
        pending.rename(destination)
    finally:
        pending.unlink(missing_ok=True)
    with destination.open("rb") as handle:
        digest = hashlib.file_digest(handle, "sha256").hexdigest()
    destination.with_suffix(destination.suffix + ".sha256").write_text(
        f"{digest}  {destination.name}\n", encoding="ascii")


def build():
    if sys.platform != "win32":
        raise RuntimeError("A native Windows x64 Python is required. This is not a cross-compiler.")
    if pe_machine(sys.executable) != 0x8664:
        raise RuntimeError("Use Windows x64 Python, not 32-bit or native ARM64 Python.")
    root = Path(__file__).resolve().parents[3]
    version = (root / "version.txt").read_text(encoding="utf-8").strip()
    if not re.fullmatch(r"\d+\.\d+\.\d+", version):
        raise ValueError("Invalid version.txt")
    requirements = (root / "requirements.txt").read_text(encoding="utf-8")
    pinned_ort = re.search(r"^onnxruntime==([^\s]+)$", requirements, re.MULTILINE)
    if not pinned_ort or distribution_version("onnxruntime") != pinned_ort.group(1):
        raise RuntimeError("Build with the ONNX Runtime version pinned in requirements.txt")
    ort_spec = importlib.util.find_spec("onnxruntime")
    if ort_spec is None or ort_spec.origin is None:
        raise RuntimeError("ONNX Runtime package path is unavailable")
    ort_source = Path(ort_spec.origin).parent / "capi"
    work = root / "build/windows-portable"
    dist = output_directory(root)
    app = dist / "PrivacyGuard"
    release = root / "releases/windows"
    destination = release / f"PrivacyGuard-v{version}-Windows-Portable.zip"
    if destination.exists():
        raise FileExistsError(f"Release already exists: {destination}")
    work.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, PYTHONUTF8="1", PYINSTALLER_CONFIG_DIR=str(work / "pyinstaller-cache"))
    # Avoid collecting a same-named DLL from an unrelated desktop program.
    windows_dir = Path(os.environ.get("SystemRoot", r"C:\Windows"))
    env["PATH"] = os.pathsep.join(str(path) for path in (
        Path(sys.executable).parent, Path(sys.base_prefix), windows_dir / "System32", windows_dir,
    ))

    def run(args, timeout=None, test=False):
        print("[RUN] " + subprocess.list2cmdline([str(a) for a in args]), flush=True)
        process_env = dict(env)
        if test:
            process_env.update(QT_QPA_PLATFORM="offscreen", QTWEBENGINE_CHROMIUM_FLAGS="--disable-gpu")
        subprocess.run([str(a) for a in args], cwd=root, env=process_env, check=True, timeout=timeout)

    py = sys.executable
    run([py, "-m", "pip", "check"])
    run([py, "-c", "import PyInstaller"])
    run([py, "-m", "compileall", "-q", "main.py", "privacyguard", "tests"])
    run([py, "-m", "unittest", "discover", "-s", "tests/unit", "-t", ".", "-p", "test_*.py"], test=True)
    run([py, "packaging/windows/scripts/verify_dependencies.py"])
    run([py, "packaging/windows/scripts/generate_version_info.py"])
    # Only this target is cleaned; macOS and installer outputs remain untouched.
    if app.exists():
        output_directory(root)
        shutil.rmtree(app)
    run([py, "-m", "PyInstaller", "--noconfirm", "--workpath", work,
         "--distpath", dist, "packaging/windows/config/PrivacyGuard_windows.spec"])
    for name in ("LICENSE", "NOTICE", "README.md"):
        shutil.copy2(root / name, app / name)
    shutil.copy2(root / "packaging/windows/scripts/launcher_wrapper.bat", app / "launcher_wrapper.bat")
    system = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32"
    for name in ("vcruntime140.dll", "vcruntime140_1.dll", "msvcp140.dll"):
        if not (app / "_internal" / name).exists() and not (app / name).exists() and (system / name).exists():
            shutil.copy2(system / name, app / name)
    report = validate_bundle(app, version)
    (work / "validation.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    if report["errors"]:
        raise RuntimeError("Bundle validation failed:\n" + "\n".join(report["errors"]))
    ort_hashes = verify_onnx_binaries(ort_source, app / "_internal" / "onnxruntime" / "capi")
    smoke = verify_frozen_startup(root / "dist/windows-portable/PrivacyGuard/PrivacyGuard.exe",
                                  version, env, platform="windows")
    report = validate_bundle(app, version)
    if report["errors"]:
        raise RuntimeError("Post-launch validation failed:\n" + "\n".join(report["errors"]))
    report["environment"] = build_inventory(root)

    def verify_unpacked(unpacked):
        archived = verify_frozen_startup(unpacked / "PrivacyGuard.exe", version, env, platform="offscreen")
        if archived["checks"] != smoke["checks"]:
            raise RuntimeError("Archive self-test differs from the original build")
        verified = validate_bundle(extended_directory(unpacked), version)
        if verified["errors"] or verified["binary_count"] != report["binary_count"]:
            raise RuntimeError("Extracted bundle verification failed")
        report["archive_self_test"] = "passed"
        report["archive_word_preview"] = archived.get("word_preview")

    archive_bundle(app, destination, verify_unpacked=verify_unpacked)
    report["self_test_checks"] = smoke["checks"]
    release_report = destination.with_suffix(".validation.json")
    release_report.write_text(json.dumps(dict(report, frozen_self_test="passed", onnxruntime=pinned_ort.group(1),
                                              onnx_binaries_sha256=ort_hashes), indent=2), encoding="utf-8")
    print(f"[OK] Validated Windows portable release: {destination}", flush=True)


if __name__ == "__main__":
    try:
        build()
    except Exception as exc:
        print(f"[ERROR] {type(exc).__name__}: {exc}", file=sys.stderr)
        raise SystemExit(1)
