#!/usr/bin/env python3
"""Validate data/template.json and the files it points to. Exit 1 on any problem."""
import json
import re
import sys
from pathlib import Path

from PIL import Image

BASE_URL = "https://wallpaper-data.nguyennam-kkb.workers.dev/image"
IMG_ROOT = Path("image")
JSON_PATH = Path("data/template.json")
TIERS = {"free", "pro"}
CATEGORIES = {"polaroid", "collage", "seasonal", "couples", "pets", "travel", "foodie", "nature",
              "night-sky", "retro", "friends", "minimal", "coquette"}


def is_num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def url_file(url, errs, what):
    if not isinstance(url, str) or not url.startswith(BASE_URL + "/"):
        errs.append(f"{what}: bad URL {url!r}")
        return None
    p = IMG_ROOT / url[len(BASE_URL) + 1:]
    if not p.is_file():
        errs.append(f"{what}: missing file {p}")
        return None
    return p


def check_size(p, size, what, errs):
    if p is None:
        return
    try:
        with Image.open(p) as im:
            if im.size != size:
                errs.append(f"{what}: size {im.size}, expected {size}")
    except Exception as e:
        errs.append(f"{what}: unreadable ({e})")


def check_template(t, errs):
    tid = t.get("id")
    if t.get("tier") not in TIERS:
        errs.append(f"tier {t.get('tier')!r}")
    if t.get("category") not in CATEGORIES:
        errs.append(f"category {t.get('category')!r}")
    if not t.get("name"):
        errs.append("empty name")
    check_size(url_file(t.get("background"), errs, "background"), (1290, 2796), "background", errs)
    check_size(url_file(t.get("thumbnail"), errs, "thumbnail"), (860, 1864), "thumbnail", errs)
    slots = t.get("slots") or []
    if [s.get("index") for s in slots] != list(range(len(slots))):
        errs.append("slot indexes not 0..n-1")
    for s in slots:
        r = s.get("rect")
        if not (isinstance(r, list) and len(r) == 4 and all(is_num(v) and 0 <= v <= 1 for v in r)):
            errs.append(f"slot {s.get('index')}: bad rect {r!r}")
        elif r[0] + r[2] > 1.02 or r[1] + r[3] > 1.02:
            errs.append(f"slot {s.get('index')}: rect exceeds frame")
    els = t.get("elements") or []
    if not slots and not els:
        errs.append("no slots and no elements")
    mp = t.get("maxPhotos")
    if "maxPhotos" in t:
        if not isinstance(mp, int) or isinstance(mp, bool) or not 1 <= mp <= 12:
            errs.append(f"maxPhotos {mp!r} not an integer 1..12")
        elif not slots:
            errs.append("maxPhotos set but no slots")
    orders = [e.get("order") for e in els]
    if len(set(orders)) != len(orders):
        errs.append("duplicate element order")
    for e in els:
        if e.get("kind") == "text":
            if not e.get("text"):
                errs.append("text element without text")
        elif e.get("kind") == "sticker":
            if not e.get("stickerRef"):
                errs.append("sticker element without stickerRef")
            else:
                url_file(e["stickerRef"], errs, "stickerRef")
        else:
            errs.append(f"unknown element kind {e.get('kind')!r}")
    return len(slots), len(els), mp


def main():
    try:
        data = json.loads(JSON_PATH.read_text())
    except Exception as e:
        print(f"FAIL: cannot parse {JSON_PATH}: {e}")
        sys.exit(1)
    bad = 0
    top = []
    if not isinstance(data.get("version"), str) or not data["version"]:
        top.append("version missing or empty")
    seen = set()
    for t in data.get("templates", []):
        errs = []
        tid = t.get("id", "")
        if not re.fullmatch(r"tpl-[a-z0-9-]+", str(tid)):
            errs.append(f"bad id {tid!r}")
        if tid in seen:
            errs.append("duplicate id")
        seen.add(tid)
        ns, ne, mp = check_template(t, errs)
        print(f"{tid}\tslots={ns}\telements={ne}\tmaxPhotos={mp if mp is not None else '-'}\t{'FAIL' if errs else 'OK'}")
        for e in errs:
            print(f"    - {e}")
        bad += bool(errs)
    for e in top:
        print(f"FAIL: {e}")
    if not data.get("templates"):
        top.append("no templates")
        print("FAIL: no templates")
    sys.exit(1 if bad or top else 0)


if __name__ == "__main__":
    main()
