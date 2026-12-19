#!/usr/bin/env python3
"""Publish remote templates (Figma export -> image/templates + data/template.json).

Inputs:
  templates.config.json                      n, id, name, category, tier (+ optional maxPhotos) per template
  out/template-figma/figma-draft.json        slots / texts / stickers (fractions of 430x932)
  out/template-figma/background/tmp-bg-tpl-NN@3x.jpg   1290x2796
  out/template-figma/thumb/tmp-thumb-tpl-NN@2x.jpg      860x1864
  out/template-figma/sticker/sticker-<name>@4x.png
Outputs:
  image/templates/<id>/background.jpg   (JPEG q88 progressive)
  image/templates/<id>/thumb.webp       (WebP q85)
  image/templates/stickers/<name>.webp  (400x400, alpha, only referenced stickers)
  data/template.json

Idempotent: files are rewritten only when their bytes would change.

Usage:
  python3 publish_templates.py
  python3 publish_templates.py --dry-run
"""
import hashlib
import io
import json
import re
import sys
from pathlib import Path

from PIL import Image

BASE_URL = "https://wallpaper-data.nguyennam-kkb.workers.dev/image"
VERSION = "template-1"
SRC = Path("out/template-figma")
CONFIG = Path("templates.config.json")
IMG_ROOT = Path("image")
TPL_DIR = IMG_ROOT / "templates"
JSON_PATH = Path("data/template.json")
BG_SIZE, THUMB_SIZE, STICKER_SIZE = (1290, 2796), (860, 1864), 400
TEXT_STYLE = {"Caveat": "handwritten", "Pacifico": "script"}


def num(v):
    v = round(float(v), 4)
    return int(v) if v == int(v) else v


def encode(img, fmt, **kw) -> bytes:
    buf = io.BytesIO()
    img.save(buf, fmt, **kw)
    return buf.getvalue()


def write_if_changed(path: Path, data: bytes, dry: bool, stats: dict):
    if path.is_file() and path.read_bytes() == data:
        stats["same"] += 1
        return
    stats["changed"] += 1
    print(f"  {'WOULD WRITE' if dry else 'write'} {path}")
    if not dry:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)


def build_background(n: int) -> bytes:
    img = Image.open(SRC / "background" / f"tmp-bg-tpl-{n}@3x.jpg").convert("RGB")
    if img.size != BG_SIZE:
        raise SystemExit(f"tpl {n}: background is {img.size}, expected {BG_SIZE}")
    return encode(img, "JPEG", quality=88, progressive=True)


def build_thumb(n: int) -> bytes:
    img = Image.open(SRC / "thumb" / f"tmp-thumb-tpl-{n}@2x.jpg").convert("RGB")
    if img.size != THUMB_SIZE:
        raise SystemExit(f"tpl {n}: thumb is {img.size}, expected {THUMB_SIZE}")
    return encode(img, "WEBP", quality=85)


