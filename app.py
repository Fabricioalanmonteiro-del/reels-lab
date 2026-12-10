"""Run Reels Lab on the local machine."""
import json
import re
import shutil
import subprocess
import textwrap
import uuid
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parent
MEDIA = ROOT / "renders"
MAX_BYTES = 300 * 1024 * 1024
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
            "scale=720:1280:force_original_aspect_ratio=decrease:force_divisible_by=2,"
            "pad=720:1280:(ow-iw)/2:(oh-ih)/2:color=black,setsar=1,"
            f"drawtext={font_option}textfile=hook.txt:expansion=none:"
            "fontsize=44:line_spacing=8:fontcolor=white:box=1:boxcolor=black@0.8:"
            "boxborderw=16:x=(w-tw)/2:y=230:enable='lt(t,3)'"
        )
        subprocess.run(
            ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error",
             "-i", str(source), "-map", "0:v:0", "-map", "0:a:0?", "-vf", filters,
             "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
             "-pix_fmt", "yuv420p", "-c:a", "aac", "-movflags", "+faststart",
             f"gancho-{index}.mp4"],
            check=True, cwd=folder, capture_output=True, timeout=600,
        )
    caption.unlink()
    (folder / "font.ttf").unlink(missing_ok=True)


class LocalHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT), **kwargs)

    def do_GET(self):
        if self.path == "/":
            self.path = "/index.html"
        if self.path not in ("/index.html", "/favicon.ico") and not re.fullmatch(
            r"/renders/[a-f0-9]{32}/gancho-[123]\.mp4", self.path
        ):
            self.send_error(404)
            return
        super().do_GET()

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
        if self.headers.get("Origin") != f"http://{self.headers.get('Host')}":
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

        folder = MEDIA / uuid.uuid4().hex
        folder.mkdir(parents=True)
        source = folder / "source"
        try:
            with source.open("wb") as stream:
                remaining = size
                while remaining:
                    chunk = self.rfile.read(min(remaining, 1024 * 1024))
                    if not chunk:
                        raise ValueError("O envio foi interrompido. Escolha o vídeo e tente de novo.")
                    stream.write(chunk)
                    remaining -= len(chunk)
            render(source, hooks, folder)
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            shutil.rmtree(folder, ignore_errors=True)
            message = str(error) if isinstance(error, ValueError) else (
                "O FFmpeg não conseguiu processar o vídeo. Tente um MP4 válido de até 3 minutos."
            )
            self.respond(422, {"error": message})
            return
        source.unlink()
        self.respond(200, {
            "videos": [f"/renders/{folder.name}/gancho-{i}.mp4" for i in range(1, 4)]
        })


if __name__ == "__main__":
    if not all(shutil.which(tool) for tool in ("ffmpeg", "ffprobe")):
        raise SystemExit("Instale FFmpeg e ffprobe antes de iniciar.")
    with ThreadingHTTPServer(("127.0.0.1", 8765), LocalHandler) as server:
        print("Reels Lab aberto em http://127.0.0.1:8765", flush=True)
        server.serve_forever()
