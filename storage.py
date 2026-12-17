"""Local batches. A complete batch.json marks three videos ready for playback."""
import json
import math
import os
import re
import shutil
import tempfile
import threading
import uuid
from renderer import normalize_style
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

DEFAULT_MEDIA = Path(__file__).resolve().parent / "renders"
MEDIA = Path(os.environ.get("REELS_LAB_DIR") or DEFAULT_MEDIA).expanduser().resolve()
BATCH_ID = r"[0-9a-f]{32}"
WINDOWS = ("24", "48", "72")
FIELDS = ("views", "reach", "retention", "watchTime", "interactions")
UPDATE_LOCK = threading.Lock()


class Conflict(Exception):
    """Another editor saved this batch first."""


def valid_text(value, limit=100):
    return (isinstance(value, str) and 0 < len(value) <= limit and bool(value.strip())
            and not re.search(r"[\x00-\x1f\x7f-\x9f\ud800-\udfff]", value))


def validate_input(name, hooks, quality):
    if not valid_text(name):
        raise ValueError("Dê um nome ao teste com até 100 caracteres.")
    if not isinstance(hooks, list) or len(hooks) != 3 or not all(valid_text(h) for h in hooks):
        raise ValueError("Preencha os três ganchos com até 100 caracteres cada.")
    if quality not in ("standard", "high"):
        raise ValueError("Selecione uma das duas opções de qualidade.")


def validate_variant(variant):
    if not isinstance(variant, dict):
        raise ValueError("Confira os dados das três versões.")
    date, link, metrics = (variant.get(key) for key in ("publishedAt", "link", "metrics"))
    if date != "":
        try:
            if not isinstance(date, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}", date):
                raise ValueError
            datetime.fromisoformat(date)
        except ValueError:
            raise ValueError("Confira a data e a hora da publicação.") from None
    if link != "":
        try:
            if not valid_text(link, 2048) or re.search(r"[\s\\]", link):
                raise ValueError
            parts = urlsplit(link)
            if (parts.scheme != "https" or not parts.hostname or parts.username is not None
                    or parts.port == 0):
                raise ValueError
        except ValueError:
            raise ValueError("Use um link válido que comece com https://.") from None
    if not isinstance(metrics, dict) or metrics.keys() != set(WINDOWS):
        raise ValueError("Confira as métricas de 24, 48 e 72 horas.")
    for row in metrics.values():
        if not isinstance(row, dict) or row.keys() != set(FIELDS):
            raise ValueError("Confira os campos das métricas.")
        for key, value in row.items():
            if value is None:
                continue
            if type(value) not in (int, float) or not 0 <= value <= 2**53 - 1 or not math.isfinite(value):
                raise ValueError("Use números não negativos ou deixe os campos vazios.")
            if key == "retention" and value > 100:
                raise ValueError("A retenção deve ficar entre 0 e 100%.")
            if key in ("views", "reach", "interactions") and int(value) != value:
                raise ValueError("Use números inteiros para visualizações, alcance e interações.")
    return {"publishedAt": date, "link": link, "metrics": metrics}


def _validate_record(folder, batch):
    """A broken record should not make unrelated tests unusable in the UI."""
    invalid = "O arquivo deste teste está incompleto."
    if not isinstance(batch, dict) or batch.get("id") != folder.name:
        raise ValueError(invalid)
    for field in ("width", "height", "revision"):
        if type(batch.get(field)) is not int or batch[field] <= 0:
            raise ValueError(invalid)
    if (type(batch.get("hasAudio")) is not bool or type(batch.get("duration")) not in (int, float)
            or not 0 < batch["duration"] <= 180 or not valid_text(batch.get("createdAt"))):
        raise ValueError(invalid)
    datetime.fromisoformat(batch["createdAt"].replace("Z", "+00:00"))
    if "style" in batch:
        batch["style"] = normalize_style(batch["style"])
    variants = batch.get("variants")
    if not isinstance(variants, list) or len(variants) != 3:
        raise ValueError(invalid)
    for i, variant in enumerate(variants, 1):
        validate_variant(variant)
        if variant.get("url") != f"/renders/{folder.name}/gancho-{i}.mp4":
            raise ValueError(invalid)
    validate_input(batch.get("name"), [v.get("hook") for v in variants], batch.get("quality"))


