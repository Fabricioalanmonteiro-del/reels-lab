"""Run Reels Lab on the local machine."""
import json
import os
import re
import shutil
import subprocess
import textwrap
import threading
import uuid
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parent
MEDIA = ROOT / "renders"
MAX_BYTES = 300 * 1024 * 1024
PORT = 8765
ALLOWED_HOSTS = {f"127.0.0.1:{PORT}", f"localhost:{PORT}"}
RENDER_SLOT = threading.Semaphore(1)
SIZE = os.environ.get("REELS_LAB_SIZE", "1080x1920")
try:
    WIDTH, HEIGHT = (int(part) for part in SIZE.lower().split("x"))
    if WIDTH % 2 or HEIGHT % 2 or min(WIDTH, HEIGHT) < 2:
        raise ValueError
except ValueError:
    raise SystemExit("REELS_LAB_SIZE deve ter o formato 1080x1920 (números pares).")
SCALE = WIDTH / 720  # o texto do gancho foi desenhado para 720 px de largura
FONT_PATHS = (
    Path("/System/Library/Fonts/Supplemental/Arial Bold.ttf"),
    Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
)


def render(source, hooks, folder):
    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration:stream=codec_type",
         "-of", "json", str(source)],
        check=True, capture_output=True, text=True, timeout=20,
    )
    info = json.loads(probe.stdout)
    duration = float(info.get("format", {}).get("duration", 0))
    if not 0 < duration <= 180 or not any(
        stream["codec_type"] == "video" for stream in info.get("streams", [])
    ):
        raise ValueError("Escolha um vídeo de até 3 minutos.")

    font = next((path for path in FONT_PATHS if path.is_file()), None)
    font_option = ""
    if font:
        shutil.copyfile(font, folder / "font.ttf")
        font_option = "fontfile=font.ttf:"

    for index, hook in enumerate(hooks, 1):
        caption = folder / "hook.txt"
        caption.write_text(textwrap.fill(hook, width=22), encoding="utf-8")
        filters = (
            f"scale={WIDTH}:{HEIGHT}:force_original_aspect_ratio=decrease:force_divisible_by=2,"
            f"pad={WIDTH}:{HEIGHT}:(ow-iw)/2:(oh-ih)/2:color=black,setsar=1,"
            f"drawtext={font_option}textfile=hook.txt:expansion=none:"
            f"fontsize={round(44 * SCALE)}:line_spacing={round(8 * SCALE)}:fontcolor=white:"
            f"box=1:boxcolor=black@0.8:boxborderw={round(16 * SCALE)}:"
            f"x=(w-tw)/2:y={round(230 * SCALE)}:enable='lt(t,3)'"
        )
        subprocess.run(
            ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error",
             "-i", str(source), "-map", "0:v:0", "-map", "0:a:0?", "-vf", filters,
             "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-bf", "0",
             "-pix_fmt", "yuv420p", "-c:a", "aac", "-map_metadata", "-1",
             "-movflags", "+faststart", "-use_editlist", "0",
             f"gancho-{index}.mp4"],
            check=True, cwd=folder, capture_output=True, timeout=600,
        )
    caption.unlink()
    (folder / "font.ttf").unlink(missing_ok=True)


class LocalHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT), **kwargs)

    def host_allowed(self):
        return self.headers.get("Host") in ALLOWED_HOSTS

    def send_head(self):
        if not self.host_allowed():
            self.send_error(403)
            return
        if self.path == "/":
            self.path = "/index.html"
        if self.path not in ("/index.html", "/favicon.ico") and not re.fullmatch(
            r"/renders/[a-f0-9]{32}/gancho-[123]\.mp4", self.path
        ):
            self.send_error(404)
            return
        return super().send_head()

    def respond(self, status, payload):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        if self.path != "/render":
            self.send_error(404)
            return
        if not self.host_allowed() or self.headers.get("Origin") != f"http://{self.headers.get('Host')}":
            self.respond(403, {"error": "Abra o Reels Lab no navegador local."})
            return
        try:
            size = int(self.headers.get("Content-Length", 0))
            hooks = json.loads(unquote(self.headers.get("X-Reels-Hooks", "")))
            if not 0 < size <= MAX_BYTES:
                raise ValueError("Selecione um arquivo de até 300 MB.")
            if not isinstance(hooks, list) or len(hooks) != 3 or any(
                not isinstance(hook, str) or not 1 <= len(hook) <= 100
                or re.search(r"[\x00-\x1f\x7f]", hook) for hook in hooks
            ):
                raise ValueError("Preencha os três ganchos com até 100 caracteres cada.")
        except (ValueError, TypeError) as error:
            self.respond(400, {"error": str(error)})
            return

        if not RENDER_SLOT.acquire(blocking=False):
            self.respond(429, {"error": "Já existe uma geração em andamento. Aguarde terminar."})
            return
        folder = MEDIA / uuid.uuid4().hex
        source = folder / "source"
        try:
            folder.mkdir(parents=True)
            with source.open("wb") as stream:
                remaining = size
                while remaining:
                    chunk = self.rfile.read(min(remaining, 1024 * 1024))
                    if not chunk:
                        raise ValueError("O envio foi interrompido. Escolha o vídeo e tente de novo.")
                    stream.write(chunk)
                    remaining -= len(chunk)
            render(source, hooks, folder)
            source.unlink()
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            shutil.rmtree(folder, ignore_errors=True)
            message = str(error) if isinstance(error, ValueError) else (
                "O FFmpeg não conseguiu processar o vídeo. Tente um MP4 válido de até 3 minutos."
            )
            self.respond(422, {"error": message})
            return
        finally:
            RENDER_SLOT.release()
        self.respond(200, {
            "videos": [f"/renders/{folder.name}/gancho-{i}.mp4" for i in range(1, 4)]
        })


if __name__ == "__main__":
    if not all(shutil.which(tool) for tool in ("ffmpeg", "ffprobe")):
        raise SystemExit("Instale FFmpeg e ffprobe antes de iniciar.")
    with ThreadingHTTPServer(("127.0.0.1", PORT), LocalHandler) as server:
        print(f"Reels Lab aberto em http://127.0.0.1:{PORT}", flush=True)
        server.serve_forever()
