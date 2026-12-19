"""Offline acceptance tests for the actual portable Windows ZIP (no browser cookies)."""
from __future__ import annotations
import argparse
import hashlib
import http.server
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import zipfile
from unittest import mock


def run(command, *, env=None, cwd=None, input=None, timeout=60):
    result = subprocess.run([str(i) for i in command], env=env, cwd=cwd, input=input,
                            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
    if result.returncode:
        raise AssertionError("Command failed: {}\n{}\n{}".format(command, result.stdout, result.stderr))
    return result


def check_application_audio(ffmpeg, target, environment):
    """Exercise the shipped app's conversion plan against its bundled FFmpeg."""
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
    import bilibili_ytdlp_windows as frontend

    output = target / "应用音频输出"
    cache_root = target / "应用音频缓存"
    for mode, codec, extension in (("mp3", "aac", "m4a"), ("flac", "flac", "flac")):
        cache = cache_root / mode
        cache.mkdir(parents=True)
        source = cache / ("测试音轨 [fixture].audio-source-f30280." + extension)
        signal = "sine=frequency=660:sample_rate=44100"
        precision = []
        if mode == "flac":
            # Double-precision synthesis gives meaningful low bits; a 16-bit
            # intermediate must not pass this high-resolution preservation test.
            signal = "aevalsrc=0.17*sin(2*PI*660*t)+0.000001*sin(2*PI*12345*t):s=96000"
            precision = ["-sample_fmt", "s32"]
        run([ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi", "-i",
             signal, "-t", "0.4", "-c:a", codec, *precision, source], env=environment)
        manifest = cache / "audio-sources.jsonl"
        manifest.write_text(json.dumps({"filepath": str(source), "acodec": codec,
                                      "id": "fixture", "title": "测试音轨", "playlist_index": 1},
                                     ensure_ascii=False) + "\n", encoding="utf-8")
        sources = frontend.read_audio_manifest(manifest)
        assert len(sources) == 1
        plan = frontend.build_audio_conversion(sources[0], mode, str(ffmpeg), output, cache)
        source_pcm = None
        if mode == "flac":
            source_pcm = run([ffmpeg, "-hide_banner", "-loglevel", "error", "-i", source,
                              "-map", "0:a:0", "-vn", "-sn", "-dn", "-c:a", "pcm_s32le",
                              "-f", "hash", "-hash", "sha256", "-"], env=environment).stdout
        with mock.patch.object(frontend, "OUTPUT_DIR", output):
            cancelled, failures = frontend.convert_audio_sources(mode, str(ffmpeg), cache, manifest)
        assert not cancelled and not failures, failures
        assert plan.destination.is_file() and plan.destination.stat().st_size > 100
        assert not source.exists() and not manifest.exists() and not plan.temporary.exists()
        run([ffmpeg, "-hide_banner", "-loglevel", "error", "-i", plan.destination, "-f", "null", "-"], env=environment)
        if source_pcm is not None:
            result_pcm = run([ffmpeg, "-hide_banner", "-loglevel", "error", "-i", plan.destination,
                              "-map", "0:a:0", "-vn", "-sn", "-dn", "-c:a", "pcm_s32le",
                              "-f", "hash", "-hash", "sha256", "-"], env=environment).stdout
            assert result_pcm == source_pcm, "Native FLAC conversion changed decoded PCM"

    # A lossy source must remain cached for retry instead of becoming false lossless output.
    rejected = cache_root / "reject-aac"
    rejected.mkdir(parents=True)
    source = rejected / "lossy.audio-source-f30280.m4a"
    run([ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi", "-i",
         "sine=frequency=440:sample_rate=44100", "-t", "0.2", "-c:a", "aac", source], env=environment)
    manifest = rejected / "audio-sources.jsonl"
    manifest.write_text(json.dumps({"filepath": str(source), "acodec": "aac", "title": "lossy"}) + "\n", encoding="utf-8")
    before = set(output.iterdir())
    with mock.patch.object(frontend, "OUTPUT_DIR", output):
        cancelled, failures = frontend.convert_audio_sources("flac", str(ffmpeg), rejected, manifest)
    assert not cancelled and failures == ["lossy（源音轨不是 FLAC）"]
    assert source.is_file() and manifest.is_file() and set(output.iterdir()) == before


def main():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--zip", type=Path, required=True)
    args = parser.parse_args()
    archive = args.zip.resolve()
    expected = archive.with_suffix(".zip.sha256").read_text("ascii").split()[0]
    with archive.open("rb") as f:
        assert hashlib.file_digest(f, "sha256").hexdigest() == expected, "ZIP checksum mismatch"
    checks = ["ZIP SHA-256"]
    with tempfile.TemporaryDirectory(prefix="bilibili-release-") as temp:
        target = Path(temp) / "中文路径 with spaces"
        target.mkdir()
        with zipfile.ZipFile(archive) as z:
            for item in z.infolist():
                path = (target / item.filename).resolve()
                assert path.is_relative_to(target.resolve()), "unsafe ZIP path"
            z.extractall(target)
        app = target / "b站downloader"
        exe = app / "b站downloader.exe"
        ffmpeg = app / "_internal/bin/ffmpeg.exe"
        ytdlp = app / "_internal/bin/yt-dlp.exe"
        manifest = json.loads((app / "BUILD-MANIFEST.json").read_text("utf-8"))
        for relative, sha in manifest["files"].items():
            with (app / relative).open("rb") as f:
                assert hashlib.file_digest(f, "sha256").hexdigest() == sha, relative
        checks.append("extracted package manifest hashes")
        for filename in ("README.md", "LICENSE", "THIRD-PARTY-NOTICES.md", "licenses/Python-runtime-LICENSE.txt"):
            assert (app / filename).is_file(), filename
        environment = {k: v for k, v in os.environ.items() if k.upper() in {"SYSTEMROOT", "WINDIR", "COMSPEC", "TEMP", "TMP", "SYSTEMDRIVE"}}
        environment.update(PATH=os.path.join(os.environ["SystemRoot"], "System32"), PYTHONUTF8="1",
                           BILIBILI_DOWNLOADER_OUTPUT_DIR=str(target / "测试下载"),
                           BILIBILI_DOWNLOADER_CACHE_DIR=str(target / "测试缓存"),
                           BILIBILI_DOWNLOADER_NO_OPEN="1")
        result = run([exe, "--self-test"], env=environment, cwd=target)
        self_test = json.loads(result.stdout)
        assert self_test["ok"] and self_test["frozen"]
        assert self_test["app_version"] == manifest["version"]
        assert Path(self_test["yt_dlp"]).resolve() == ytdlp.resolve()
        assert Path(self_test["ffmpeg"]).resolve() == ffmpeg.resolve()
        checks.append("frozen EXE self-test in Chinese/spaced path with minimal PATH")
        result = run([exe], env=environment, cwd=target, input="")
        assert "已退出" in result.stdout or "退出" in result.stdout, result.stdout
        checks.append("interactive frontend EOF exit without hanging")
        assert not (target / "测试下载").exists()
        assert not (target / "测试缓存").exists()
        checks.append("cancel/EOF creates no download or cache directory")
        run([ytdlp, "--ignore-config", "--version"], env=environment, cwd=target)
        media = target / "media"
        media.mkdir()
        video = media / "sample.mp4"
        run([ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "testsrc=size=160x90:rate=10",
             "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=44100", "-t", "1", "-c:v", "libx264",
             "-pix_fmt", "yuv420p", "-c:a", "aac", video], env=environment)
        checks.append("bundled FFmpeg creates decodable MP4 with audio")
        for suffix, options in (("mp3", ["-c:a", "libmp3lame", "-q:a", "0"]), ("flac", ["-c:a", "flac"])):
            output = media / ("test." + suffix)
            run([ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-i", video, "-vn", *options, output], env=environment)
            run([ffmpeg, "-hide_banner", "-loglevel", "error", "-i", output, "-f", "null", "-"], env=environment)
            assert output.stat().st_size > 100
            checks.append("synthetic {} encode/decode".format(suffix.upper()))
        silent = media / "silent.mp4"
        audio = media / "audio.m4a"
        combined = media / "merged.mp4"
        run([ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-i", video, "-an", "-c:v", "copy", silent], env=environment)
        run([ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-i", video, "-vn", "-c:a", "copy", audio], env=environment)
        run([ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-i", silent, "-i", audio, "-c", "copy", combined], env=environment)
        run([ffmpeg, "-hide_banner", "-loglevel", "error", "-i", combined, "-f", "null", "-"], env=environment)
        checks.append("video-only extraction and independent streams MP4 merge/decode")
        check_application_audio(ffmpeg, target, environment)
        checks.extend(["application MP3 V0 command and audio-manifest/cache cleanup",
                       "application native 24-bit/96-kHz FLAC conversion preserves signed-32-bit decoded PCM",
                       "application strict FLAC rejects AAC and retains retry cache"])
        class Handler(http.server.SimpleHTTPRequestHandler):
            def __init__(self, *a, **kw):
                super().__init__(*a, directory=str(media), **kw)
            def log_message(self, *args):
                pass
        with http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
            threading.Thread(target=server.serve_forever, daemon=True).start()
            try:
                downloaded = target / "downloaded.mp4"
                run([ytdlp, "--ignore-config", "--no-plugin-dirs", "--no-remote-components", "--no-cache-dir",
                     "--no-progress", "--windows-filenames", "--ffmpeg-location", ffmpeg,
                     "--output", downloaded, "--", "http://127.0.0.1:{}/sample.mp4".format(server.server_port)], env=environment, cwd=target)
                assert downloaded.read_bytes() == video.read_bytes()
                checks.append("bundled yt-dlp downloads synthetic media over local HTTP")
            finally:
                server.shutdown()
    report = {"result": "PASS", "version": manifest["version"], "date": manifest["date"],
              "platform": "windows-x64", "checks": checks,
              "network": "loopback only; no real browser cookies or Bilibili media"}
    output = archive.parent / "release-test-report.json"
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", "utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
