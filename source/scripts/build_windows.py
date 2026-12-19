"""Build the portable Windows x64 release; generated files stay in this checkout."""
from __future__ import annotations

import argparse
import datetime
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import platform
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parents[1]
APP = "b站downloader"


def digest(path):
    with Path(path).open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def run(command, **kwargs):
    print("Running:", subprocess.list2cmdline([str(s) for s in command]), flush=True)
    return subprocess.run([str(s) for s in command], check=True, **kwargs)


def pe_arch(path):
    with Path(path).open("rb") as f:
        if f.read(2) != b"MZ":
            raise RuntimeError("Expected a Windows PE executable: " + str(path))
        f.seek(0x3C)
        offset = struct.unpack("<I", f.read(4))[0]
        f.seek(offset)
        if f.read(4) != b"PE\0\0":
            raise RuntimeError("Invalid PE signature")
        return struct.unpack("<H", f.read(2))[0]


def fetch_tools():
    spec = json.loads((ROOT / "vendor/tools.json").read_text("utf-8"))["yt-dlp"]
    target = ROOT / "vendor" / spec["filename"]
    if not target.exists() or digest(target) != spec["sha256"]:
        for attempt in range(3):
            temporary = target.with_suffix(".download")
            try:
                print("Downloading locked official yt-dlp:", spec["url"], flush=True)
                with urllib.request.urlopen(spec["url"], timeout=60) as source, temporary.open("wb") as out:
                    shutil.copyfileobj(source, out)
                if digest(temporary) != spec["sha256"]:
                    raise RuntimeError("yt-dlp SHA-256 mismatch; refusing to execute it")
                os.replace(temporary, target)
                break
            except Exception:
                temporary.unlink(missing_ok=True)
                if attempt == 2:
                    raise
                time.sleep(1 + attempt)
    if pe_arch(target) != 0x8664:
        raise RuntimeError("yt-dlp must be Windows x64")
    print("yt-dlp SHA-256 verified:", spec["sha256"], flush=True)
    return target, spec


def write_licenses(destination):
    shutil.copytree(ROOT / "licenses", destination, dirs_exist_ok=True)
    # Include the exact license texts shipped by installed distributions,
    # including build/bootloader dependencies. This does not import their code.
    for distribution in importlib.metadata.distributions():
        name = distribution.metadata.get("Name", "package")
        folder = destination / "packages" / name
        for item in distribution.files or []:
            if any(marker in str(item).lower() for marker in ("license", "copying", "notice")):
                source = Path(distribution.locate_file(item))
                if source.is_file():
                    folder.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(source, folder / source.name)
    for name in ("LICENSE.txt", "LICENSE"):
        source = Path(sys.base_prefix) / name
        if source.exists():
            shutil.copy2(source, destination / "Python-runtime-LICENSE.txt")
            break


def write_version_resource(build, version):
    """Use the same numeric version in the PE resource and the release manifest."""
    parts = tuple(map(int, version.split("."))) + (0,)
    if any(n > 65535 for n in parts):
        raise ValueError("Windows version components must fit into 16 bits")
    path = build / "version-info.txt"
    path.write_text(f"""VSVersionInfo(
    ffi=FixedFileInfo(filevers={parts}, prodvers={parts}, mask=0x3f,
                      flags=0, OS=0x40004, fileType=1, subtype=0, date=(0, 0)),
    kids=[
        StringFileInfo([StringTable('080404B0', [
            StringStruct('FileDescription', '{APP} v{version}'),
            StringStruct('FileVersion', '{version}.0'),
            StringStruct('OriginalFilename', '{APP}.exe'),
            StringStruct('ProductName', '{APP}'),
            StringStruct('ProductVersion', 'v{version}')
        ])]),
        VarFileInfo([VarStruct('Translation', [2052, 1200])])
    ])
""", encoding="utf-8")
    return path


def package(version, build_date):
    app_dir = ROOT / "dist" / APP
    for name in ("README.md", "LICENSE", "THIRD-PARTY-NOTICES.md"):
        shutil.copy2(ROOT / name, app_dir / name)
    shutil.copytree(ROOT / "docs", app_dir / "docs", dirs_exist_ok=True)
    (app_dir / "assets").mkdir(exist_ok=True)
    for asset in (ROOT / "assets").glob("*.svg"):
        shutil.copy2(asset, app_dir / "assets" / asset.name)
    write_licenses(app_dir / "licenses")
    manifest_path = app_dir / "BUILD-MANIFEST.json"
    manifest = json.loads(manifest_path.read_text("utf-8"))
    if manifest["version"] != version:
        raise RuntimeError("Rebuild the EXE before packaging a different version")
    manifest["date"] = build_date
    manifest["files"] = {p.relative_to(app_dir).as_posix(): digest(p)
                         for p in sorted(app_dir.rglob("*"))
                         if p.is_file() and p != manifest_path}
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    archive = ROOT / "dist" / ("bilibili-downloader-{}-windows-x64-{}.zip".format(version, build_date))
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for path in sorted(app_dir.rglob("*")):
            if path.is_file():
                z.write(path, path.relative_to(app_dir.parent))
    checksum = digest(archive)
    archive.with_suffix(".zip.sha256").write_text(checksum + "  " + archive.name + "\n", encoding="ascii")
    print("Release:", archive, "\nSHA-256:", checksum, flush=True)
    return archive


