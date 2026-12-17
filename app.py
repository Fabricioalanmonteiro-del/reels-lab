"""Reels Lab HTTP server. Only local clients can access batches or upload media."""
import json
import os
import re
import shutil
import signal
import socket
import tempfile
import threading
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote
from weakref import WeakSet

import storage
import renderer
import screen_text
import hook_ai
from renderer import render
from storage import BATCH_ID, MEDIA

ROOT = Path(__file__).resolve().parent
STATIC = {"/index.html": "text/html; charset=utf-8", "/style.css": "text/css; charset=utf-8",
          "/studio.js": "text/javascript; charset=utf-8", "/studio.css": "text/css; charset=utf-8",
          "/dashboard.js": "text/javascript; charset=utf-8", "/logo.svg": "image/svg+xml"}
MAX_BYTES = 300 * 1024 * 1024
# Keep model inference and Full HD encoding apart on machines with shared memory.
PROCESSING_SLOT = threading.Semaphore(1)
BUSY_MESSAGE = "Uma análise ou exportação está em andamento. Aguarde terminar."
PREVIEW_SLOTS = threading.Semaphore(2)
JOB_LOCK = threading.Lock()
JOBS = {}  # Only active work and recent failures. Completed jobs live on disk.


def analyze_video(source, context):
    """Keep transcripts in the response only, never in the saved batch."""
    screen = {"text": "", "scenes": ""}
    if source:
        renderer._probe(source)
        screen = screen_text.analyze(source)
    visual = screen["text"]
    if screen["scenes"]:
        visual += "\nObjetos ou cenários prováveis, sem certeza: " + screen["scenes"]
    result = hook_ai.suggest(source, visual_text=visual.strip(), context=context)
    if "screen" in result["sources"] and not screen["text"]:
        result["sources"].remove("screen")
    if screen["scenes"]:
        result["sources"].append("scenes")
    return dict(result, screen=screen["text"], scenes=screen["scenes"])


def run_job(folder, hooks, name, quality, style=None):
    def progress(current):
        with JOB_LOCK:
            JOBS[folder.name] = {"status": "rendering", "current": current}

    source = folder / "source"
    failure = None
    try:
        options = {} if style is None else {"style": style}
        metadata = render(source, hooks, folder, quality=quality, on_progress=progress, **options)
        if style is not None:
            metadata["style"] = style
        source.unlink()
        storage.create_batch(folder, hooks, name, metadata)
    except Exception as error:
        shutil.rmtree(folder, ignore_errors=True)
        failure = str(error) if isinstance(error, ValueError) else (
            "Não foi possível processar o vídeo. Confira o espaço em disco e tente um MP4 de até 3 minutos."
        )
    finally:
        with JOB_LOCK:
            JOBS.pop(folder.name, None)
            if failure is not None:
                JOBS[folder.name] = {"status": "error", "error": failure}
                if len(JOBS) > 50:
                    JOBS.pop(next(iter(JOBS)))
            PROCESSING_SLOT.release()


def byte_range(header, size):
    """Parse a single closed, open-ended or suffix Range, inclusive at both ends."""
    match = re.fullmatch(r"bytes=([0-9]{0,20})-([0-9]{0,20})", header)
    if not match or not any(match.groups()):
        raise ValueError
    first, last = match.groups()
    if not first:
        start, end = max(0, size - int(last)), size - 1
    else:
        start, end = int(first), min(int(last), size - 1) if last else size - 1
    if start > end:
        raise ValueError
    return start, end


def parse_json(data):
    try:
        return json.loads(data)
    except (ValueError, RecursionError):
        raise ValueError("Os dados enviados são inválidos. Confira os campos e tente novamente.") from None


