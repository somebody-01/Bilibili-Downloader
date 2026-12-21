"""Exercise Windows updates without a network, real prompts or a browser."""

from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import unittest
from unittest import mock

import bilibili_ytdlp_windows as app
import release_check as updates


RELEASES = "https://github.com/somebody-01/Bilibili-Downloader/releases"


def release(tag="v1.0.3"):
    filename = f"Bilibili-Downloader-{tag}-Setup-x64.exe"
    return {
        "draft": False, "prerelease": False, "tag_name": tag,
        "assets": [{
            "name": filename, "state": "uploaded",
            "browser_download_url": f"{RELEASES}/download/{tag}/{filename}",
        }],
    }


class ReleaseSelectionTests(unittest.TestCase):
    def test_previous_version_recognizes_the_published_installer(self):
        self.assertEqual(updates._select(release(), "1.0.2"), (
            "v1.0.3", RELEASES + "/download/v1.0.3/Bilibili-Downloader-v1.0.3-Setup-x64.exe",
        ))
        metadata = Path(__file__).resolve().parents[1] / "release.json"
        self.assertEqual(json.loads(metadata.read_bytes())["version"], app.APP_VERSION)

    def test_selects_only_newer_canonical_versions(self):
        self.assertEqual(updates._select(release("v1.0.10"), "1.0.9")[0], "v1.0.10")
        for tag in ("v1.0.3", "v1.0.2", "v1.0.04", "v1.0.4-rc", "1.0.4", "v1.0.4.1", "v1.0.4/extra"):
            with self.subTest(tag=tag):
                self.assertIsNone(updates._select(release(tag), "1.0.3"))
        for malformed in (None, "", "v1.0.2", "1.0", "1.0.2\n"):
            self.assertIsNone(updates._select(release(), malformed))

    def test_rejects_nonfinal_and_unexpected_assets(self):
        for override in ({"draft": True}, {"prerelease": True}, {"draft": None},
                         {"assets": None}, {"assets": []}, {"assets": [None]}):
            self.assertIsNone(updates._select(dict(release(), **override), "1.0.2"))
        url = release()["assets"][0]["browser_download_url"]
        for override in (
            {"name": "Bilibili-Downloader-v1.0.3-Setup-arm64.exe"},
            {"name": "Bilibili-Downloader-v1.0.3.zip"},
            {"state": "new"},
            {"browser_download_url": url.replace("somebody-01", "another-owner")},
            {"browser_download_url": url.replace("https://", "http://")},
            {"browser_download_url": url.replace("github.com/", "github.com.example/")},
            {"browser_download_url": url + "?redirect=elsewhere"},
        ):
            with self.subTest(asset=override):
                source = release()
                source["assets"][0].update(override)
                self.assertIsNone(updates._select(source, "1.0.2"))


class UpdateRequestTests(unittest.TestCase):
    def test_single_public_request_has_no_session_information(self):
        with mock.patch("http.client.HTTPSConnection") as connect:
            conn = connect.return_value
            response = conn.getresponse.return_value.__enter__.return_value
            response.status = 200
            response.read.return_value = json.dumps(release()).encode()
            self.assertEqual(updates._latest(), release())
            connect.assert_called_once_with("api.github.com", timeout=6, context=mock.ANY)
            conn.request.assert_called_once_with(
                "GET", "/repos/somebody-01/Bilibili-Downloader/releases/latest",
                headers={"Accept": "application/vnd.github+json",
                         "User-Agent": "Bilibili-Downloader-UpdateCheck", "Cache-Control": "no-cache"},
            )
            response.read.assert_called_once_with(updates.LIMIT + 1)
            conn.close.assert_called_once_with()

    def test_redirect_oversized_invalid_and_unavailable_responses_are_silent(self):
        with mock.patch.object(updates, "_prompt") as prompt:
            for status, data in ((302, b""), (200, b"x" * (updates.LIMIT + 1)), (200, b"{")):
                with mock.patch("http.client.HTTPSConnection") as connect:
                    conn = connect.return_value
                    response = conn.getresponse.return_value.__enter__.return_value
                    response.status = status
                    response.read.return_value = data
                    updates._worker("1.0.2")
                    conn.close.assert_called_once_with()
                    self.assertEqual(conn.request.call_count, 1)
            with mock.patch.object(updates, "_latest", side_effect=OSError("offline")):
                updates._worker("1.0.2")
            prompt.assert_not_called()


class UpdateInteractionTests(unittest.TestCase):
    def test_interactive_launch_schedules_one_background_worker(self):
        with mock.patch.object(updates, "_started", False), \
                mock.patch.dict(updates.os.environ, {"BILIBILI_DOWNLOADER_NO_OPEN": "0"}), \
                mock.patch.object(updates.sys, "stdin") as stdin, \
                mock.patch.object(updates.threading, "Thread") as thread:
            stdin.isatty.return_value = True
            updates.start_update_check(app.APP_VERSION)
            updates.start_update_check(app.APP_VERSION)
            thread.assert_called_once_with(target=updates._worker, args=(app.APP_VERSION,),
                                           name="release-check", daemon=True)
            thread.return_value.start.assert_called_once_with()

    def test_noninteractive_launch_and_no_open_never_schedule_checks(self):
        with mock.patch.object(updates, "_started", False), \
                mock.patch.object(updates.sys, "stdin") as stdin, \
                mock.patch.object(updates.threading, "Thread") as thread:
            for interactive, disabled in ((False, "0"), (True, "1")):
                stdin.isatty.return_value = interactive
                with mock.patch.dict(updates.os.environ, {"BILIBILI_DOWNLOADER_NO_OPEN": disabled}):
                    updates.start_update_check(app.APP_VERSION)
            thread.assert_not_called()

    def test_dialog_defaults_to_no_and_only_yes_opens_the_validated_url(self):
        with mock.patch("ctypes.windll.user32.MessageBoxW", side_effect=[7, 6]) as box, \
                mock.patch.object(updates.os, "startfile") as launch, \
                mock.patch.object(updates, "_latest", return_value=release()):
            updates._worker("1.0.2")
            launch.assert_not_called()
            message = box.call_args.args[1]
            for text in ("v1.0.2", "v1.0.3", "下载完成", "退出下载器", "打开下载的安装程序",
                         "确认原地升级", "已下载的文件会保留"):
                self.assertIn(text, message)
            self.assertEqual(box.call_args.args[-1] & 0xF00, 0x100)
            updates._worker("1.0.2")
            launch.assert_called_once_with(release()["assets"][0]["browser_download_url"])

    def test_manual_menu_opens_release_list_and_returns_to_login(self):
        with mock.patch.object(app, "available_browsers", return_value=[]), \
                mock.patch.dict(app.os.environ, {"BILIBILI_DOWNLOADER_NO_OPEN": "0"}), \
                mock.patch.object(app.os, "startfile") as launch, \
                mock.patch("builtins.input", side_effect=["u", "1"]), \
                redirect_stdout(io.StringIO()) as output:
            self.assertIsNone(app.choose_login_source())
            launch.assert_called_once_with(RELEASES)
            self.assertIn(updates.UPGRADE_STEPS, output.getvalue())


if __name__ == "__main__":
    unittest.main()
