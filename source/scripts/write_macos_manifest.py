"""Collect exact macOS component versions, licenses and signed binary hashes."""
import hashlib
import importlib.metadata
import json
import platform
from pathlib import Path
import shutil
import subprocess
import sys


def digest(path):
    hasher = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            hasher.update(block)
    return hasher.hexdigest()


def main():
    app, version, date = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
    resources = app / "Contents/Resources"
    binary_root = resources / "runtime/_internal/bin"
    license_root = resources / "licenses"
    for distribution in importlib.metadata.distributions():
        folder = license_root / "packages" / distribution.metadata.get("Name", "package")
        for item in distribution.files or []:
            if any(marker in str(item).lower() for marker in ("license", "copying", "notice")):
                source = Path(distribution.locate_file(item))
                if source.is_file():
                    folder.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(source, folder / source.name)
    for name in ("LICENSE.txt", "LICENSE"):
        candidate = Path(sys.base_prefix) / name
        if candidate.is_file():
            shutil.copy2(candidate, license_root / "Python-runtime-LICENSE.txt")
            break
    tools = {}
    for tool in ("yt-dlp", "ffmpeg"):
        path = binary_root / tool
        flags = ["--version"] if tool == "yt-dlp" else ["-version"]
        tools[tool] = {
            "sha256": digest(path),
            "version": subprocess.check_output([str(path), *flags], text=True),
        }
        if tool == "ffmpeg":
            tools[tool]["license"] = subprocess.check_output([str(path), "-L"], text=True, stderr=subprocess.DEVNULL)
    report = {
        "application": "b站downloader", "version": version, "date": date,
        "platform": "macos-arm64", "python": platform.python_version(),
        "packages": {d.metadata["Name"]: d.version for d in importlib.metadata.distributions()},
        "tools": tools,
    }
    (resources / "BUILD-MANIFEST.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", "utf-8")


if __name__ == "__main__":
    main()
