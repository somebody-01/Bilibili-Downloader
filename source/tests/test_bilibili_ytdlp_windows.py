#!/usr/bin/env python3

import json
import io
import os
import runpy
import tempfile
import unittest
from contextlib import ExitStack, redirect_stdout
from pathlib import Path
from unittest import mock

import bilibili_ytdlp_windows as app
from download_controls import ProcessResult
from download_options import Part, PartCatalog, PartSelection


class NormalizeUrlTests(unittest.TestCase):
    def test_normalizes_numeric_aid(self):
        self.assertEqual(
            app.normalize_bilibili_url("49842011"),
            "https://www.bilibili.com/video/av49842011",
        )

    def test_normalizes_av_id(self):
        self.assertEqual(
            app.normalize_bilibili_url("av49842011"),
            "https://www.bilibili.com/video/av49842011",
        )

    def test_normalizes_bv_id(self):
        self.assertEqual(
            app.normalize_bilibili_url("BV1cb411V7Lm"),
            "https://www.bilibili.com/video/BV1cb411V7Lm",
        )

    def test_allows_official_video_and_short_links(self):
        urls = (
            "https://www.bilibili.com/video/BV1cb411V7Lm?p=2",
            "https://www.bilibili.com/bangumi/play/ep123",
            "https://b23.tv/abcdef",
        )
        for url in urls:
            self.assertEqual(app.normalize_bilibili_url(url), url)

    def test_extracts_link_from_bilibili_copied_title_text(self):
        copied_text = (
            "【在百万豪装录音棚大声听 蔡琴《渡口》【Hi-res】】 "
            "https://www.bilibili.com/video/BV1Sc411U7m6/"
            "?share_source=copy_web&vd_source=1a6ff0940c53b98710070c34bbcb8e72"
        )
        self.assertEqual(
            app.normalize_bilibili_url(copied_text),
            "https://www.bilibili.com/video/BV1Sc411U7m6/"
            "?share_source=copy_web&vd_source=1a6ff0940c53b98710070c34bbcb8e72",
        )
        self.assertEqual(
            app.normalize_bilibili_url(
                "视频标题\nhttps://b23.tv/abcdef。"
            ),
            "https://b23.tv/abcdef",
        )
        bangumi_text = (
            "【青春猪头少年不会梦到兔女郎学姐：第1话 学姐是兔女郎】 "
            "https://www.bilibili.com/bangumi/play/ep251076/"
            "?share_source=copy_web"
        )
        self.assertEqual(
            app.normalize_bilibili_url(bangumi_text),
            "https://www.bilibili.com/bangumi/play/ep251076/"
            "?share_source=copy_web",
        )

    def test_rejects_non_bilibili_and_credentials(self):
        invalid = (
            "https://example.com/video/BV1cb411V7Lm",
            "https://user:password@www.bilibili.com/video/BV1cb411V7Lm",
            "--help",
        )
        for value in invalid:
            with self.assertRaises(app.UserInputError):
                app.normalize_bilibili_url(value)


