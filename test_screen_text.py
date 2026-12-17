import unittest
from pathlib import Path
from unittest.mock import patch

import screen_text


class ScreenTextTests(unittest.TestCase):
    def test_keeps_unique_readable_lines_in_time_order(self):
        text = ["  Café   moído! ", "CAFÉ MOÍDO.", "é", "Segunda etapa", "!!!"]
        self.assertEqual(screen_text._consolidate(text), "Café moído!\nSegunda etapa")

    def test_limits_output(self):
        self.assertLessEqual(len(screen_text._consolidate(["palavra " * 1000])), 1500)

    def test_short_clip_sample_fits_video(self):
        times = screen_text._times(0.2)
        self.assertTrue(times)
        self.assertTrue(all(0 <= value < 0.2 for value in times))

    def test_samples_include_opening_and_end(self):
        times = screen_text._times(180)
        self.assertLessEqual(len(times), 9)
        self.assertLess(times[0], 1)
        self.assertGreater(times[-1], 150)

    def test_unavailable_without_tools(self):
        with patch("screen_text.shutil.which", return_value=None):
            self.assertFalse(screen_text.available())
            self.assertEqual(screen_text.extract(Path("video.mp4")), "")

    def test_missing_video_is_empty(self):
        self.assertEqual(screen_text.extract(Path("/missing/video.mp4")), "")

    def test_scene_labels_require_high_confidence_and_allowlist(self):
        frames = [["coffee", 0.93], ["person", 0.99], ["food", 0.4], ["coffee", 0.98]]
        self.assertEqual(screen_text._scenes(frames), "café")

    def test_analyze_missing_returns_empty_signals(self):
        self.assertEqual(screen_text.analyze(Path("/missing/video.mp4")), {"text": "", "scenes": ""})

    def test_discards_counter_noise_and_keeps_numeric_evidence(self):
        self.assertEqual(screen_text._consolidate(["100 07", "1500 03", "3,6%", "200 LEADS"]),
                         "3,6%\n200 LEADS")

    def test_frames_cleaned_after_ocr(self):
        import tempfile
        import subprocess
        import json
        frames = []

        def subprocess_boundary(command, **options):
            self.assertGreater(options["timeout"], 0)
            if command[0] == "ffmpeg":
                frame = Path(command[-1])
                frame.write_bytes(b"frame")
                frames.append(frame)
                return subprocess.CompletedProcess(command, 0, b"")
            self.assertEqual(command[0], "osascript")
            self.assertEqual(command[-len(frames):], frames)
            return subprocess.CompletedProcess(command, 0, json.dumps({
                "lines": ["Gancho", "gancho!"], "labels": [["food", .99]],
            }).encode())

        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "origem.mp4"
            source.write_bytes(b"original")
            with patch("screen_text.available", return_value=True), \
                    patch("screen_text._engines", return_value=iter(["osascript"])), \
                    patch("screen_text._probe", return_value=({"index": 0}, None, 10)), \
                    patch("screen_text.subprocess.run", side_effect=subprocess_boundary):
                self.assertEqual(screen_text.analyze(source), {"text": "Gancho", "scenes": "comida"})
            self.assertFalse(frames[0].parent.exists())
            self.assertEqual(source.read_bytes(), b"original")