def build_sticker(name: str) -> bytes:
    img = Image.open(SRC / "sticker" / f"sticker-{name}@4x.png").convert("RGBA")
    k = min(STICKER_SIZE / img.width, STICKER_SIZE / img.height)
    w, h = max(1, round(img.width * k)), max(1, round(img.height * k))
    img = img.resize((w, h), Image.LANCZOS)
    canvas = Image.new("RGBA", (STICKER_SIZE, STICKER_SIZE), (0, 0, 0, 0))
    canvas.paste(img, ((STICKER_SIZE - w) // 2, (STICKER_SIZE - h) // 2))
    return encode(canvas, "WEBP", quality=90)


PACK_STICKER = re.compile(r"st(\d\d)-(\d\d)")
PACKS = {p["id"][3:5]: p["id"] for p in json.loads(Path("data/sticker.json").read_text())["packs"]}


def sticker_url(name: str) -> str:
    # "stPP-NN" = sticker NN of pack ST-PP, already online in image/st-PP-*/NN.webp
    m = PACK_STICKER.fullmatch(name)
    if m:
        return f"{BASE_URL}/{PACKS[m.group(1)]}/{m.group(2)}.webp"
    return f"{BASE_URL}/templates/stickers/{name}.webp"


def build_content(draft: dict):
    slots = [{"index": i, "rect": [num(x) for x in s["rect"]], "rotation": num(s["rotation"])}
             for i, s in enumerate(draft["slots"])]
    elements = []
    for t in draft["texts"]:
        elements.append({
            "kind": "text", "text": t["text"], "textStyle": TEXT_STYLE[t["family"]],
            "textAlign": t["align"].lower(), "textColor": t["fill"].upper(),
            "center": [num(x) for x in t["center"]], "scale": num(t["size"] / 44),
            "rotation": num(t["rotation"]),
        })
    for s in draft["stickers"]:
        elements.append({
            "kind": "sticker", "stickerRef": sticker_url(s["name"]),
            "center": [num(x) for x in s["center"]], "scale": num(s["size"] * 3 / 430),
            "rotation": num(s["rotation"]),
        })
    for i, e in enumerate(elements):
        e["order"] = i
    return slots, elements


def render_json(data) -> str:
    s = json.dumps(data, indent=2, ensure_ascii=False)
    # keep numeric arrays (rect / center) on one line
    return re.sub(r"\[\s+(-?[\d.]+(?:,\s+-?[\d.]+)*)\s+\]",
                  lambda m: "[" + re.sub(r",\s+", ", ", m.group(1)) + "]", s) + "\n"


def main():
    dry = "--dry-run" in sys.argv
    config = json.loads(CONFIG.read_text())["templates"]  # file order = manifest order
    drafts = {d["n"]: d for d in json.loads((SRC / "figma-draft.json").read_text())}
    stats = {"same": 0, "changed": 0}
    templates, stickers = [], set()

    for c in config:
        n, tid = c["n"], c["id"]
        if n not in drafts:
            raise SystemExit(f"tpl {n}: missing in figma-draft.json")
        bg, thumb = build_background(n), build_thumb(n)
        write_if_changed(TPL_DIR / tid / "background.jpg", bg, dry, stats)
        write_if_changed(TPL_DIR / tid / "thumb.webp", thumb, dry, stats)
        slots, elements = build_content(drafts[n])
        if not slots and not elements:
            raise SystemExit(f"tpl {n}: no slots and no elements")
        stickers |= {e["stickerRef"].rsplit("/", 1)[1][:-5] for e in elements
                     if e["kind"] == "sticker" and "/templates/stickers/" in e["stickerRef"]}
        body = json.dumps({"slots": slots, "elements": elements}, ensure_ascii=False,
                          sort_keys=True, separators=(",", ":")).encode()
        checksum = hashlib.sha256(bg + thumb + body).hexdigest()[:16]
        entry = {
            "id": tid, "name": c["name"], "category": c["category"], "tier": c["tier"],
            "checksum": checksum,
            "thumbnail": f"{BASE_URL}/templates/{tid}/thumb.webp", "preview": "",
        }
        if "maxPhotos" in c:
            entry["maxPhotos"] = int(c["maxPhotos"])
        entry.update({
            "background": f"{BASE_URL}/templates/{tid}/background.jpg",
            "slots": slots, "elements": elements,
        })
        templates.append(entry)

    for name in sorted(stickers):
        write_if_changed(TPL_DIR / "stickers" / f"{name}.webp", build_sticker(name), dry, stats)

    text = render_json({"version": VERSION, "templates": templates})
    write_if_changed(JSON_PATH, text.encode(), dry, stats)
    print(f"templates={len(templates)} stickers={len(stickers)} "
          f"changed={stats['changed']} unchanged={stats['same']}"
          f"{' (dry)' if dry else ''}"
          f"{'  -> no changes' if not stats['changed'] else ''}")


if __name__ == "__main__":
    main()
