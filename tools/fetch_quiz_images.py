"""Download CC0 topic photos for the quiz from Openverse (run once).

Writes backend/app/seed_media/quiz/<key>.jpg (max 900 px, metadata stripped)
and credits.json. Only public, CC0-licensed images are used.
"""

from __future__ import annotations

import io
import json
import shutil
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "backend" / "app" / "seed_media" / "quiz"
SEED = ROOT / "backend" / "app" / "seed_media"
UA = {"User-Agent": "glucosphere-quiz-images/1.0"}

#: key -> search queries tried in order. Keys whose results were off-topic
#: (vegetables, sweets, soda, water, nuts, running, cycling, breakfast) were
#: removed after a visual check; review every new photo before keeping it.
WANTED = {
    "fruit": ["fruit bowl", "apples"],
    "bread": ["white bread", "bread loaf"],
    "grains": ["oatmeal", "whole grain"],
    "legumes": ["lentils", "beans"],
    "glucose_meter": ["glucose meter", "blood sugar test"],
    "doctor": ["stethoscope", "doctor"],
    "pills": ["pills", "medicine tablets"],
    "stress": ["meditation", "relaxing"],
}

#: Photos already in seed_media reused under quiz keys.
REUSE = {
    "eye": "eye-screening.jpg",
    "blood_pressure": "home-bp.jpg",
    "sleep": "sleep-and-glucose.jpg",
    "fibre": "fibre-targets.jpg",
    "walking": "topic-walk.jpg",
    "family": "topic-family.jpg",
    "heat": "active-hot-weather.jpg",
    "sick_day": "topic-ill.jpg",
}


def search(query: str) -> list[dict]:
    url = "https://api.openverse.org/v1/images/?" + urllib.parse.urlencode(
        {"q": query, "license": "cc0", "page_size": 12, "mature": "false",
         "extension": "jpg", "aspect_ratio": "wide,square"})
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r:
        return json.load(r).get("results", [])


def fetch(url: str) -> bytes:
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=20) as r:
        return r.read()


def save(path: Path, credits: dict) -> None:
    """Write via a temp file, so a crash never leaves the credits half-written."""
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(credits, indent=1, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    credits_path = OUT / "credits.json"
    credits = (json.loads(credits_path.read_text(encoding="utf-8"))
               if credits_path.exists() else {})

    for key, name in REUSE.items():
        src = SEED / name
        if src.exists() and not (OUT / f"{key}.jpg").exists():
            shutil.copyfile(src, OUT / f"{key}.jpg")
            credits[key] = {"reused": name}

    for key, queries in WANTED.items():
        if (OUT / f"{key}.jpg").exists():
            continue
        done = False
        for query in queries:
            try:
                results = search(query)
            except Exception as exc:
                print(f"{key}: search failed ({exc})", file=sys.stderr)
                continue
            for item in results:
                if (item.get("width") or 0) < 600:
                    continue
                try:
                    image = Image.open(io.BytesIO(fetch(item["url"]))).convert("RGB")
                except Exception:
                    continue
                image.thumbnail((900, 900))
                image.save(OUT / f"{key}.jpg", "JPEG", quality=84)
                credits[key] = {
                    "title": item.get("title"), "creator": item.get("creator"),
                    "license": "CC0", "source": item.get("foreign_landing_url"),
                }
                save(credits_path, credits)
                print(f"{key}: ok", flush=True)
                done = True
                break
            if done:
                break
            time.sleep(1)
        if not done:
            print(f"{key}: nothing suitable", file=sys.stderr)

    save(credits_path, credits)


if __name__ == "__main__":
    main()