class CommandTests(unittest.TestCase):
    def test_all_ytdlp_commands_request_windows_safe_filenames_and_utf8(self):
        commands = [
            app.build_download_command("BV1cb411V7Lm", None, "1", "1", [], "ffmpeg.exe"),
            app.build_video_only_track_command("BV1cb411V7Lm", None, "1", [], "ffmpeg.exe"),
            app.build_list_formats_command("BV1cb411V7Lm", None, "ffmpeg.exe"),
            app.build_part_probe_command("BV1cb411V7Lm", None, "ffmpeg.exe", as_playlist=True),
            app.build_audio_source_command(
                app.build_common_command(None, "ffmpeg.exe"), "BV1cb411V7Lm",
                "mp3", [], Path("cache"), Path("cache/audio.jsonl"),
            ),
        ]
        for command in commands:
            with self.subTest(command=command):
                self.assertIn("--windows-filenames", command)
                self.assertEqual(command[command.index("--encoding") + 1], "utf-8")

    def test_chrome_command_reads_browser_without_cookie_file(self):
        command = app.build_download_command(
            "https://www.bilibili.com/video/BV1cb411V7Lm",
            "chrome",
            "3",
            "1",
            ["--no-playlist"],
            "ffmpeg.exe",
        )
        self.assertIn("--cookies-from-browser", command)
        self.assertNotIn("--cookies", command)
        self.assertNotIn("SESSDATA", " ".join(command))
        self.assertEqual(command[-2], "--")
        self.assertIn("height<=1080", " ".join(command))
        self.assertIn("--continue", command)
        self.assertIn("--part", command)
        self.assertIn(
            ".video-f%(format_id)s.",
            command[command.index("--output") + 1],
        )

    def test_anonymous_command_does_not_read_browser(self):
        command = app.build_download_command(
            "https://www.bilibili.com/video/BV1cb411V7Lm",
            None,
            "1",
            "2",
            ["--yes-playlist", "--playlist-items", "1,3-4"],
            "ffmpeg.exe",
        )
        self.assertIn("--no-cookies-from-browser", command)
        self.assertNotIn("--cookies-from-browser", command)
        self.assertIn("--yes-playlist", command)
        self.assertEqual(
            command[command.index("--playlist-items") + 1],
            "1,3-4",
        )

    def test_auto_audio_uses_best_track_and_legacy_single_file_fallback(self):
        self.assertEqual(
            app.build_combined_format_selector("3", "1"),
            "bv[height<=1080]+ba/b[height<=1080]",
        )

    def test_aac_audio_tiers_fall_back_only_to_documented_lower_tiers(self):
        expected = {
            "2": (
                "bv[height<=1080]+30280/"
                "bv[height<=1080]+30232/"
                "bv[height<=1080]+30216"
            ),
            "3": "bv[height<=1080]+30232/bv[height<=1080]+30216",
            "4": "bv[height<=1080]+30216",
        }
        for audio_quality_key, selector in expected.items():
            with self.subTest(audio_quality_key=audio_quality_key):
                self.assertEqual(
                    app.build_combined_format_selector(
                        "3",
                        audio_quality_key,
                    ),
                    selector,
                )

    def test_special_audio_tiers_are_strict_without_silent_aac_fallback(self):
        self.assertEqual(
            app.build_combined_format_selector("1", "5"),
            "bv+30250",
        )
        self.assertEqual(
            app.build_combined_format_selector("1", "6"),
            "bv+30251",
        )

    def test_combined_selector_rejects_unknown_video_or_audio_choice(self):
        for quality_key, audio_quality_key in (("9", "1"), ("1", "9")):
            with self.subTest(
                quality_key=quality_key,
                audio_quality_key=audio_quality_key,
            ):
                with self.assertRaises(ValueError):
                    app.build_combined_format_selector(
                        quality_key,
                        audio_quality_key,
                    )

    def test_video_only_sidecar_matches_selected_quality(self):
        command = app.build_video_only_track_command(
            "https://www.bilibili.com/video/BV1cb411V7Lm",
            None,
            "4",
            ["--yes-playlist", "--playlist-items", "2-3"],
            "ffmpeg.exe",
        )
        self.assertEqual(
            command[command.index("--format") + 1],
            "bv[height<=720]",
        )
        self.assertIn(".video-only-", command[command.index("--output") + 1])
        self.assertIn("--yes-playlist", command)
        self.assertEqual(
            command[command.index("--playlist-items") + 1],
            "2-3",
        )

    def test_part_probe_can_flatten_a_playlist_or_keep_current_part(self):
        flattened = app.build_part_probe_command(
            "https://www.bilibili.com/video/BV1cb411V7Lm?p=2",
            "chrome",
            "ffmpeg.exe",
            as_playlist=True,
        )
        current = app.build_part_probe_command(
            "https://www.bilibili.com/video/BV1cb411V7Lm?p=2",
            None,
            "ffmpeg.exe",
            as_playlist=False,
        )
        self.assertIn("--flat-playlist", flattened)
        self.assertIn("--yes-playlist", flattened)
        self.assertNotIn("--flat-playlist", current)
        self.assertIn("--no-playlist", current)


class BangumiCatalogFetchTests(unittest.TestCase):
    def setUp(self):
        self.season_info = {
            "season_id": 25733,
            "title": "青春猪头少年不会梦到兔女郎学姐",
            "episodes": [
                {
                    "id": 251076,
                    "title": "1",
                    "long_title": "学姐是兔女郎",
                },
                {
                    "id": 251077,
                    "title": "2",
                    "long_title": "初次约会难免风波",
                },
            ],
        }

    def test_episode_url_uses_season_catalog_without_flat_probe(self):
        url = (
            "https://www.bilibili.com/bangumi/play/ep251076/"
            "?share_source=copy_web"
        )
        with mock.patch.object(
            app,
            "get_bangumi_info",
            return_value=(self.season_info, 251076),
        ) as get_bangumi, mock.patch.object(
            app,
            "get_video_info",
        ) as get_video, mock.patch.object(
            app,
            "_run_json_probe",
        ) as run_probe:
            catalog = app.fetch_part_catalog(url, None, "ffmpeg.exe")

        self.assertEqual(len(catalog.parts), 2)
        self.assertEqual(catalog.kind_label, "分集")
        self.assertEqual(catalog.current_index, 1)
        self.assertTrue(catalog.base_url.endswith("/ss25733"))
        get_bangumi.assert_called_once_with(url)
        get_video.assert_not_called()
        run_probe.assert_not_called()

    def test_bangumi_selection_summary_uses_episode_wording(self):
        catalog = app.catalog_from_bangumi_info(
            self.season_info,
            251077,
        )
        current = PartSelection(catalog, (2,), "current")
        custom = PartSelection(catalog, (1, 2), "custom")

        self.assertEqual(
            app.selection_summary(current),
            "当前第2集：初次约会难免风波",
        )
        self.assertEqual(
            app.selection_summary(custom),
            "第1-2集（共 2 集）",
        )

    def test_short_link_can_use_canonical_episode_url(self):
        short_url = "https://b23.tv/example"
        canonical_url = (
            "https://www.bilibili.com/bangumi/play/ep251077"
        )
        with mock.patch.object(
            app,
            "get_video_info",
            side_effect=app.BilibiliAPIError("不是普通 BV/AV 链接"),
        ), mock.patch.object(
            app,
            "_run_json_probe",
            return_value=({"webpage_url": canonical_url}, ""),
        ) as run_probe, mock.patch.object(
            app,
            "get_bangumi_info",
            return_value=(self.season_info, 251077),
        ) as get_bangumi:
            catalog = app.fetch_part_catalog(
                short_url,
                None,
                "ffmpeg.exe",
            )

        self.assertEqual(catalog.current_index, 2)
        get_bangumi.assert_called_once_with(canonical_url)
        run_probe.assert_called_once()