def _save(folder, batch):
    _validate_record(folder, batch)
    data = json.dumps(batch, ensure_ascii=False, allow_nan=False, indent=2)
    stream = tempfile.NamedTemporaryFile(dir=folder, delete=False)
    temp = Path(stream.name)
    try:
        with stream:
            stream.write(data.encode("utf-8"))
            stream.flush()
            os.fsync(stream.fileno())
        temp.replace(folder / "batch.json")
    finally:
        temp.unlink(missing_ok=True)


def create_batch(folder, hooks, name, metadata):
    variants = []
    for index, hook in enumerate(hooks, 1):
        path = folder / f"gancho-{index}.mp4"
        if path.is_symlink() or not path.is_file() or not path.stat().st_size:
            raise ValueError("Não foi possível gerar os três vídeos do teste.")
        variants.append({
            "hook": hook, "url": f"/renders/{folder.name}/{path.name}",
            "publishedAt": "", "link": "",
            "metrics": {window: dict.fromkeys(FIELDS) for window in WINDOWS},
        })
    batch = {
        "id": folder.name, "name": name.strip(), "revision": 1,
        "createdAt": datetime.now(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z"),
        "variants": variants,
        **{key: metadata[key] for key in ("width", "height", "duration", "hasAudio", "quality")},
    }
    if "style" in metadata:
        batch["style"] = normalize_style(metadata["style"])
    _save(folder, batch)
    return batch


def import_batch(paths, hooks, name, metadata, media=None):
    """Copy three finished MP4s in hook order, preserving the original files."""
    if len(paths) != 3:
        raise ValueError("Escolha exatamente três arquivos MP4.")
    folder = (Path(media) if media is not None else MEDIA) / uuid.uuid4().hex
    folder.mkdir(parents=True, mode=0o700)
    try:
        for i, path in enumerate(paths, 1):
            shutil.copyfile(path, folder / f"gancho-{i}.mp4")
        return create_batch(folder, hooks, name, metadata)
    except Exception:
        shutil.rmtree(folder, ignore_errors=True)
        raise


def get_batch(folder):
    path = folder / "batch.json"
    if not re.fullmatch(BATCH_ID, folder.name) or folder.is_symlink() or path.is_symlink():
        raise FileNotFoundError
    batch = json.loads(path.read_text(encoding="utf-8"))
    _validate_record(folder, batch)
    return batch


def list_batches(media):
    batches = []
    for path in media.glob("*/batch.json"):
        try:
            batches.append(get_batch(path.parent))
        except (OSError, ValueError, RecursionError):
            continue  # A damaged record must not hide the rest of the history.
    return sorted(batches, key=lambda batch: batch["createdAt"], reverse=True)


def update_batch(folder, payload):
    if not isinstance(payload, dict) or type(payload.get("revision")) is not int:
        raise ValueError("Recarregue o teste e tente novamente.")
    variants = payload.get("variants")
    if not isinstance(variants, list) or len(variants) != 3:
        raise ValueError("Envie os dados das três versões.")
    changes = [validate_variant(v) for v in variants]
    with UPDATE_LOCK:
        batch = get_batch(folder)
        if payload["revision"] != batch["revision"]:
            raise Conflict("O teste foi alterado em outra janela. Recarregue antes de salvar.")
        for variant, fields in zip(batch["variants"], changes):
            variant.update(fields)  # Hooks and video URLs are immutable.
        batch["revision"] += 1
        _save(folder, batch)
        return batch