def main():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__)
    release_metadata = json.loads((ROOT / "release.json").read_text("utf-8"))
    parser.add_argument("--version", default=release_metadata["version"])
    parser.add_argument("--build-date", default=release_metadata["date"])
    parser.add_argument("--fetch-only", action="store_true")
    parser.add_argument("--package-only", action="store_true")
    args = parser.parse_args()
    datetime.date.fromisoformat(args.build_date)
    if not re.fullmatch(r"\d+\.\d+\.\d+", args.version):
        parser.error("version must use MAJOR.MINOR.PATCH")
    source_version = re.search(r'^APP_VERSION = "([^"]+)"',
                               (ROOT / "src/bilibili_ytdlp_windows.py").read_text("utf-8"), re.MULTILINE)
    if source_version is None or source_version.group(1) != args.version:
        parser.error("release version must match APP_VERSION in the frontend")
    if sys.platform != "win32" or struct.calcsize("P") != 8 or platform.machine().upper() not in {"AMD64", "X86_64"}:
        raise RuntimeError("Build on Windows x64 with 64-bit Python")
    if args.package_only:
        package(args.version, args.build_date)
        return
    ytdlp, spec = fetch_tools()
    if args.fetch_only:
        return

    environment = dict(os.environ, PYTHONPATH=str(ROOT / "src"), PYTHONUTF8="1")
    run([sys.executable, "-m", "unittest", "discover", "-s", ROOT / "tests", "-v"], cwd=ROOT, env=environment)
    import imageio_ffmpeg
    from PIL import Image
    # Resolve the wheel's binary directly, ignoring IMAGEIO_FFMPEG_EXE overrides.
    wheel_binaries = Path(imageio_ffmpeg.__file__).parent / "binaries"
    ffmpeg = next(wheel_binaries.glob("ffmpeg-win*-x86_64-*.exe"), None)
    if ffmpeg is None or pe_arch(ffmpeg) != 0x8664:
        raise RuntimeError("imageio-ffmpeg wheel did not supply Windows x64 FFmpeg")
    encoders = run([ffmpeg, "-hide_banner", "-encoders"], capture_output=True, text=True).stdout
    for name in ("libmp3lame", "flac", "libx264", "aac"):
        if not re.search(r"\b" + name + r"\b", encoders):
            raise RuntimeError("FFmpeg encoder missing: " + name)
    build = ROOT / "build"
    build.mkdir(exist_ok=True)
    bundled_ffmpeg = build / "ffmpeg.exe"
    shutil.copy2(ffmpeg, bundled_ffmpeg)
    icon = build / "bilibili-downloader.ico"
    Image.open(ROOT / "assets/icon-1024-clean.png").convert("RGBA").save(
        icon, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    command = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--onedir", "--console",
               "--version-file", write_version_resource(build, args.version),
               "--exclude-module", "imageio_ffmpeg", "--exclude-module", "PIL",
               "--name", APP, "--icon", icon, "--distpath", ROOT / "dist", "--workpath", build / "pyinstaller",
               "--specpath", build, "--paths", ROOT / "src", "--add-binary", str(ytdlp) + ";bin",
               "--add-binary", str(bundled_ffmpeg) + ";bin", ROOT / "src/bilibili_ytdlp_windows.py"]
    run(command, cwd=ROOT, env=environment)
    app_dir = ROOT / "dist" / APP
    manifest = {
        "application": APP, "version": args.version, "date": args.build_date, "platform": "windows-x64",
        "python": platform.python_version(), "upstream_commit": "a964077c51e4f5f089b1e24942636861fee44876",
        "packages": {d.metadata["Name"]: d.version for d in importlib.metadata.distributions()},
        "tools": {
            "yt-dlp": dict(spec, sha256=digest(ytdlp)),
            "ffmpeg": {"provider": "imageio-ffmpeg==0.6.0 Windows x64 wheel", "sha256": digest(ffmpeg),
                       "version": run([ffmpeg, "-version"], capture_output=True, text=True).stdout,
                       "license": run([ffmpeg, "-L"], capture_output=True, text=True).stdout,
                       "source": "https://github.com/FFmpeg/FFmpeg/tree/n7.1",
                       "provider_source": "https://github.com/imageio/imageio-ffmpeg/tree/v0.6.0"}},
        "files": {}
    }
    write_licenses(app_dir / "licenses")
    for file in sorted(app_dir.rglob("*")):
        if file.is_file():
            manifest["files"][file.relative_to(app_dir).as_posix()] = digest(file)
    (app_dir / "BUILD-MANIFEST.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    archive = package(args.version, args.build_date)
    run([sys.executable, ROOT / "scripts/test_release.py", "--zip", archive], cwd=ROOT, env=environment)


if __name__ == "__main__":
    main()