class LocalHandler(BaseHTTPRequestHandler):
    timeout = 60

    def allowed(self):
        host = self.headers.get("Host")
        port = self.server.server_port
        if host not in (f"localhost:{port}", f"127.0.0.1:{port}"):
            return False
        origin = self.headers.get("Origin")
        if origin is not None or self.command == "POST":
            return origin == f"http://{host}"
        if self.path.partition("?")[0] in ("/", "/index.html"):
            return True  # A link from another site may open the public dashboard shell.
        return self.headers.get("Sec-Fetch-Site") not in ("cross-site", "same-site")

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'self'; media-src 'self' blob:; img-src 'self' blob:; "
                         "style-src 'self' 'unsafe-inline'; object-src 'none'; base-uri 'none'; "
                         "frame-ancestors 'none'")
        super().end_headers()

    def respond(self, status, payload):
        body = json.dumps(payload, ensure_ascii=False, allow_nan=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def serve_file(self, path, mime):
        if path.is_symlink() or not path.is_file():
            raise FileNotFoundError
        with path.open("rb") as stream:
            size = os.fstat(stream.fileno()).st_size
            start, end = 0, size - 1
            partial = mime == "video/mp4" and "Range" in self.headers
            if partial:
                try:
                    start, end = byte_range(self.headers["Range"], size)
                except ValueError:
                    self.send_response(416)
                    self.send_header("Content-Range", f"bytes */{size}")
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
            remaining = end - start + 1
            self.send_response(206 if partial else 200)
            if mime == "video/mp4":
                self.send_header("Accept-Ranges", "bytes")
            if partial:
                self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(remaining))
            self.end_headers()
            if self.command == "HEAD":
                return
            stream.seek(start)
            while remaining:
                chunk = stream.read(min(remaining, 1024 * 1024))
                if not chunk:
                    break
                self.wfile.write(chunk)
                remaining -= len(chunk)

    def read_route(self, path):
        if path == "/":
            path = "/index.html"
        if path in STATIC:
            return self.serve_file(ROOT / path[1:], STATIC[path])
        if path == "/api/batches":
            return self.respond(200, {"batches": storage.list_batches(MEDIA)})
        if path == "/api/ai":
            return self.respond(200, dict(hook_ai.status(), screen=screen_text.available()))
        job = re.fullmatch(rf"/api/jobs/({BATCH_ID})", path)
        if job:
            job_id = job.group(1)
            with JOB_LOCK:
                state = JOBS.get(job_id)
            if state is None:
                state = {"status": "ready", "batch": storage.get_batch(MEDIA / job_id)}
            return self.respond(200, state)
        video = re.fullmatch(rf"/renders/({BATCH_ID})/(gancho-[123]\.mp4)", path)
        if video:
            folder = MEDIA / video.group(1)
            storage.get_batch(folder)  # Reject unfinished jobs and symlinked folders.
            return self.serve_file(folder / video.group(2), "video/mp4")
        raise FileNotFoundError

    def body_size(self, limit):
        lengths = self.headers.get_all("Content-Length", [])
        if ("Transfer-Encoding" in self.headers or len(lengths) != 1
                or not re.fullmatch(r"[0-9]{1,12}", lengths[0]) or not 0 < int(lengths[0]) <= limit):
            raise ValueError("Selecione um arquivo de até 300 MB." if limit == MAX_BYTES
                             else "Envie os dados do teste em até 64 KB.")
        return int(lengths[0])

    def receive_file(self, path, size):
        with path.open("xb") as stream:
            while size:
                chunk = self.rfile.read(min(size, 1024 * 1024))
                if not chunk:
                    raise ValueError("O envio foi interrompido. Selecione o vídeo novamente.")
                stream.write(chunk)
                size -= len(chunk)

    def json_object(self):
        size = self.body_size(64 * 1024)
        body = self.rfile.read(size)
        if len(body) != size:
            raise ValueError("O envio foi interrompido. Tente novamente.")
        data = parse_json(body)
        if not isinstance(data, dict):
            raise ValueError("Envie os campos do formulário.")
        return data

    def suggestions(self):
        manual = self.headers.get_content_type() == "application/json"
        context = (self.json_object().get("context") if manual else
                   unquote(self.headers.get("X-Reels-Context", "")))
        if not isinstance(context, str) or len(context) > 800 or (manual and not context.strip()):
            raise ValueError("Escolha um vídeo ou escreva um resumo de até 800 caracteres.")
        context = " ".join(context.split())
        if context and not storage.valid_text(context, 800):
            raise ValueError("Confira o texto do resumo.")
        size = 0 if manual else self.body_size(MAX_BYTES)
        if not PROCESSING_SLOT.acquire(blocking=False):
            return self.respond(429, {"error": BUSY_MESSAGE})
        try:
            with tempfile.TemporaryDirectory(prefix="reels-analysis-") as temp:
                source = None
                if size:
                    source = Path(temp) / "source"
                    self.receive_file(source, size)
                result = analyze_video(source, context)
        finally:
            PROCESSING_SLOT.release()
        self.respond(200, result)

    def preview(self):
        payload = self.json_object()
        hook = payload.get("hook")
        if not storage.valid_text(hook):
            raise ValueError("Preencha o gancho com até 100 caracteres.")
        style = renderer.normalize_style(payload.get("style"))
        if not PREVIEW_SLOTS.acquire(timeout=3):
            return self.respond(429, {"error": "Aguarde a prévia atual e tente novamente."})
        try:
            image = renderer.preview_png(hook, style)
        finally:
            PREVIEW_SLOTS.release()
        self.send_response(200)
        self.send_header("Content-Type", "image/png")
        self.send_header("Content-Length", str(len(image)))
        self.end_headers()
        self.wfile.write(image)

    def upload(self):
        size = self.body_size(MAX_BYTES)
        hooks = parse_json(unquote(self.headers.get("X-Reels-Hooks", "")))
        name = unquote(self.headers.get("X-Reels-Name", "Novo teste"))
        quality = self.headers.get("X-Reels-Quality", "high")
        storage.validate_input(name, hooks, quality)
        raw_style = self.headers.get("X-Reels-Style")
        style = renderer.normalize_style(parse_json(unquote(raw_style))) if raw_style is not None else None
        if not PROCESSING_SLOT.acquire(blocking=False):
            return self.respond(429, {"error": BUSY_MESSAGE})
        folder = MEDIA / uuid.uuid4().hex
        created = False
        try:
            folder.mkdir(parents=True, mode=0o700)
            created = True
            self.receive_file(folder / "source", size)
            with JOB_LOCK:
                JOBS[folder.name] = {"status": "rendering", "current": 1}
            threading.Thread(target=run_job, args=(folder, hooks, name, quality, style), daemon=False).start()
        except Exception:
            with JOB_LOCK:
                JOBS.pop(folder.name, None)
            if created:
                shutil.rmtree(folder, ignore_errors=True)
            PROCESSING_SLOT.release()
            raise
        self.respond(202, {"id": folder.name})

    def write_route(self, path):
        if path == "/render":
            return self.upload()
        if path == "/api/suggest":
            return self.suggestions()
        if path == "/api/preview":
            return self.preview()
        edit = re.fullmatch(rf"/api/batches/({BATCH_ID})", path)
        if not edit:
            raise FileNotFoundError
        if self.headers.get_content_type() != "application/json":
            return self.respond(415, {"error": "Envie as métricas em JSON."})
        payload = self.json_object()
        batch = storage.update_batch(MEDIA / edit.group(1), payload)
        self.respond(200, {"batch": batch})

    def dispatch(self):
        if not self.allowed():
            return self.respond(403, {"error": "Abra o Reels Lab no navegador local."})
        path = self.path.partition("?")[0]
        try:
            if self.command == "POST":
                return self.write_route(path)
            return self.read_route(path)
        except (BrokenPipeError, ConnectionResetError):
            return  # Browser stopped downloading, e.g. after seeking in a video.
        except FileNotFoundError:
            self.respond(404, {"error": "Arquivo ou teste não encontrado."})
        except storage.Conflict as error:
            self.respond(409, {"error": str(error)})
        except ValueError as error:
            self.respond(400, {"error": str(error)})
        except (OSError, RuntimeError):
            self.respond(500, {"error": "Falha ao acessar os arquivos do teste. Confira o espaço e as permissões."})

    do_HEAD = do_GET = do_POST = dispatch