class PlanConfirmationTests(unittest.TestCase):
    def setUp(self):
        catalog = PartCatalog(
            "多P测试视频",
            tuple(Part(index, "第{}段".format(index)) for index in range(1, 6)),
            "https://www.bilibili.com/video/BV1cb411V7Lm",
            "https://www.bilibili.com/video/BV1cb411V7Lm?p=2",
            2,
        )
        self.selection = PartSelection(catalog, (1, 3, 4), "custom")

    def test_audio_mode_supports_none_mp3_and_strict_flac_choices(self):
        for answer, expected in (("", "none"), ("1", "mp3"), ("2", "flac")):
            with self.subTest(answer=answer):
                self.assertEqual(
                    app.choose_audio_mode(
                        prompt=lambda _: answer,
                        write=lambda _: None,
                    ),
                    expected,
                )

    def test_combined_audio_quality_defaults_and_accepts_every_tier(self):
        for answer, expected in (
            ("", "1"),
            ("1", "1"),
            ("2", "2"),
            ("3", "3"),
            ("4", "4"),
            ("5", "5"),
            ("6", "6"),
            ("7", "7"),
        ):
            with self.subTest(answer=answer):
                self.assertEqual(
                    app.choose_combined_audio_quality(
                        prompt=lambda _: answer,
                        write=lambda _: None,
                    ),
                    expected,
                )

    def test_combined_audio_quality_reprompts_after_invalid_input(self):
        answers = iter(("wrong", "3"))
        messages = []
        self.assertEqual(
            app.choose_combined_audio_quality(
                prompt=lambda _: next(answers),
                write=messages.append,
            ),
            "3",
        )
        self.assertTrue(any("1 至 7" in message for message in messages))

    def test_output_plan_defaults_to_combined_video(self):
        answers = iter(("", "", ""))
        outputs = app.choose_output_plan(
            prompt=lambda _: next(answers),
            write=lambda _: None,
        )
        self.assertEqual(
            outputs,
            app.DownloadOutputs(True, "none", False),
        )

    def test_output_plan_rejects_all_off_then_accepts_audio_only(self):
        answers = iter(("n", "0", "n", "n", "1", "n"))
        messages = []
        outputs = app.choose_output_plan(
            prompt=lambda _: next(answers),
            write=messages.append,
        )
        self.assertEqual(
            outputs,
            app.DownloadOutputs(False, "mp3", False),
        )
        self.assertEqual(
            sum("[选择无效]" in message for message in messages),
            1,
        )

    def test_selection_summary_compresses_custom_part_ranges(self):
        self.assertEqual(
            app.selection_summary(self.selection),
            "P1,3-4（共 3 个）",
        )

    def test_confirmation_returns_start_redo_or_quit_and_renders_plan(self):
        for answer, expected in (("", "start"), ("R", "redo"), ("Q", "quit")):
            messages = []
            with self.subTest(answer=answer):
                action = app.confirm_download_plan(
                    self.selection,
                    "Google Chrome",
                    "3",
                    "5",
                    app.DownloadOutputs(True, "flac", True),
                    prompt=lambda _: answer,
                    write=messages.append,
                )
                self.assertEqual(action, expected)
                rendered = "\n".join(messages)
                self.assertIn("多P测试视频", rendered)
                self.assertIn("P1,3-4", rendered)
                self.assertIn("1080P", rendered)
                self.assertIn("完整视频音质：杜比音频", rendered)
                self.assertIn("FLAC", rendered)
                self.assertIn("完整视频：下载", rendered)
                self.assertIn("无声音视频：下载", rendered)

    def test_audio_only_confirmation_skips_video_quality(self):
        messages = []
        action = app.confirm_download_plan(
            self.selection,
            "匿名",
            None,
            None,
            app.DownloadOutputs(False, "mp3", False),
            prompt=lambda _: "Q",
            write=messages.append,
        )
        rendered = "\n".join(messages)
        self.assertEqual(action, "quit")
        self.assertIn("画质：不适用（仅下载音频）", rendered)
        self.assertIn("完整视频音质：不适用（未选择完整视频）", rendered)
        self.assertIn("完整视频：不下载", rendered)
        self.assertIn("无画面音频：MP3", rendered)
        self.assertIn("无声音视频：不下载", rendered)

    def test_confirmation_rejects_empty_or_unqualified_video_plan(self):
        invalid = (
            (None, None, app.DownloadOutputs(False, "none", False)),
            (None, None, app.DownloadOutputs(False, "none", True)),
            (None, None, app.DownloadOutputs(False, "wav", False)),
            ("3", None, app.DownloadOutputs(True, "none", False)),
            ("3", "9", app.DownloadOutputs(True, "none", False)),
            ("3", "1", app.DownloadOutputs(False, "none", True)),
        )
        for quality_key, combined_audio_quality_key, outputs in invalid:
            with self.subTest(outputs=outputs):
                with self.assertRaises(ValueError):
                    app.confirm_download_plan(
                        self.selection,
                        "匿名",
                        quality_key,
                        combined_audio_quality_key,
                        outputs,
                        prompt=lambda _: "Q",
                        write=lambda _: None,
                    )


