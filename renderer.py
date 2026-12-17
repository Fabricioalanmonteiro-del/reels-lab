"""Local, dependency-free portrait exports using FFmpeg and ffprobe."""
import json
import math
import os
from pathlib import Path
import subprocess
import tempfile

from lettering import (FFMPEG, caption, clean_hook, copy_font, normalize_style,
                       overlay_graph, preview_png)

PROFILES = {"high": ("fast", "18", "192k"), "standard": ("veryfast", "23", "128k")}
# Reject playlists, nested demuxers and network protocols even on extensionless uploads.
LOCAL_VIDEO = ["-protocol_whitelist", "file", "-format_whitelist", "mov,matroska,avi"]


def output_size():
    try:
        w, h = map(int, os.environ.get("REELS_LAB_SIZE", "1080x1920").lower().split("x"))
        if w % 2 or h % 2 or min(w, h) < 2:
            raise ValueError
        return w, h
    except ValueError:
        raise ValueError("REELS_LAB_SIZE deve usar números pares, como 1080x1920.") from None


def _webm_duration(source):
    """MediaRecorder can omit duration. Bound packet output and reject incomplete scans."""
    limit = 60000
    result = subprocess.run(
        ["ffprobe", "-v", "error", *LOCAL_VIDEO, "-read_intervals", f"%+#{limit + 1}",
         "-show_entries", "packet=pts_time,duration_time", "-of", "csv=p=0", source],
        capture_output=True, check=True, timeout=20,
    )
    rows = result.stdout.splitlines()
    if len(rows) > limit:
        raise ValueError("Too many packets")
    start, end = math.inf, -math.inf
    for row in rows:
        if not row:
            continue
        timestamp, length, *_ = row.split(b",")
        if timestamp == b"N/A":
            continue
        pts = float(timestamp)
        start = min(start, pts)
        end = max(end, pts + (0 if length == b"N/A" else float(length)))
    return round(end - start, 6)


def _probe(source):
    try:
        result = subprocess.run(
            ["ffprobe", "-v", "error", *LOCAL_VIDEO, "-show_streams",
             "-show_entries", "format=duration,format_name", "-of", "json", source],
            capture_output=True, check=True, timeout=20,
        )
        info = json.loads(result.stdout)
        streams = info["streams"]
        video = next(s for s in streams if s["codec_type"] == "video"
                     and not s.get("disposition", {}).get("attached_pic")
                     and s.get("width") and s.get("height"))
        container = info["format"]
        if ("webm" in container.get("format_name", "").split(",")
                and container.get("duration") in (None, "N/A")):
            duration = _webm_duration(source)
        else:
            duration = float(container["duration"])
        audio = next((s for s in streams if s["codec_type"] == "audio"), None)
    except (KeyError, StopIteration, ValueError, subprocess.SubprocessError):
        raise ValueError("Não foi possível ler o vídeo. Use MP4, MOV, WebM, MKV ou AVI.") from None
    if not 0 < duration <= 180:
        raise ValueError("Escolha um vídeo de até 3 minutos.")
    return video, audio, duration


def _framing(video, w, h):
    # FFmpeg autorotates before filtering. Size by display aspect, including non-square pixels.
    aspect = video["width"] / video["height"]
    sar = video.get("sample_aspect_ratio", "1:1")
    if ":" in sar:
        num, den = map(int, sar.split(":"))
        if num and den:
            aspect *= num / den
    rotation = next((s["rotation"] for s in video.get("side_data_list", []) if "rotation" in s),
                    video.get("tags", {}).get("rotate", 0))
    if round(float(rotation) / 90) % 2:
        aspect = 1 / aspect
    fw = max(2, round(min(w, h * aspect) / 2) * 2)
    fh = max(2, round(min(h, w / aspect) / 2) * 2)
    fit = f"scale={fw}:{fh}:flags=lanczos,setsar=1"
    start = f"[0:{video['index']}]"
    if video.get("color_transfer") in ("arib-std-b67", "smpte2084"):
        start += ("zscale=t=linear:npl=100,format=gbrpf32le,zscale=p=bt709,"
                  "tonemap=tonemap=mobius:desat=1,zscale=t=bt709:m=bt709:r=tv,format=yuv420p,")
    if (fw, fh) == (w, h):
        return f"{start}{fit}[base]"
    # Only the backdrop is cropped. Blur at reduced size to keep long clips affordable.
    bw, bh = max(16, w // 8 * 2), max(16, h // 8 * 2)
    return (f"{start}split[full][copy];[full]{fit}[front];"
            f"[copy]scale={bw}:{bh}:force_original_aspect_ratio=increase,"
            f"crop={bw}:{bh},setsar=1,gblur=sigma=14,eq=brightness=-0.14:saturation=0.75,"
            f"scale={w}:{h}[back];[back][front]overlay=(W-w)/2:(H-h)/2[base]")


def render(source: Path, hooks: list[str], folder: Path, quality="high",
           on_progress=None, style=None) -> dict:
    """Export one MP4 per hook and report the output profile. The caller owns the upload."""
    if quality not in PROFILES:
        raise ValueError("Escolha uma qualidade de exportação válida.")
    preset, crf, bitrate = PROFILES[quality]
    w, h = output_size()
    style = normalize_style(style)
    clean = [clean_hook(hook, n) for n, hook in enumerate(hooks, 1)]
    source = source.resolve()
    video, audio, duration = _probe(source)
    framing = _framing(video, w, h)
    with tempfile.TemporaryDirectory(dir=folder) as temp:
        work = Path(temp).resolve()
        copy_font(style, work)
        for i, hook in enumerate(clean, 1):
            if on_progress:
                on_progress(i)
            try:
                cw, ch = caption(hook, work, w, h, style)
                graph = f"{framing};{overlay_graph(cw, ch, style)}"
                sound = []
                if audio:
                    sound = ["-map", f"0:{audio['index']}", "-c:a", "aac", "-b:a", bitrate,
                             "-ar", "48000", "-ac", str(min(2, audio.get("channels") or 2))]
                subprocess.run(
                    [*FFMPEG, "-xerror", *LOCAL_VIDEO, "-i", source, "-framerate", "60", "-i", "hook.pam",
                     "-filter_complex", graph, "-map", "[out]", *sound,
                     "-c:v", "libx264", "-preset", preset, "-crf", crf, "-bf", "0", "-pix_fmt", "yuv420p",
                     "-map_metadata", "-1", "-map_chapters", "-1", "-movflags", "+faststart",
                     "-use_editlist", "0",
                     "-t", "180", "-abort_on", "empty_output_stream", f"gancho-{i}.mp4"],
                    cwd=work, check=True, capture_output=True, timeout=900,
                )
                (work / f"gancho-{i}.mp4").replace(folder / f"gancho-{i}.mp4")
            except subprocess.TimeoutExpired:
                raise ValueError("A exportação demorou demais. Tente a qualidade padrão.") from None
            except subprocess.CalledProcessError as exc:
                if b"No such filter" in exc.stderr or b"Unknown encoder" in exc.stderr:
                    raise ValueError("Instale FFmpeg com drawtext, libx264 e zscale para HDR.") from exc
                raise ValueError("O FFmpeg não conseguiu exportar o vídeo. Tente outro MP4.") from exc
    return dict(width=w, height=h, duration=duration, hasAudio=bool(audio), quality=quality)
