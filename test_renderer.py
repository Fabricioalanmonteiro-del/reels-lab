"""Exercise real exports, including the pixels users see."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import renderer


def ffmpeg(*args):
    return subprocess.check_output(
        ["ffmpeg", "-nostdin", "-v", "error", *args], timeout=30
    )


def frame(video, seconds):
    return ffmpeg("-ss", str(seconds), "-i", video, "-frames:v", "1",
                  "-pix_fmt", "gray", "-f", "rawvideo", "-")


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg required")
class RenderTests(unittest.TestCase):
    hooks = ["W" * 100, "É possível economizar 100%?", "Café d'água: R$ 3,50!"]

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.source = self.folder / "source"
        size = patch.dict(os.environ, REELS_LAB_SIZE="360x640")
        size.start()
        self.addCleanup(size.stop)

    def test_landscape_with_audio_and_safe_caption(self):
        ffmpeg("-f", "lavfi", "-i", "color=gray:s=320x180:r=10:d=3.5",
               "-f", "lavfi", "-i", "sine=duration=3.5", "-c:v", "libx264",
               "-c:a", "aac", "-f", "mp4", self.source)
        progress = []

        def record(index):
            self.assertFalse((self.folder / f"gancho-{index}.mp4").exists())
            progress.append(index)

        info = renderer.render(self.source, self.hooks, self.folder, on_progress=record)
        self.assertEqual(progress, [1, 2, 3])
        self.assertEqual(info, dict(width=360, height=640, duration=3.5,
                                    quality="high", hasAudio=True))
        self.assertTrue(self.source.is_file())
        for i in progress:
            video = self.folder / f"gancho-{i}.mp4"
            streams = json.loads(subprocess.check_output([
                "ffprobe", "-v", "error", "-show_streams", "-of", "json", video
            ]))["streams"]
            self.assertEqual([s["codec_name"] for s in streams], ["h264", "aac"])
            self.assertEqual(streams[0]["pix_fmt"], "yuv420p")
            self.assertEqual(streams[0]["has_b_frames"], 0)
            data = video.read_bytes()
            self.assertNotIn(b"elst", data[:data.index(b"mdat")])
            self.assertLess(data.index(b"moov"), data.index(b"mdat"))
            for field, tolerance in (("start_time", .025), ("duration", .05)):
                self.assertAlmostEqual(float(streams[0][field]), float(streams[1][field]),
                                       delta=tolerance)
            self.assertEqual(streams[0]["sample_aspect_ratio"], "1:1")
            self.assertEqual((streams[0]["width"], streams[0]["height"]), (360, 640))
            opening = frame(video, 0)
            ink = [divmod(n, 360) for n, pixel in enumerate(opening) if pixel > 190]
            self.assertTrue(ink)
            self.assertTrue(all(80 < y < 304 and 25 < x < 335 for y, x in ink))
            after = frame(video, 3.1)
            self.assertLess(max(after), 170)
            # A 16:9 image at 360 px spans about 202 rows, with a darker backdrop.
            column = after[180::360]
            self.assertAlmostEqual(sum(p > 110 for p in column), 202, delta=3)
            self.assertGreater(column[10], 15)

    def test_silent_phone_video_is_rotated_once(self):
        raw = self.folder / "camera.mp4"
        ffmpeg("-f", "lavfi", "-i", "color=gray:s=320x180:r=10:d=0.5",
               "-vf", "drawbox=w=iw/2:h=ih:color=white:t=fill", "-c:v", "libx264", raw)
        ffmpeg("-i", raw, "-c", "copy", "-metadata:s:v:0", "rotate=90",
               "-f", "mp4", self.source)
        info = renderer.render(self.source, self.hooks, self.folder, "standard")
        self.assertFalse(info["hasAudio"])
        self.assertEqual(info["quality"], "standard")
        video = self.folder / "gancho-1.mp4"
        self.assertFalse(subprocess.check_output([
            "ffprobe", "-v", "error", "-select_streams", "a", "-show_streams", video
        ]))
        output = frame(video, 0)
        self.assertAlmostEqual(output[0], 128, delta=5)
        self.assertGreater(output[-1], 240)

    def test_duration_limit_is_checked_before_first_export(self):
        ffmpeg("-f", "lavfi", "-i", "color=s=32x32:r=1:d=181", "-c:v", "libx264",
               "-f", "mp4", self.source)
        with self.assertRaisesRegex(ValueError, "3 minutos"):
            renderer.render(self.source, self.hooks, self.folder)
        self.assertEqual(list(self.folder.iterdir()), [self.source])

    def test_streaming_webm_without_duration(self):
        # Like MediaRecorder, the WebM muxer cannot seek back into a pipe to add duration.
        self.source.write_bytes(ffmpeg(
            "-f", "lavfi", "-i", "color=s=160x90:r=10:d=1.5", "-c:v", "libvpx",
            "-f", "webm", "pipe:1"))
        metadata = json.loads(subprocess.check_output([
            "ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json",
            self.source]))
        self.assertNotIn("duration", metadata["format"])
        info = renderer.render(self.source, self.hooks, self.folder, "standard")
        self.assertAlmostEqual(info["duration"], 1.5, delta=.01)
        self.assertTrue(frame(self.folder / "gancho-3.mp4", 1.3))

    def test_rejects_long_streaming_webm(self):
        self.source.write_bytes(ffmpeg(
            "-f", "lavfi", "-i", "color=s=32x32:r=1:d=181", "-c:v", "libvpx",
            "-f", "webm", "pipe:1"))
        with self.assertRaisesRegex(ValueError, "3 minutos"):
            renderer.render(self.source, self.hooks, self.folder)
        self.assertEqual(list(self.folder.iterdir()), [self.source])

    def test_rejects_playlists_disguised_as_video(self):
        self.source.write_text("#EXTM3U\n#EXT-X-TARGETDURATION:1\n#EXTINF:1,\nmissing.ts\n")
        with self.assertRaisesRegex(ValueError, "vídeo|MP4"):
            renderer.render(self.source, self.hooks, self.folder)

    def test_warns_about_unsupported_characters_before_rendering(self):
        with self.assertRaisesRegex(ValueError, "emoji|caractere"):
            renderer.render(self.source, ["Teste", "Olá 🚀", "Café"], self.folder)


if __name__ == "__main__":
    unittest.main()
