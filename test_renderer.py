"""Exercise real exports, including the pixels users see."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import lettering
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


class StyleTests(unittest.TestCase):
    def test_partial_styles_override_only_the_supplied_options(self):
        self.assertEqual(renderer.normalize_style({"color": "#9248bc"}), {
            "font": "sans", "color": "#9248BC", "background": "#12121B",
            "accent": "#B6FF56", "layout": "classic", "animation": "none",
            "position": "top", "size": "m",
        })

    def test_rejects_invalid_options_and_extra_keys(self):
        for style in ([], "", False, {"background": "#000\n"}, {"font": "../font.ttf"},
                      {"accent": "#45678Z"}, {"color": "#FFFFFF\n"}, {"size": 2},
                      {"layout": "none"}, {"animation": {}}, {"position": None},
                      {"shadow": True}, {"color": "red:fontfile=/tmp/file"}):
            with self.subTest(style=style), self.assertRaises(ValueError):
                renderer.normalize_style(style)


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg required")
class LetteringTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        size = patch.dict(os.environ, REELS_LAB_SIZE="360x640")
        size.start()
        self.addCleanup(size.stop)

    def pixels(self, style, hook="O café perfeito"):
        png = renderer.preview_png(hook, style)
        self.assertEqual(png[:8], b"\x89PNG\r\n\x1a\n")
        self.assertEqual(int.from_bytes(png[16:20], "big"), 540)
        self.assertEqual(int.from_bytes(png[20:24], "big"), 960)
        path = self.folder / "preview.png"
        path.write_bytes(png)
        raw = ffmpeg("-i", path, "-pix_fmt", "rgba", "-f", "rawvideo", "-")
        self.assertEqual(raw[3], 0)
        self.assertEqual(raw[-1], 0)
        return raw

    def test_preview_has_real_color_and_transparency(self):
        for layout in ("classic", "editorial", "marker", "minimal"):
            with self.subTest(layout=layout):
                raw = self.pixels(dict(layout=layout, color="#34EFAB",
                                       background="#341232", accent="#FF0000"))
                self.assertIn(bytes.fromhex("34efabff"), raw)
                self.assertIn(bytes.fromhex("341232"), raw)
                self.assertEqual(bytes.fromhex("ff0000ff") in raw, layout in ("editorial", "marker"))
                alpha = raw[3::4]
                center = next(i for i, value in enumerate(alpha) if value > 200)
                self.assertGreater(center // 540, 145)
                self.assertLess(center // 540, 200)

    def test_fonts_sizes_and_positions_change_pixels(self):
        types = {self.pixels(dict(font=font))[3::4] for font in ("sans", "serif", "mono", "impact")}
        self.assertEqual(len(types), 4)
        areas = []
        for size, position, target in (("s", "top", 154), ("m", "middle", 480), ("l", "bottom", 720)):
            alpha = self.pixels(dict(size=size, position=position), "Oi!")[3::4]
            ink = [i // 540 for i, a in enumerate(alpha) if a > 190]
            anchor = {"top": min(ink), "middle": sum(ink) / len(ink), "bottom": max(ink)}
            self.assertAlmostEqual(anchor[position], target, delta=4)
            areas.append(len(ink))
        self.assertLess(areas[0], areas[1])
        self.assertLess(areas[1], areas[2])

    def test_condensed_style_stays_distinct_without_an_installed_impact_font(self):
        # Some Linux installations have only DejaVu Sans Bold and no condensed family.
        lettering.copy_font({"font": "sans"}, self.folder)
        (self.folder / "font.ttf").rename(self.folder / "DejaVuSans-Bold.ttf")
        with patch.object(lettering, "FONT_DIRS", (self.folder,)):
            regular = self.pixels({"font": "sans"})
            condensed = self.pixels({"font": "impact"})
            self.assertLess(sum(condensed[3::4]), sum(regular[3::4]) * .9)

    def test_export_has_real_motion_then_matches_preview(self):
        source = self.folder / "source"
        ffmpeg("-f", "lavfi", "-i", "color=black:s=180x320:r=30:d=3.2",
               "-c:v", "libx264", "-f", "mp4", source)
        for motion in ("fade", "rise", "pop"):
            with self.subTest(motion=motion):
                style = dict(animation=motion, position="middle", layout="editorial",
                             accent="#FF8800", background="#333366", font="serif")
                renderer.render(source, ["O café perfeito"], self.folder, style=style)
                path = self.folder / "gancho-1.mp4"
                rgb = ffmpeg("-i", path, "-vf", "select='eq(n,0)+eq(n,2)+eq(n,6)+eq(n,15)+eq(n,87)+eq(n,92)'",
                             "-fps_mode", "vfr", "-pix_fmt", "gray", "-f", "rawvideo", "-")
                n = 360 * 640
                begin, early, peak, steady, end, gone = [rgb[i:i+n] for i in range(0, len(rgb), n)]
                self.assertLess(max(begin), 10)
                self.assertLess(max(gone), 10)
                self.assertTrue(0 < sum(early) < sum(steady))
                self.assertTrue(0 < sum(end) < sum(steady))
                preview = self.pixels(style)
                original = [i for i, a in enumerate(preview[3::4]) if a > 190]
                self.assertAlmostEqual(min(original) // 540 / 1.5,
                                       next(i // 360 for i, p in enumerate(steady) if p > 25), delta=3)

                def box(data):
                    # Track the orange stripe as well as the brighter white lettering.
                    threshold = 0.4 * max(data)
                    coords = [divmod(i, 360) for i, p in enumerate(data) if p > threshold]
                    return min(y for y, x in coords), max(x for y, x in coords) - min(x for y, x in coords)

                y, width = box(steady)
                ey, ew = box(early)
                _, pw = box(peak)
                if motion == "rise":
                    self.assertGreater(ey, y + 4)
                elif motion == "pop":
                    self.assertGreater(pw, width + 3)
                    self.assertLess(ew, width - 3)
                else:
                    self.assertAlmostEqual(ey, y, delta=2)
                    self.assertAlmostEqual(ew, width, delta=3)


if __name__ == "__main__":
    unittest.main()