class MainFlowTests(unittest.TestCase):
    def setUp(self):
        self.catalog = PartCatalog(
            "多P测试视频",
            tuple(Part(index, "P{}".format(index)) for index in range(1, 6)),
            "https://www.bilibili.com/video/BV1cb411V7Lm",
            "https://www.bilibili.com/video/BV1cb411V7Lm?p=2",
            2,
        )
        self.selection = PartSelection(
            self.catalog,
            (1, 3, 4),
            "custom",
        )

    def _patch_plan_inputs(
        self,
        stack,
        *,
        outputs,
        decision,
        quality_key="3",
        combined_audio_quality_key="2",
    ):
        stack.enter_context(
            mock.patch.object(
                app,
                "ensure_runtime",
                return_value="ffmpeg.exe",
            )
        )
        stack.enter_context(
            mock.patch.object(app, "choose_login_source", return_value=None)
        )
        stack.enter_context(
            mock.patch.object(
                app,
                "prompt_video_url",
                return_value=self.catalog.current_url,
            )
        )
        stack.enter_context(
            mock.patch.object(
                app,
                "fetch_part_catalog",
                return_value=self.catalog,
            )
        )
        stack.enter_context(
            mock.patch.object(
                app,
                "choose_part_selection",
                return_value=self.selection,
            )
        )
        choose_quality = stack.enter_context(
            mock.patch.object(
                app,
                "choose_quality",
                return_value=quality_key,
            )
        )
        choose_combined_audio_quality = stack.enter_context(
            mock.patch.object(
                app,
                "choose_combined_audio_quality",
                return_value=combined_audio_quality_key,
            )
        )
        stack.enter_context(
            mock.patch.object(
                app,
                "choose_output_plan",
                return_value=outputs,
            )
        )
        stack.enter_context(
            mock.patch.object(
                app,
                "confirm_download_plan",
                return_value=decision,
            )
        )
        return choose_quality, choose_combined_audio_quality

    def test_quit_at_confirmation_starts_no_download_or_open(self):
        with ExitStack() as stack:
            (
                choose_quality,
                choose_combined_audio_quality,
            ) = self._patch_plan_inputs(
                stack,
                outputs=app.DownloadOutputs(True, "mp3", True),
                decision="quit",
            )
            run_process = stack.enter_context(
                mock.patch.object(app, "run_process_with_pause")
            )
            subprocess_run = stack.enter_context(
                mock.patch.object(app, "open_output_directory")
            )

            self.assertEqual(app.main(), 0)

        run_process.assert_not_called()
        subprocess_run.assert_not_called()
        choose_quality.assert_called_once_with()
        choose_combined_audio_quality.assert_called_once_with()

    def test_audio_format_listing_returns_to_combined_audio_menu(self):
        with ExitStack() as stack:
            _, choose_combined_audio_quality = self._patch_plan_inputs(
                stack,
                outputs=app.DownloadOutputs(True, "none", False),
                decision="quit",
            )
            choose_combined_audio_quality.side_effect = ("7", "3")
            show_available_formats = stack.enter_context(
                mock.patch.object(app, "show_available_formats")
            )

            self.assertEqual(app.main(), 0)

        self.assertEqual(choose_combined_audio_quality.call_count, 2)
        show_available_formats.assert_called_once_with(
            self.selection,
            None,
            "ffmpeg.exe",
            "完整视频音质",
        )

    def test_format_listing_targets_first_selected_part_not_current_part(self):
        with mock.patch.object(
            app.subprocess,
            "run",
            return_value=mock.Mock(returncode=0),
        ) as subprocess_run, mock.patch("builtins.input", return_value=""):
            app.show_available_formats(
                self.selection,
                None,
                "ffmpeg.exe",
                "完整视频音质",
            )

        command = subprocess_run.call_args.args[0]
        self.assertEqual(command[-2], "--")
        self.assertEqual(command[-1], self.selection.url)
        self.assertIn("--yes-playlist", command)
        self.assertEqual(
            command[command.index("--playlist-items") + 1],
            "1",
        )

    def test_custom_parts_are_shared_by_video_audio_and_video_only(self):
        commands = []

        def fake_run(command):
            commands.append(command)
            return ProcessResult(0, False)

        with tempfile.TemporaryDirectory() as output_dir, ExitStack() as stack:
            output_path = Path(output_dir)
            cache_dir = output_path / "cache"
            manifest_path = cache_dir / "audio-sources.jsonl"
            stack.enter_context(
                mock.patch.object(app, "OUTPUT_DIR", output_path)
            )
            self._patch_plan_inputs(
                stack,
                outputs=app.DownloadOutputs(True, "mp3", True),
                decision="start",
            )
            stack.enter_context(
                mock.patch.object(
                    app,
                    "run_process_with_pause",
                    side_effect=fake_run,
                )
            )
            stack.enter_context(
                mock.patch.object(
                    app,
                    "audio_cache_paths",
                    return_value=(cache_dir, manifest_path),
                )
            )
            stack.enter_context(
                mock.patch.object(
                    app,
                    "read_audio_manifest",
                    return_value=[object(), object(), object()],
                )
            )
            convert_audio = stack.enter_context(
                mock.patch.object(
                    app,
                    "convert_audio_sources",
                    return_value=(False, []),
                )
            )
            subprocess_run = stack.enter_context(
                mock.patch.object(app, "open_output_directory")
            )

            self.assertEqual(app.main(), 0)

        self.assertEqual(len(commands), 3)
        self.assertEqual(
            commands[0][commands[0].index("--format") + 1],
            "bv[height<=1080]+30280/"
            "bv[height<=1080]+30232/"
            "bv[height<=1080]+30216",
        )
        playlist_values = [
            command[command.index("--playlist-items") + 1]
            for command in commands
        ]
        self.assertEqual(playlist_values, ["1,3,4", "1,3,4", "1,3,4"])
        convert_audio.assert_called_once()
        subprocess_run.assert_called_once_with()

    def test_combined_failure_still_runs_selected_video_only_output(self):
        commands = []
        results = iter((ProcessResult(4, False), ProcessResult(0, False)))

        def fake_run(command):
            commands.append(command)
            return next(results)

        with tempfile.TemporaryDirectory() as output_dir, ExitStack() as stack:
            output_path = Path(output_dir)
            stack.enter_context(
                mock.patch.object(app, "OUTPUT_DIR", output_path)
            )
            self._patch_plan_inputs(
                stack,
                outputs=app.DownloadOutputs(True, "none", True),
                decision="start",
            )
            stack.enter_context(
                mock.patch.object(
                    app,
                    "run_process_with_pause",
                    side_effect=fake_run,
                )
            )
            stack.enter_context(mock.patch.object(app, "open_output_directory"))
            stdout = io.StringIO()
            with redirect_stdout(stdout):
                self.assertEqual(app.main(), 1)

        self.assertEqual(len(commands), 2)
        self.assertIn("--merge-output-format", commands[0])
        self.assertIn(
            ".video-only-",
            commands[1][commands[1].index("--output") + 1],
        )
        rendered = stdout.getvalue()
        self.assertIn("[1/2] 正在处理：完整视频", rendered)
        self.assertIn("[2/2] 正在处理：无声音视频", rendered)
        self.assertIn("完整视频下载失败", rendered)
        self.assertIn("以下所选输出未能全部完成：完整视频", rendered)

    def test_audio_only_skips_quality_and_runs_one_numbered_task(self):
        commands = []

        def fake_run(command):
            commands.append(command)
            return ProcessResult(0, False)

        with tempfile.TemporaryDirectory() as output_dir, ExitStack() as stack:
            output_path = Path(output_dir)
            cache_dir = output_path / "cache"
            manifest_path = cache_dir / "audio-sources.jsonl"
            stack.enter_context(
                mock.patch.object(app, "OUTPUT_DIR", output_path)
            )
            (
                choose_quality,
                choose_combined_audio_quality,
            ) = self._patch_plan_inputs(
                stack,
                outputs=app.DownloadOutputs(False, "mp3", False),
                decision="start",
            )
            stack.enter_context(
                mock.patch.object(
                    app,
                    "run_process_with_pause",
                    side_effect=fake_run,
                )
            )
            stack.enter_context(
                mock.patch.object(
                    app,
                    "audio_cache_paths",
                    return_value=(cache_dir, manifest_path),
                )
            )
            stack.enter_context(
                mock.patch.object(
                    app,
                    "read_audio_manifest",
                    return_value=[object(), object(), object()],
                )
            )
            stack.enter_context(
                mock.patch.object(
                    app,
                    "convert_audio_sources",
                    return_value=(False, []),
                )
            )
            subprocess_run = stack.enter_context(
                mock.patch.object(app, "open_output_directory")
            )
            stdout = io.StringIO()
            with redirect_stdout(stdout):
                self.assertEqual(app.main(), 0)

        choose_quality.assert_not_called()
        choose_combined_audio_quality.assert_not_called()
        self.assertEqual(len(commands), 1)
        self.assertIn("--print-to-file", commands[0])
        self.assertNotIn("--merge-output-format", commands[0])
        self.assertIn("[1/1] 正在取得独立 MP3", stdout.getvalue())
        self.assertNotIn("正在处理：完整视频", stdout.getvalue())
        subprocess_run.assert_called_once_with()

    def test_video_only_runs_without_combined_or_audio_task(self):
        commands = []

        def fake_run(command):
            commands.append(command)
            return ProcessResult(0, False)

        with tempfile.TemporaryDirectory() as output_dir, ExitStack() as stack:
            output_path = Path(output_dir)
            stack.enter_context(
                mock.patch.object(app, "OUTPUT_DIR", output_path)
            )
            (
                choose_quality,
                choose_combined_audio_quality,
            ) = self._patch_plan_inputs(
                stack,
                outputs=app.DownloadOutputs(False, "none", True),
                decision="start",
            )
            stack.enter_context(
                mock.patch.object(
                    app,
                    "run_process_with_pause",
                    side_effect=fake_run,
                )
            )
            subprocess_run = stack.enter_context(
                mock.patch.object(app, "open_output_directory")
            )
            stdout = io.StringIO()
            with redirect_stdout(stdout):
                self.assertEqual(app.main(), 0)

        choose_quality.assert_called_once_with()
        choose_combined_audio_quality.assert_not_called()
        self.assertEqual(len(commands), 1)
        self.assertIn(
            ".video-only-",
            commands[0][commands[0].index("--output") + 1],
        )
        self.assertNotIn("--merge-output-format", commands[0])
        self.assertIn("[1/1] 正在处理：无声音视频", stdout.getvalue())
        self.assertNotIn("正在处理：完整视频", stdout.getvalue())
        subprocess_run.assert_called_once_with()

    def test_audio_and_video_only_share_parts_without_combined_video(self):
        commands = []

        def fake_run(command):
            commands.append(command)
            return ProcessResult(0, False)

        with tempfile.TemporaryDirectory() as output_dir, ExitStack() as stack:
            output_path = Path(output_dir)
            cache_dir = output_path / "cache"
            manifest_path = cache_dir / "audio-sources.jsonl"
            stack.enter_context(
                mock.patch.object(app, "OUTPUT_DIR", output_path)
            )
            self._patch_plan_inputs(
                stack,
                outputs=app.DownloadOutputs(False, "mp3", True),
                decision="start",
            )
            stack.enter_context(
                mock.patch.object(
                    app,
                    "run_process_with_pause",
                    side_effect=fake_run,
                )
            )
            stack.enter_context(
                mock.patch.object(
                    app,
                    "audio_cache_paths",
                    return_value=(cache_dir, manifest_path),
                )
            )
            stack.enter_context(
                mock.patch.object(
                    app,
                    "read_audio_manifest",
                    return_value=[object(), object(), object()],
                )
            )
            stack.enter_context(
                mock.patch.object(
                    app,
                    "convert_audio_sources",
                    return_value=(False, []),
                )
            )
            stack.enter_context(mock.patch.object(app, "open_output_directory"))
            stdout = io.StringIO()
            with redirect_stdout(stdout):
                self.assertEqual(app.main(), 0)

        self.assertEqual(len(commands), 2)
        self.assertIn("--print-to-file", commands[0])
        self.assertIn(
            ".video-only-",
            commands[1][commands[1].index("--output") + 1],
        )
        playlist_values = [
            command[command.index("--playlist-items") + 1]
            for command in commands
        ]
        self.assertEqual(playlist_values, ["1,3,4", "1,3,4"])
        rendered = stdout.getvalue()
        self.assertIn("[1/2] 正在取得独立 MP3", rendered)
        self.assertIn("[2/2] 正在处理：无声音视频", rendered)
        self.assertNotIn("正在处理：完整视频", rendered)

    def test_empty_plan_defense_runs_nothing_and_creates_no_output_dir(self):
        with tempfile.TemporaryDirectory() as temp_dir, ExitStack() as stack:
            output_path = Path(temp_dir) / "must-not-exist"
            stack.enter_context(
                mock.patch.object(app, "OUTPUT_DIR", output_path)
            )
            (
                choose_quality,
                choose_combined_audio_quality,
            ) = self._patch_plan_inputs(
                stack,
                outputs=app.DownloadOutputs(False, "none", False),
                decision="start",
            )
            run_process = stack.enter_context(
                mock.patch.object(app, "run_process_with_pause")
            )
            combined_builder = stack.enter_context(
                mock.patch.object(app, "build_download_command")
            )
            audio_builder = stack.enter_context(
                mock.patch.object(app, "build_audio_source_command")
            )
            video_builder = stack.enter_context(
                mock.patch.object(app, "build_video_only_track_command")
            )
            subprocess_run = stack.enter_context(
                mock.patch.object(app, "open_output_directory")
            )

            self.assertEqual(app.main(), 1)

        choose_quality.assert_not_called()
        choose_combined_audio_quality.assert_not_called()
        run_process.assert_not_called()
        combined_builder.assert_not_called()
        audio_builder.assert_not_called()
        video_builder.assert_not_called()
        subprocess_run.assert_not_called()
        self.assertFalse(output_path.exists())