class LocalServer(ThreadingHTTPServer):
    # Join request handlers before returning, including incomplete uploads.
    daemon_threads = False

    def __init__(self, *args):
        self.clients = WeakSet()
        super().__init__(*args)

    def get_request(self):
        client, address = super().get_request()
        self.clients.add(client)
        return client, address

    def server_close(self):
        # Unblock pending reads. Each handler cleans up only its own upload.
        for client in list(self.clients):
            try:
                client.shutdown(socket.SHUT_RD)
            except OSError:
                pass  # Already closed by the handler.
        super().server_close()
        if not PROCESSING_SLOT.acquire(blocking=False):
            print("Aguarde a conclusão do processamento antes de fechar esta janela.", flush=True)
            PROCESSING_SLOT.acquire()
        PROCESSING_SLOT.release()


def main():
    if not all(shutil.which(tool) for tool in ("ffmpeg", "ffprobe")):
        raise SystemExit("Instale FFmpeg e ffprobe antes de iniciar.")
    try:
        port = int(os.environ.get("REELS_LAB_PORT", "8765"))
        if not 1 <= port <= 65535:
            raise ValueError
    except ValueError:
        raise SystemExit("Use uma porta de 1 a 65535 em REELS_LAB_PORT.")
    stopping = False

    def stop(signum, frame):
        nonlocal stopping
        stopping = True

    for name in ("SIGINT", "SIGTERM", "SIGHUP", "SIGBREAK"):
        if hasattr(signal, name):
            signal.signal(getattr(signal, name), stop)
    with LocalServer(("127.0.0.1", port), LocalHandler) as server:
        server.timeout = 0.25
        print(f"Reels Lab aberto em http://127.0.0.1:{port}", flush=True)
        while not stopping:
            server.handle_request()


if __name__ == "__main__":
    main()
