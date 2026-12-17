"""Run with python3 -m unittest. Only the video encoder is substituted."""
import json
import os
import signal
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch
from urllib.parse import quote

import app

HOOKS = ["É agora?", "Teste B", "Terceira opção"]
META = dict(width=720, height=1280, duration=12.5, hasAudio=True, quality="standard")
UPLOAD = {"X-Reels-Hooks": quote(json.dumps(HOOKS, ensure_ascii=False)),
          "X-Reels-Name": quote("Ação 1"), "X-Reels-Quality": "standard"}


class ApiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        class QuietHandler(app.LocalHandler):
            def log_message(self, *args):
                pass

        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), QuietHandler)
        cls.host = "127.0.0.1:%d" % cls.server.server_port
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join()

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.media = self.root / "renders"
        media = patch.object(app, "MEDIA", self.media)
        media.start()
        self.addCleanup(media.stop)

    def request(self, path, status=200, method="GET", body=None, **headers):
        with closing(HTTPConnection(self.host, timeout=5)) as conn:
            if method == "POST":
                headers.setdefault("Origin", "http://" + self.host)
            if isinstance(body, dict):
                body = json.dumps(body).encode()
                headers["Content-Type"] = "application/json"
            conn.request(method, path, body=body, headers=headers)
            response = conn.getresponse()
            data = response.read()
            self.assertEqual(response.status, status, data[:300])
            if response.headers.get_content_type() == "application/json" and method != "HEAD":
                data = json.loads(data)
            return data, response.headers

    def pilot(self, name="Piloto"):
        from storage import import_batch
        files = [self.root / f"{i}.mp4" for i in range(3)]
        for file in files:
            file.write_bytes(b"0123456789")
        return import_batch(files, HOOKS, name, META, self.media)

    def poll(self, job):
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            result, _ = self.request("/api/jobs/" + job)
            if result["status"] != "rendering":
                return result
            time.sleep(0.01)
        self.fail("O trabalho não terminou.")

    def test_styled_upload_is_normalized_preserved_and_guarded(self):
        style = {"animation": "rise", "position": "middle", "font": "serif", "color": "#ABCDEF"}

        def encode(source, hooks, folder, quality, on_progress, style):
            self.assertEqual(style["animation"], "rise")
            for i in range(1, 4):
                (folder / f"gancho-{i}.mp4").write_bytes(b"rendered")
            return dict(META, quality=quality)

        with patch.object(app, "render", encode):
            headers = {**UPLOAD, "X-Reels-Style": quote(json.dumps(style))}
            job = self.request("/render", 202, "POST", b"clip", **headers)[0]["id"]
            batch = self.poll(job)["batch"]
        self.assertEqual(batch["style"]["color"].upper(), "#ABCDEF")
        self.assertIn("layout", batch["style"])
        self.assertEqual(batch, self.request("/api/batches")[0]["batches"][0])
        for bad in ({"font": "../font.ttf"}, {"animation": "bad"}, {"background": "url(file)"}, []):
            headers["X-Reels-Style"] = quote(json.dumps(bad))
            self.request("/render", 400, "POST", b"clip", **headers)

    def test_transparent_preview_and_limits(self):
        data, headers = self.request("/api/preview", 200, "POST",
                                     {"hook": "E agora?", "style": {"layout": "editorial"}})
        self.assertEqual(headers.get_content_type(), "image/png")
        self.assertEqual(data[:8], b"\x89PNG\r\n\x1a\n")
        self.assertEqual(int.from_bytes(data[16:20], "big"), 540)
        self.assertEqual(int.from_bytes(data[20:24], "big"), 960)
        for bad in [None, "a"*101, "hello\nworld", {}, 32]:
            self.request("/api/preview", 400, "POST", {"hook": bad})
        self.request("/api/preview", 403, "POST", {"hook": "ok"}, Origin="https://example.com")
        self.assertEqual(self.request("/api/batches")[0]["batches"], [])

    def test_suggestions_are_private_ephemeral_and_editable(self):
        result = dict(hooks=HOOKS, transcript="teste", sources=["speech"], model="test")
        with patch("app.analyze_video", return_value=result) as ai:
            data, _ = self.request("/api/suggest", 200, "POST", b"clip",
                                   **{"X-Reels-Context": quote("Ângulo comercial")})
            self.assertEqual(data, result)
            path,context = ai.call_args.args
            self.assertEqual(context,"Ângulo comercial")
            self.assertFalse(path.exists())
            self.assertEqual(self.request("/api/batches")[0], {"batches": []})
            self.request("/api/suggest", 403, "POST", b"clip", Origin="https://example.com")
            self.request("/api/suggest", 400, "POST", {"context":""})
            self.request("/api/suggest", 400, "POST", {"context":"x"*801})
            self.request("/api/suggest", 200, "POST", {"context":"Descrição manual"})
            self.assertEqual(ai.call_args.args, (None, "Descrição manual"))
            self.assertEqual(ai.call_count,2)
        with patch("app.analyze_video",side_effect=ValueError("Sem fala.")) as failed:
            self.request("/api/suggest", 400, "POST", b"clip")
            self.assertFalse(failed.call_args.args[0].exists())
        self.assertTrue(app.PROCESSING_SLOT.acquire(blocking=False))
        try:
            self.request("/api/suggest", 429, "POST", b"clip")
            self.request("/render", 429, "POST", b"clip", **UPLOAD)
        finally:
            app.PROCESSING_SLOT.release()


    def test_private_routes(self):
        self.assertEqual(self.request("/api/batches")[0], {"batches": []})
        self.request("/api/batches", 403, Host="example.org")
        self.request("/api/batches", 403, Origin="https://example.org")
        self.request("/render", 403, "POST", b"x", Origin="")
        for path in ("/app.py", "/.git/config", "/renders/", "/../README.md"):
            self.request(path, 404)
        self.assertIn(b"html", self.request("/")[0].lower())

    def test_external_link_can_open_dashboard_but_not_read_data(self):
        headers = {"Sec-Fetch-Site": "cross-site", "Sec-Fetch-Mode": "navigate"}
        self.assertIn(b"html", self.request("/", **headers)[0].lower())
        self.request("/api/batches", 403, **headers)

    def test_async_render_and_slot(self):
        started, resume = threading.Event(), threading.Event()

        def encode(source, hooks, folder, quality, on_progress):
            for i in range(1, 4):
                on_progress(i)
                if i == 2:
                    started.set()
                    resume.wait(5)
                (folder / f"gancho-{i}.mp4").write_bytes(source.read_bytes())
            return dict(META, quality=quality)

        with patch.object(app, "render", encode):
            job = self.request("/render", 202, "POST", b"clip", **UPLOAD)[0]["id"]
            try:
                self.assertTrue(started.wait(2))
                self.assertEqual(self.request("/api/jobs/" + job)[0],
                                 {"status": "rendering", "current": 2})
                self.request("/render", 429, "POST", b"clip", **UPLOAD)
                self.request("/api/suggest", 429, "POST", {"context":"Moagem de café"})
                self.assertEqual(self.request("/api/batches")[0]["batches"], [])
                self.request(f"/renders/{job}/gancho-1.mp4", 404)
            finally:
                resume.set()
            result = self.poll(job)
        self.assertEqual(result["status"], "ready")
        batch = result["batch"]
        self.assertEqual(batch["id"], job)
        self.assertEqual(batch["name"], "Ação 1")
        self.assertEqual(batch["quality"], "standard")
        self.assertEqual([v["hook"] for v in batch["variants"]], HOOKS)
        self.assertFalse((self.media / job / "source").exists())
        self.assertEqual(self.request(batch["variants"][0]["url"])[0], b"clip")

    def test_failed_render_removes_upload_and_partial_files(self):
        def fail(source, hooks, folder, **kwargs):
            (folder / "gancho-1.mp4").write_bytes(b"partial")
            raise OSError("/private/path")

        with patch.object(app, "render", fail):
            job = self.request("/render", 202, "POST", b"clip", **UPLOAD)[0]["id"]
            result = self.poll(job)
        self.assertEqual(result["status"], "error")
        self.assertNotIn("/private/path", result["error"])
        self.assertFalse((self.media / job).exists())

    @unittest.skipUnless(os.name == "posix", "POSIX signals")
    def test_shutdown_finishes_render_and_discards_interrupted_upload(self):
        pilot = self.pilot()
        old = self.media / ("f" * 32)
        old.mkdir()
        (old / "source").write_bytes(b"other process")
        # Replace the encoder in a separate process so real signals reach only the test server.
        code = """
import renderer, runpy, time
def encode(source, hooks, folder, **options):
    time.sleep(0.6)
    for i in range(1, 4):
        (folder / f'gancho-{i}.mp4').write_bytes(source.read_bytes())
    return dict(width=720, height=1280, duration=1, hasAudio=False, quality='high')
renderer.render = encode
runpy.run_module('app', run_name='__main__')
"""
        import socket
        for sig in (signal.SIGTERM, signal.SIGINT):
            with socket.socket() as sock:
                sock.bind(("127.0.0.1", 0))
                port = sock.getsockname()[1]
            self.host = f"127.0.0.1:{port}"
            env = dict(os.environ, REELS_LAB_PORT=str(port), REELS_LAB_DIR=str(self.media))
            with subprocess.Popen([sys.executable, "-B", "-c", code], env=env,
                                  cwd=Path(app.__file__).parent, stdout=subprocess.PIPE,
                                  stderr=subprocess.PIPE) as proc:
                try:
                    self.assertIn(self.host.encode(), proc.stdout.readline())
                    with closing(HTTPConnection(self.host, timeout=5)) as conn:
                        if sig == signal.SIGTERM:
                            job = self.request("/render", 202, "POST", b"clip", **UPLOAD)[0]["id"]
                        else:
                            conn.request("POST", "/render", b"half", {**UPLOAD, "Content-Length": "500",
                                                                    "Origin": "http://" + self.host})
                            deadline = time.monotonic() + 2
                            while not any(p.parent != old for p in self.media.glob("*/source")):
                                if time.monotonic() >= deadline:
                                    self.fail("O servidor não iniciou o recebimento.")
                                time.sleep(0.01)
                        proc.send_signal(sig)
                        self.assertEqual(proc.wait(timeout=5), 0, proc.stderr.read())
                finally:
                    if proc.poll() is None:
                        proc.kill()
            self.assertEqual((old / "source").read_bytes(), b"other process")
            self.assertTrue((self.media / pilot["id"] / "batch.json").exists())
            self.assertTrue((self.media / job / "batch.json").exists())
            self.assertEqual(list(self.media.glob("*/source")), [old / "source"])

    def test_invalid_upload_does_not_start_work(self):
        for invalid in ({"X-Reels-Hooks": "[]"}, {"X-Reels-Hooks": '"bad"'},
                        {"X-Reels-Name": "%00"}, {"X-Reels-Quality": "fast"},
                        {"X-Reels-Hooks": quote(json.dumps(["   ", "B", "C"]))}):
            self.request("/render", 400, "POST", b"clip", **{**UPLOAD, **invalid})
        self.assertFalse(self.media.exists())

    def test_history_and_ranges(self):
        first = self.pilot()
        last = self.pilot("Novo")
        self.assertEqual(self.request("/api/batches")[0]["batches"], [last, first])
        self.assertEqual(self.request("/api/jobs/" + first["id"])[0]["batch"], first)
        url = first["variants"][0]["url"]
        self.request(url.replace("gancho-1.mp4", "batch.json"), 404)
        self.assertEqual(self.request(url, method="HEAD")[1]["Content-Length"], "10")
        for span, expected in [("1-4", b"1234"), ("8-", b"89"), ("-3", b"789"), ("9-23", b"9")]:
            data, headers = self.request(url, 206, Range="bytes=" + span)
            self.assertEqual(data, expected)
            self.assertEqual(headers["Accept-Ranges"], "bytes")
        for span in ("10-", "4-1", "-0", "1-2,3-4"):
            self.assertEqual(self.request(url, 416, Range="bytes=" + span)[1]["Content-Range"],
                             "bytes */10")
        path = self.media / first["id"] / "gancho-1.mp4"
        path.unlink()
        path.symlink_to(self.root / "0.mp4")
        self.request(url, 404)

    def test_corrupt_record_cannot_break_history(self):
        good = self.pilot()
        bad = self.pilot()
        path = self.media / bad["id"] / "batch.json"
        for data in ("{", json.dumps({**bad, "variants": []}), json.dumps({**bad, "width": "x"})):
            path.write_text(data, encoding="utf-8")
            self.assertEqual(self.request("/api/batches")[0]["batches"], [good])

    def test_failed_write_preserves_history(self):
        batch = self.pilot()
        url = "/api/batches/" + batch["id"]
        edit = json.loads(json.dumps(batch))
        edit["variants"][0]["metrics"]["72"]["reach"] = 100
        with patch.object(Path, "replace", side_effect=OSError("disk full")):
            self.request(url, 500, "POST", edit)
        self.assertEqual(self.request("/api/batches")[0]["batches"], [batch])
        self.assertEqual(len(list((self.media / batch["id"]).iterdir())), 4)

    def test_edit_cannot_change_hooks_or_video_urls(self):
        original = self.pilot()
        payload = json.loads(json.dumps(original))
        payload["variants"][0].update(hook="no", url="https://example.org")
        result, _ = self.request("/api/batches/" + original["id"], 200, "POST", payload)
        self.assertEqual(result["batch"]["variants"], original["variants"])

    def test_concurrent_updates_preserve_winner_and_zero(self):
        batch = self.pilot()
        url = "/api/batches/" + batch["id"]
        variants = batch["variants"]
        variants[0].update(publishedAt="2026-12-17T13:30", link="https://example.org/reel")
        variants[0]["metrics"]["24"].update(views=0, retention=50.2, watchTime=1.75)
        payload = {"revision": batch["revision"], "variants": variants}

        def submit():
            with closing(HTTPConnection(self.host, timeout=5)) as conn:
                conn.request("POST", url, json.dumps(payload),
                             {"Origin": "http://" + self.host, "Content-Type": "application/json"})
                return conn.getresponse().status

        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(sorted(f.result() for f in [pool.submit(submit), pool.submit(submit)]),
                             [200, 409])
        saved = self.request("/api/batches")[0]["batches"][0]
        self.assertEqual(saved["revision"], batch["revision"] + 1)
        self.assertEqual(saved["variants"], variants)
        self.assertIsNone(saved["variants"][1]["metrics"]["72"]["views"])
        self.assertEqual(json.loads((self.media / batch["id"] / "batch.json").read_text()), saved)

    def test_reject_bad_metrics_and_links_without_partial_write(self):
        batch = self.pilot()
        url = "/api/batches/" + batch["id"]
        for field, value in [("views", -1), ("views", 1.2), ("reach", True), ("retention", 101),
                             ("watchTime", float("nan")), ("interactions", "4"),
                             ("publishedAt", "2026-02-30T18:00"), ("link", "javascript:alert(1)"),
                             ("link", "https:///"), ("link", "https://a b"), ("revision", True)]:
            payload = json.loads(json.dumps(batch))
            variant = payload["variants"][1]
            target = payload if field == "revision" else variant if field in variant else variant["metrics"]["48"]
            target[field] = value
            self.request(url, 400, "POST", payload)
        self.assertEqual(self.request("/api/batches")[0]["batches"], [batch])
