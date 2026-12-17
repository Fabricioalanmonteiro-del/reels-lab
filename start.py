"""Inicie o Reels Lab com python3 start.py."""
import http.client
import json
import os
import shutil
import signal
import subprocess
import sys
import time
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def tool_path():
    paths = [os.environ.get("PATH", ""), str(Path.home() / ".local/bin")]
    if os.name != "nt":
        paths.extend(["/opt/homebrew/bin", "/usr/local/bin", "/usr/bin"])
    return os.pathsep.join(path for path in paths if path)


def check_tools(path):
    for tool, checks in (
        ("ffprobe", [("-version", None)]),
        ("ffmpeg", [("-filters", "drawtext"), ("-encoders", "libx264")]),
    ):
        executable = shutil.which(tool, path=path)
        if not executable:
            raise RuntimeError(f"Não encontrei {tool}. Instale o FFmpeg completo com ffprobe e tente novamente.")
        for option, required in checks:
            try:
                result = subprocess.run(
                    [executable, "-hide_banner", option], check=True, capture_output=True,
                    text=True, errors="replace", timeout=10,
                )
            except (OSError, subprocess.SubprocessError) as error:
                raise RuntimeError(f"Não consegui executar {tool}. Confira a instalação do FFmpeg.") from error
            if required and not any(line.split()[1:2] == [required] for line in result.stdout.splitlines()):
                raise RuntimeError(f"O FFmpeg instalado precisa de suporte a {required}. Instale uma versão completa.")


def is_ready(port):
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=1)
    try:
        connection.request("GET", "/api/batches")
        response = connection.getresponse()
        if response.status != 200:
            return False
        payload = json.loads(response.read(8 * 1024 * 1024))
        return isinstance(payload, dict) and isinstance(payload.get("batches"), list)
    except (OSError, http.client.HTTPException, ValueError, RecursionError):
        return False
    finally:
        connection.close()


def open_app(port):
    url = f"http://127.0.0.1:{port}/"
    print(f"Abra o Reels Lab no navegador em {url}", flush=True)
    try:
        webbrowser.open(url)
    except (OSError, webbrowser.Error):
        pass  # O endereço acima também permite abrir o navegador manualmente.


def main():
    process = None
    try:
        if sys.version_info < (3, 9):
            raise RuntimeError("Instale o Python 3.9 ou mais recente para abrir o Reels Lab.")
        try:
            port = int(os.environ.get("REELS_LAB_PORT", "8765"))
            if not 1 <= port <= 65535:
                raise ValueError
        except ValueError:
            raise RuntimeError("Use uma porta de 1 a 65535 em REELS_LAB_PORT.")
        if is_ready(port):
            open_app(port)
            return 0
        path = tool_path()
        check_tools(path)
        process = subprocess.Popen(
            [sys.executable, str(ROOT / "app.py")], cwd=ROOT,
            env=dict(os.environ, PATH=path, REELS_LAB_PORT=str(port)),
            creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0,
        )
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            if process.poll() is not None:
                if is_ready(port):
                    open_app(port)
                    return 0
                raise RuntimeError(f"O servidor não iniciou. Confira se a porta {port} já está em uso.")
            if is_ready(port):
                break
            time.sleep(0.15)
        else:
            raise RuntimeError(f"O servidor não respondeu na porta {port}. Confira as mensagens acima.")
        print("Mantenha esta janela aberta. Para encerrar, pressione Ctrl+C.", flush=True)
        open_app(port)
        return process.wait()
    except KeyboardInterrupt:
        return 0
    except (OSError, RuntimeError) as error:
        print(f"Reels Lab: {error}", file=sys.stderr)
        return 1
    finally:
        if process is not None and process.poll() is None:
            if os.name == "nt":
                process.send_signal(signal.CTRL_BREAK_EVENT)
            else:
                process.terminate()
            try:
                process.wait(timeout=4)
            except subprocess.TimeoutExpired:
                print("Aguarde enquanto o Reels Lab termina de salvar os arquivos.", flush=True)
                process.wait()


def interrupt(signum, frame):
    raise KeyboardInterrupt


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, interrupt)
    if hasattr(signal, "SIGHUP"):
        signal.signal(signal.SIGHUP, interrupt)
    sys.exit(main())