class WindowsBrowserTests(unittest.TestCase):
    def test_discovers_only_existing_cookie_profiles_and_custom_firefox_profile(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            local = root / "Local"
            roaming = root / "Roaming"
            chrome = local / "Google/Chrome/User Data/Default"
            edge = local / "Microsoft/Edge/User Data/Profile 2"
            empty = local / "Google/Chrome/User Data/Profile 1"
            firefox_root = roaming / "Mozilla/Firefox"
            firefox = root / "Custom Firefox"
            (chrome / "Network").mkdir(parents=True)
            (chrome / "Network/Cookies").touch()
            edge.mkdir(parents=True)
            (edge / "Cookies").touch()
            empty.mkdir(parents=True)
            firefox.mkdir()
            (firefox / "cookies.sqlite").touch()
            firefox_root.mkdir(parents=True)
            (firefox_root / "profiles.ini").write_text(
                "[Profile0]\nName=Personal\nIsRelative=0\nPath={}\n".format(firefox),
                encoding="utf-8",
            )
            with mock.patch.dict(os.environ, {"LOCALAPPDATA": str(local), "APPDATA": str(roaming)}, clear=True):
                browsers = app.available_browsers()
            self.assertEqual([item["browser"] for item in browsers], ["chrome", "edge", "firefox"])
            self.assertEqual([item["profile"] for item in browsers], [chrome.resolve(), edge.resolve(), firefox.resolve()])
            self.assertEqual(browsers[0]["id"], "chrome:{}".format(chrome.resolve()))

    def test_anonymous_is_first_and_default_even_when_profiles_exist(self):
        browser = {"label": "Chrome Default"}
        output = io.StringIO()
        with mock.patch.object(app, "available_browsers", return_value=[browser]), mock.patch("builtins.input", return_value=""), redirect_stdout(output):
            self.assertIsNone(app.choose_login_source())
        self.assertIn("1. 匿名下载（默认", output.getvalue())
        self.assertIn("2. Chrome Default", output.getvalue())

    def test_profile_selection_starts_at_two(self):
        browser = {"label": "Firefox Personal"}
        with mock.patch.object(app, "available_browsers", return_value=[browser]), mock.patch("builtins.input", return_value="2"), redirect_stdout(io.StringIO()):
            self.assertIs(app.choose_login_source(), browser)

    def test_browser_login_opens_selected_chromium_profile_without_shell(self):
        browser = {"app": "Microsoft Edge", "browser": "edge", "profile": Path("C:/User Data/Profile 2"), "executable": Path("C:/Microsoft/Edge/msedge.exe")}
        with mock.patch("builtins.input", side_effect=["l", ""]), mock.patch.object(app.subprocess, "Popen") as launch, redirect_stdout(io.StringIO()):
            app.offer_browser_login(browser)
        launch.assert_called_once_with([str(browser["executable"]), "--profile-directory=Profile 2", app.LOGIN_URL])

    def test_chromium_failure_explains_encryption_and_web_qr_alternative(self):
        output = io.StringIO()
        with redirect_stdout(output):
            app.show_failure_hint("edge:C:/User Data/Default")
        self.assertIn("应用绑定加密", output.getvalue())
        self.assertIn("S 网页扫码登录", output.getvalue())
        self.assertNotIn("管理员", output.getvalue())


class WindowsRuntimeTests(unittest.TestCase):
    def test_path_overrides_work_without_a_home_directory(self):
        with mock.patch.object(Path, "home", side_effect=RuntimeError("No home directory")), mock.patch.dict(os.environ, {
            "BILIBILI_DOWNLOADER_OUTPUT_DIR": "C:/test-output",
            "BILIBILI_DOWNLOADER_CACHE_DIR": "C:/test-cache",
        }):
            namespace = runpy.run_path(app.__file__)
        self.assertEqual(namespace["OUTPUT_DIR"], Path("C:/test-output"))
        self.assertEqual(namespace["CACHE_ROOT"], Path("C:/test-cache"))

    def test_frozen_uses_only_bundled_ytdlp_even_if_vendor_exists(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "vendor").mkdir()
            (root / "vendor/yt-dlp.exe").touch()
            self.assertEqual(app.resolve_ytdlp_path(root / "src", True), root / "src/bin/yt-dlp.exe")
            self.assertEqual(app.resolve_ytdlp_path(root / "src", False), root / "vendor/yt-dlp.exe")

    def test_source_prefers_local_bin_tool_over_vendor(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "bin").mkdir()
            executable = root / "bin/yt-dlp.exe"
            executable.touch()
            self.assertEqual(app.resolve_ytdlp_path(root, False), executable)

    def test_self_test_succeeds_for_both_source_and_frozen_without_network(self):
        for frozen in (False, True):
            with self.subTest(frozen=frozen), mock.patch.object(app, "qr_runtime_self_check", return_value=True), mock.patch.object(app, "FROZEN", frozen), mock.patch.object(app, "ensure_runtime", return_value="ffmpeg.exe"), mock.patch.object(app.subprocess, "run", side_effect=[mock.Mock(returncode=0, stdout="2026.08.19\n"), mock.Mock(returncode=0, stdout="ffmpeg version 8\n")]) as run, redirect_stdout(io.StringIO()) as output:
                self.assertEqual(app.run_self_test(), 0)
                report = json.loads(output.getvalue())
                self.assertIs(report["frozen"], frozen)
                self.assertTrue(report["ok"])
                self.assertEqual(report["app_version"], app.APP_VERSION)
                self.assertEqual(run.call_count, 2)
                self.assertEqual(run.call_args.kwargs["encoding"], "utf-8")

    def test_self_test_reports_missing_tools_as_json(self):
        with mock.patch.object(app, "ensure_runtime", side_effect=RuntimeError("missing tool")), redirect_stdout(io.StringIO()) as output:
            self.assertEqual(app.run_self_test(), 1)
        report = json.loads(output.getvalue())
        self.assertFalse(report["ok"])
        self.assertEqual(report["error"], "missing tool")

    def test_explorer_failure_does_not_fail_download(self):
        with mock.patch.object(app.os, "startfile", side_effect=OSError("unavailable"), create=True), redirect_stdout(io.StringIO()) as output:
            app.open_output_directory()
        self.assertIn(str(app.OUTPUT_DIR), output.getvalue())

    def test_no_open_environment_suppresses_explorer_for_automated_runs(self):
        with mock.patch.dict(os.environ, {"BILIBILI_DOWNLOADER_NO_OPEN": "1"}), mock.patch.object(app.os, "startfile", create=True) as startfile:
            app.open_output_directory()
        startfile.assert_not_called()

    def test_version_exits_without_running_interactive_frontend(self):
        with mock.patch.object(app, "configure_console"), mock.patch.object(app.sys, "argv", ["app.exe", "--version"]), mock.patch.object(app, "main") as main, redirect_stdout(io.StringIO()) as output:
            self.assertEqual(app.cli(), 0)
        self.assertIn("Windows v" + app.APP_VERSION, output.getvalue())
        main.assert_not_called()

    def test_frozen_interactive_console_keeps_result_visible(self):
        with mock.patch.object(app, "FROZEN", True), mock.patch.object(app, "configure_console"), mock.patch.object(app.sys, "argv", ["app.exe"]), mock.patch.object(app.sys.stdin, "isatty", return_value=True), mock.patch.object(app, "main", return_value=1), mock.patch("builtins.input", return_value="") as prompt:
            self.assertEqual(app.cli(), 1)
        prompt.assert_called_once()

    def test_frozen_pipe_does_not_wait_to_close(self):
        with mock.patch.object(app, "FROZEN", True), mock.patch.object(app, "configure_console"), mock.patch.object(app.sys, "argv", ["app.exe"]), mock.patch.object(app.sys.stdin, "isatty", return_value=False), mock.patch.object(app, "main", return_value=0), mock.patch("builtins.input") as prompt:
            self.assertEqual(app.cli(), 0)
        prompt.assert_not_called()

    def test_self_test_never_waits_for_interactive_console(self):
        with mock.patch.object(app, "FROZEN", True), mock.patch.object(app, "configure_console"), mock.patch.object(app.sys, "argv", ["app.exe", "--self-test"]), mock.patch.object(app, "run_self_test", return_value=0), mock.patch("builtins.input") as prompt:
            self.assertEqual(app.cli(), 0)
        prompt.assert_not_called()


class AudioSafetyTests(unittest.TestCase):
    def test_manifest_path_outside_cache_never_runs_ffmpeg_or_deletes_source(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            cache_dir = root / "cache"
            cache_dir.mkdir()
            outside_source = root / "outside-source.flac"
            outside_source.write_bytes(b"must remain untouched")
            manifest_path = cache_dir / "audio-sources.jsonl"
            manifest_path.write_text(
                json.dumps(
                    {
                        "filepath": str(outside_source),
                        "acodec": "flac",
                        "id": "BV1_OUTSIDE",
                        "title": "外部源",
                        "playlist_index": 1,
                    },
                    ensure_ascii=False,
                )
                + "\n",
                encoding="utf-8",
            )

            with mock.patch.object(app, "OUTPUT_DIR", root / "output"), \
                    mock.patch.object(
                        app,
                        "build_audio_conversion",
                    ) as build_conversion, \
                    mock.patch.object(
                        app,
                        "run_process_with_pause",
                    ) as run_process:
                cancelled, failures = app.convert_audio_sources(
                    "flac",
                    "ffmpeg.exe",
                    cache_dir,
                    manifest_path,
                )

            self.assertFalse(cancelled)
            self.assertEqual(failures, ["外部源（缓存路径异常）"])
            self.assertTrue(outside_source.is_file())
            self.assertEqual(
                outside_source.read_bytes(),
                b"must remain untouched",
            )
            build_conversion.assert_not_called()
            run_process.assert_not_called()


if __name__ == "__main__":
    unittest.main()
