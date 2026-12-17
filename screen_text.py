"""Local OCR of sampled video frames, with optional macOS Vision scene hints."""
import json
import platform
import re
import shutil
import subprocess
import tempfile
import time
import unicodedata
from pathlib import Path

from renderer import LOCAL_VIDEO, _probe

# The program is constant; only paths to generated JPEGs reach its argv.
_VISION = """
ObjC.import('Vision');
function run(paths) {
    const lines = [], labels = [];
    for (const path of paths) {
        const url = $.NSURL.fileURLWithPath(path);
        const handler = $.VNImageRequestHandler.alloc.initWithURLOptions(url, $({}));
        const text = $.VNRecognizeTextRequest.alloc.init;
        text.recognitionLevel = 0;
        text.recognitionLanguages = $(['pt-BR', 'en-US']);
        text.usesLanguageCorrection = true;
        if (handler.performRequestsError($([text]), null)) {
            for (let i=0; i<text.results.count; i++) {
                const candidate = text.results.objectAtIndex(i).topCandidates(1).firstObject;
                if (candidate && candidate.confidence >= 0.5) lines.push(ObjC.unwrap(candidate.string));
            }
        }
        try {
            const scene = $.VNClassifyImageRequest.alloc.init;
            if (handler.performRequestsError($([scene]), null)) {
                for (let j=0; j<Math.min(scene.results.count, 10); j++) {
                    const item = scene.results.objectAtIndex(j);
                    if (item.confidence >= 0.85) labels.push([ObjC.unwrap(item.identifier), item.confidence]);
                }
            }
        } catch (_) {}
    }
    return JSON.stringify({lines, labels});
}
"""
# Deliberately allow only objects, settings, food and equipment.
_LABELS = {
    "food": "comida", "coffee": "café", "bread": "pão", "cake": "bolo",
    "fruit": "frutas", "vegetable": "legumes", "pizza": "pizza", "kitchen": "cozinha",
    "bicycle": "bicicleta", "guitar": "violão ou guitarra", "piano": "piano",
    "computer": "computador", "laptop": "notebook", "book": "livro",
    "beach": "praia", "mountain": "montanha", "forest": "floresta", "flower": "flor",
    "car": "carro", "train": "trem", "dog": "cachorro", "cat": "gato",
    "basketball": "basquete", "tennis": "tênis", "dumbbell": "halter",
}


def _engines():
    if platform.system() == "Darwin" and shutil.which("osascript"):
        yield "osascript"
    if shutil.which("tesseract"):
        yield "tesseract"


def available():
    return bool(shutil.which("ffmpeg") and shutil.which("ffprobe") and next(_engines(), None))


def _times(duration):
    points = [min(.4, duration / 4), min(2.3, duration * .12)]
    points.extend(duration * fraction for fraction in (.22, .38, .54, .7, .86, .96))
    result = []
    for point in sorted(points):
        if not result or point - result[-1] >= .45:
            result.append(point)
    return result


def _consolidate(lines):
    seen, result = set(), []
    for line in lines:
        line = " ".join(line.split())
        if re.fullmatch(r"[0-9]{2,} [0-9]{2}", line):
            continue  # OCR of editing counters, such as "1500 03".
        key = "".join(c for c in unicodedata.normalize("NFKD", line.casefold()) if c.isalnum())
        if len(key) >= 2 and key not in seen:
            result.append(line)
            seen.add(key)
    return "\n".join(result)[:1500].rstrip()


def _scenes(labels):
    scores = {}
    for label, score in labels:
        name = _LABELS.get(label.casefold())
        if name and score >= .85:
            scores[name] = max(score, scores.get(name, 0))
    return ", ".join(sorted(scores, key=scores.get, reverse=True)[:5])


def _run(command, deadline, maximum):
    timeout = min(maximum, deadline - time.monotonic())
    if timeout <= 0:
        raise TimeoutError
    return subprocess.run(command, check=True, stdin=subprocess.DEVNULL, capture_output=True,
                          timeout=timeout).stdout


def _tesseract(frames, deadline):
    langs = _run(["tesseract", "--list-langs"], deadline, 5).decode().splitlines()
    use = "+".join(lang for lang in ("por", "eng") if lang in langs)
    if not use:
        return []
    lines = []
    for frame in frames:
        try:
            output = _run(["tesseract", frame, "stdout", "-l", use, "--psm", "11"], deadline, 6)
            lines.extend(output.decode("utf-8", "replace").splitlines())
        except (subprocess.SubprocessError, OSError):
            if time.monotonic() >= deadline:
                break
    return lines


def analyze(source: Path) -> dict:
    result = {"text": "", "scenes": ""}
    try:
        source = Path(source).resolve(strict=True)
        if not source.is_file() or not available():
            return result
        deadline = time.monotonic() + 45
        video, _, duration = _probe(source)
        with tempfile.TemporaryDirectory(prefix="reels-ocr-") as temp:
            frames = []
            for timestamp in _times(duration):
                frame = Path(temp) / f"frame-{len(frames)}.jpg"
                command = ["ffmpeg", "-nostdin", "-v", "error", "-y", *LOCAL_VIDEO,
                           "-ss", f"{timestamp:.3f}", "-i", source, "-map", f"0:{video['index']}",
                           "-frames:v", "1", "-an", "-sn", "-vf",
                           "scale='min(1100,iw)':'min(1100,ih)':force_original_aspect_ratio=decrease",
                           "-q:v", "3", frame]
                try:
                    _run(command, deadline, 5)
                except subprocess.SubprocessError:
                    continue
                if frame.is_file() and frame.stat().st_size:
                    frames.append(frame)
            if not frames:
                return result
            for engine in _engines():
                try:
                    if engine == "osascript":
                        report = json.loads(_run([engine, "-l", "JavaScript", "-e", _VISION, *frames], deadline, 25))
                        result["text"] = _consolidate(report["lines"])
                        result["scenes"] = _scenes(report["labels"])
                    else:
                        result["text"] = _consolidate(_tesseract(frames, deadline))
                    if result["text"]:
                        break
                except (ValueError, OSError, subprocess.SubprocessError):
                    continue
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    return result


def extract(source: Path) -> str:
    return analyze(source)["text"]
