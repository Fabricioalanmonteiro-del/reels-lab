"""One transparent hook card for both the live preview and the MP4."""
import math
import re
import shutil
import subprocess
import tempfile
import textwrap
import unicodedata
from functools import lru_cache
from pathlib import Path

FFMPEG = ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error"]
DEFAULTS = {
    "font": "sans", "color": "#FFFFFF", "background": "#12121B", "accent": "#B6FF56",
    "layout": "classic", "animation": "none", "position": "top", "size": "m",
}
OPTIONS = {
    "font": ("sans", "serif", "mono", "impact"),
    "layout": ("classic", "editorial", "marker", "minimal"),
    "animation": ("none", "fade", "rise", "pop"),
    "position": ("top", "middle", "bottom"),
    "size": ("s", "m", "l"),
}
FONT_DIRS = (
    Path("/System/Library/Fonts/Supplemental"), Path("C:/Windows/Fonts"),
    Path("/usr/share/fonts/truetype/dejavu"), Path("/usr/share/fonts/truetype/liberation2"),
    Path("/usr/share/fonts/truetype/liberation"), Path("/usr/share/fonts/dejavu"),
)
FONT_FILES = {
    "sans": ("Arial Bold.ttf", "arialbd.ttf", "DejaVuSans-Bold.ttf", "LiberationSans-Bold.ttf"),
    "serif": ("Georgia Bold.ttf", "georgiab.ttf", "DejaVuSerif-Bold.ttf", "LiberationSerif-Bold.ttf"),
    "mono": ("Courier New Bold.ttf", "courbd.ttf", "DejaVuSansMono-Bold.ttf", "LiberationMono-Bold.ttf"),
    "impact": ("Impact.ttf", "impact.ttf", "DejaVuSansCondensed-Bold.ttf", "LiberationSansNarrow-Bold.ttf",
               "DejaVuSans-Bold.ttf", "LiberationSans-Bold.ttf"),
}


def normalize_style(style=None):
    if style is None:
        return DEFAULTS.copy()
    if not isinstance(style, dict) or style.keys() - DEFAULTS.keys():
        raise ValueError("Estilo de gancho inválido.")
    result = DEFAULTS.copy()
    for key, value in style.items():
        if key in OPTIONS:
            if value not in OPTIONS[key]:
                raise ValueError("Escolha uma das opções de estilo disponíveis.")
        elif not isinstance(value, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", value):
            raise ValueError("Use uma cor hexadecimal com seis dígitos, como #FFFFFF.")
        else:
            value = value.upper()
        result[key] = value
    return result


def _font_path(face):
    for filename in FONT_FILES[face]:
        for folder in FONT_DIRS:
            if (folder / filename).is_file():
                return folder / filename
    raise ValueError("Fonte indisponível. Selecione outra família ou instale as fontes DejaVu.")


def copy_font(style, work):
    shutil.copyfile(_font_path(style["font"]), work / "font.ttf")


def clean_hook(hook, number):
    if not isinstance(hook, str) or len(hook) > 100:
        raise ValueError(f"Preencha o gancho {number} com até 100 caracteres.")
    text = " ".join(unicodedata.normalize("NFC", hook).split())
    if not text:
        raise ValueError(f"Preencha o gancho {number} com até 100 caracteres.")
    for char in text:
        if not (" " <= char <= "~" or "¡" <= char <= "ÿ" or char in "–—‘’“”…•€™→←"):
            raise ValueError(f"O gancho {number} contém um caractere incompatível. "
                             "Remova emojis e símbolos especiais.")
    return text


def _lines(text, size):
    # Balance short last lines before measuring the actual rasterized text.
    limit = {"s": 23, "m": 20, "l": 16}[size]
    lines = textwrap.wrap(text, width=limit, break_on_hyphens=False)
    longest_word = max(map(len, text.split()))
    for width in range(limit - 1, longest_word - 1, -1):
        candidate = textwrap.wrap(text, width=width, break_on_hyphens=False)
        if len(candidate) > len(lines):
            break
        lines = candidate
    return lines


def _mask(text, work, style):
    """Measure real glyphs on a wide canvas. No guesswork for accents or wide letters."""
    lines = _lines(text, style["size"])
    stride, leading, margin = 3072, 120, 24
    layout = style["layout"]
    filters = []
    x = "32" if layout == "editorial" else "(w-tw)/2"
    outline = {"minimal": 6, "marker": 3}.get(layout, 0)
    for i, line in enumerate(lines):
        (work / f"line{i}.txt").write_text(line, encoding="utf-8")
        filters.append(
            f"drawtext=fontfile=font.ttf:textfile=line{i}.txt:expansion=none:"
            f"fontsize=96:fontcolor=white:x={x}:y={i*leading + margin + 92}-ascent:"
            f"borderw={outline}:bordercolor=0x808080"
        )
    height = leading * len(lines) + 2 * margin
    canvas = f"color=black:s={stride}x{height},format=rgb24"
    # Minimal Linux font packs sometimes contain no condensed face at all.
    if style["font"] == "impact" and _font_path("impact").name in FONT_FILES["sans"]:
        stride = stride * 3 // 4
        filters.append(f"scale={stride}:{height}:flags=lanczos")
    mask = subprocess.run(
        [*FFMPEG, "-f", "lavfi", "-i", canvas,
         "-vf", ",".join(filters), "-frames:v", "1", "-pix_fmt", "gray", "-f", "rawvideo", "-"],
        check=True, cwd=work, capture_output=True, timeout=20,
    ).stdout
    rows = [mask[i:i+stride] for i in range(0, len(mask), stride)]
    visible = [i for i, row in enumerate(rows) if row.strip(b"\0")]
    if not visible:
        raise ValueError("O texto do gancho não está visível. Use letras ou números.")
    top = visible[0]
    bottom = visible[-1] + 1
    left = min(len(row) - len(row.lstrip(b"\0")) for row in rows)
    right = max(len(row.rstrip(b"\0")) for row in rows)
    stripes = {}
    if layout == "marker":
        for i in range(len(lines)):
            baseline = i * leading + margin + 92
            band = rows[baseline-92:baseline+20]
            start = min(len(r) - len(r.lstrip(b"\0")) for r in band) - left
            end = max(len(r.rstrip(b"\0")) for r in band) - left
            if start >= end:
                continue
            for y in range(baseline-23, baseline+13):
                slant = (baseline - y) // 5
                stripes[y-top] = (start - 11 + slant, end + 11 + slant)
    return [r[left:right] for r in rows[top:bottom]], stripes


@lru_cache(maxsize=96)
def _palette(layout, ink, background, fill):
    """Map an antialiased mask to RGBA. Outlined styles encode the stroke as half-gray."""
    channels = [bytearray() for _ in range(4)]
    for value in range(256):
        if layout in ("minimal", "marker"):
            if value <= 128:
                start, end, mix = fill, background, value / 128
            else:
                start, end, mix = background, ink, (value - 128) / 127
        else:
            start, end, mix = fill, ink, value / 255
        for index, channel in enumerate(channels):
            channel.append(round(start[index] + mix * (end[index] - start[index])))
    return tuple(bytes(channel) for channel in channels)


def caption(text, work, w, h, style):
    """Build a lossless RGBA card once. Its aspect ratio is shared by both outputs."""
    rows, stripes = _mask(text, work, style)
    layout = style["layout"]
    ink, background, accent = (bytes.fromhex(style[k][1:]) + b"\xff"
                               for k in ("color", "background", "accent"))
    pad = 40
    radius = {"classic": 32, "editorial": 6, "marker": 14, "minimal": 0}[layout]
    width, height = len(rows[0]) + 2 * pad, len(rows) + 2 * pad
    pixels = bytearray(width * height * 4)
    fill = background[:3] + (b"\0" if layout == "minimal" else b"\xdf")
    palette = _palette(layout, ink, background, fill)
    marked = _palette(layout, ink, background, accent)
    for y in range(height):
        dy = max(0, radius - min(y, height - 1 - y))
        inset = radius - round(math.sqrt(radius ** 2 - dy ** 2))
        row = bytearray(fill * width)
        if inset:
            row[:4*inset] = row[-4*inset:] = b"\0" * (4 * inset)
        if layout == "editorial":
            row[4*inset:4*18] = accent * (18 - inset)
        if y - pad in stripes:
            x1, x2 = stripes[y - pad]
            row[4*(pad+x1):4*(pad+x2)] = accent * (x2 - x1)
        if pad <= y < height - pad:
            mask = rows[y - pad]
            for channel, lut in enumerate(palette):
                colors = mask.translate(lut)
                if y - pad in stripes:
                    a, b = max(0, x1), min(len(mask), x2)
                    colors = colors[:a] + mask[a:b].translate(marked[channel]) + colors[b:]
                row[4*pad+channel:4*(width-pad)+channel:4] = colors
        pixels[y*width*4:(y+1)*width*4] = row
    header = f"P7\nWIDTH {width}\nHEIGHT {height}\nDEPTH 4\nMAXVAL 255\nTUPLTYPE RGB_ALPHA\nENDHDR\n"
    (work / "hook.pam").write_bytes(header.encode("ascii") + pixels)
    font_scale = {"s": .78, "m": 1, "l": 1.28}[style["size"]]
    scale = min(font_scale * w / 1440, w * .82 / width, h * .30 / height)
    return max(2, round(width * scale / 2) * 2), max(2, round(height * scale / 2) * 2)


def _position(style, frame_height, card_height):
    return {"top": f"{frame_height}*0.16", "middle": f"({frame_height}-{card_height})/2",
            "bottom": f"{frame_height}*0.75-{card_height}"}[style["position"]]


def preview_png(hook: str, style=None) -> bytes:
    """Return a full-frame transparent PNG at the settled point of the animation."""
    style = normalize_style(style)
    text = clean_hook(hook, 1)
    with tempfile.TemporaryDirectory() as temp:
        work = Path(temp)
        copy_font(style, work)
        try:
            cw, ch = caption(text, work, 540, 960, style)
            y = _position(style, "oh", "ih")
            filters = (f"scale={cw}:{ch}:flags=lanczos,format=rgba,setsar=1,"
                       f"pad=540:960:(ow-iw)/2:{y}:color=black@0")
            return subprocess.run(
                [*FFMPEG, "-i", "hook.pam", "-vf", filters, "-frames:v", "1",
                 "-c:v", "png", "-f", "image2pipe", "-"], cwd=work,
                capture_output=True, check=True, timeout=20,
            ).stdout
        except subprocess.SubprocessError as exc:
            raise ValueError("Não foi possível gerar a prévia. Verifique o FFmpeg e a fonte.") from exc


def overlay_graph(cw, ch, style):
    """Animate only the three-second card. Main video frame rate and timestamps stay intact."""
    motion = style["animation"]
    y = _position(style, "H", "h")
    # Static-size cards are resampled once, ahead of the animation's frame loop.
    filters = [] if motion == "pop" else [f"scale={cw}:{ch}:flags=lanczos"]
    if motion != "none":
        filters.extend(["loop=loop=179:size=1:start=0", "settb=1/60", "setpts=N",
                        "format=rgba", "fade=in:st=0:d=0.28:alpha=1",
                        "fade=out:st=2.8:d=0.2:alpha=1"])
    if motion == "rise":
        y += "+H*0.04*pow(max(1-t/0.35,0),3)"
    if motion == "pop":
        # Ease out to a slight overshoot, then settle with a smoothstep.
        u = "clip((t-0.2)/0.15,0,1)"
        scale = f"if(lt(t,0.2),1.06-0.26*pow(1-t/0.2,2),1.06-0.06*pow({u},2)*(3-2*{u}))"
        filters.append(f"scale=w='2*round({cw}/2*({scale}))':"
                       f"h='max(2,2*round(ow*{ch}/(2*{cw})))':eval=frame:flags=lanczos")
    filters.append("setsar=1")
    return (f"[1:v]{','.join(filters)}[card];"
            f"[base][card]overlay=x=(W-w)/2:y='{y}':enable='lt(t,3)'[out]")
