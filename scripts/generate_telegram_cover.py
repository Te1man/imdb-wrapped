#!/usr/bin/env python3
"""Generate Telegram cover: IMDb Wrapped look + Lampa summer-post layout."""

from __future__ import annotations

import csv
import json
from io import BytesIO
from pathlib import Path

import requests
from PIL import Image, ImageDraw, ImageFont, ImageFilter

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "telegram-summer-2026.jpg"
CACHE = ROOT / "data" / "cache" / "telegram-posters"
STATS = ROOT / "src" / "data" / "stats.json"
USER_RATINGS = ROOT / "data" / "cache" / "user-ratings.json"
RATINGS_CSV = ROOT / "data" / "ratings.csv"
RU_LOCALE = ROOT / "data" / "cache" / "ru-locale.json"

W, H = 1280, 720
BG = (12, 12, 12)
YELLOW = (245, 197, 24)
INK = (245, 245, 245)
MUTED = (154, 154, 154)

BEBAS = Path.home() / "Library/Fonts/BebasNeuePro-ExpandedExtraBold.ttf"
BEBAS_BOLD = Path.home() / "Library/Fonts/BebasNeuePro-Bold.ttf"
SANS_REG = "/System/Library/Fonts/Supplemental/Arial.ttf"


def load_poster_map() -> dict[str, str]:
    posters: dict[str, str] = {}

    def walk(obj):
        if isinstance(obj, dict):
            if obj.get("id") and obj.get("poster"):
                posters[obj["id"]] = obj.get("posterRu") or obj["poster"]
            for value in obj.values():
                walk(value)
        elif isinstance(obj, list):
            for value in obj:
                walk(value)

    walk(json.loads(STATS.read_text()))
    return posters


def load_title_meta() -> tuple[dict[str, str], dict[str, str | None]]:
    titles: dict[str, str] = {}
    types: dict[str, str | None] = {}

    def walk(obj):
        if isinstance(obj, dict):
            movie_id = obj.get("id")
            if movie_id and obj.get("title"):
                titles[movie_id] = obj.get("titleRu") or obj["title"]
                if obj.get("type"):
                    types[movie_id] = obj["type"]
            for value in obj.values():
                walk(value)
        elif isinstance(obj, list):
            for value in obj:
                walk(value)

    walk(json.loads(STATS.read_text()))
    return titles, types


def summer_movies() -> list[dict]:
    """Movies last-rated Jun–Aug 2026 from GraphQL cache (not first-rated year buckets)."""
    ratings = json.loads(USER_RATINGS.read_text())["ratings"]
    posters = load_poster_map()
    titles, types = load_title_meta()
    ru = json.loads(RU_LOCALE.read_text()) if RU_LOCALE.exists() else {}
    csv_rows = {row["Const"]: row for row in csv.DictReader(RATINGS_CSV.open())}

    items: list[dict] = []
    for movie_id, rating in ratings.items():
        dated = rating["date"]
        if not dated.startswith("2026-") or int(dated[5:7]) not in (6, 7, 8):
            continue
        title_type = csv_rows.get(movie_id, {}).get("Title Type") or types.get(movie_id)
        if title_type not in ("Movie", "movie"):
            continue
        items.append(
            {
                "id": movie_id,
                "title": titles.get(movie_id)
                or (ru.get(movie_id) or {}).get("titleRu")
                or csv_rows.get(movie_id, {}).get("Title")
                or movie_id,
                "rating": int(rating["value"]),
                "poster": posters.get(movie_id),
            }
        )

    items.sort(key=lambda x: (-x["rating"], x["title"]))
    return items


def fetch_poster(url: str, movie_id: str) -> Image.Image | None:
    CACHE.mkdir(parents=True, exist_ok=True)
    path = CACHE / f"{movie_id}.jpg"
    if path.exists():
        try:
            return Image.open(path).convert("RGB")
        except OSError:
            path.unlink(missing_ok=True)
    try:
        response = requests.get(url, timeout=20, headers={"User-Agent": "imdb-wrapped/1.0"})
        response.raise_for_status()
        path.write_bytes(response.content)
        return Image.open(BytesIO(response.content)).convert("RGB")
    except (OSError, requests.RequestException):
        return None


def fit_cover(img: Image.Image, w: int, h: int) -> Image.Image:
    sw, sh = img.size
    scale = max(w / sw, h / sh)
    nw, nh = int(sw * scale), int(sh * scale)
    img = img.resize((nw, nh), Image.Resampling.LANCZOS)
    left = (nw - w) // 2
    top = (nh - h) // 2
    return img.crop((left, top, left + w, top + h))


def draw_mosaic(base: Image.Image, movies: list[dict]) -> None:
    cols, rows = 8, 3
    cw, ch = W // cols, H // rows
    picks = [movie for movie in movies if movie.get("poster")]
    if len(picks) < cols * rows:
        picks = (picks * 2)[: cols * rows]
    else:
        picks = picks[: cols * rows]

    layer = Image.new("RGB", (W, H))
    for index, movie in enumerate(picks):
        img = fetch_poster(movie["poster"], movie["id"])
        tile = fit_cover(img, cw, ch) if img else Image.new("RGB", (cw, ch), (28, 28, 28))
        layer.paste(tile, ((index % cols) * cw, (index // cols) * ch))

    layer = layer.filter(ImageFilter.GaussianBlur(0.6))
    base.paste(layer)


def overlay_shade(base: Image.Image) -> None:
    shade = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(shade)
    for y in range(H):
        t = y / H
        if t < 0.35:
            alpha = int(150 * (1 - t / 0.35))
        elif t > 0.45:
            alpha = int(210 * ((t - 0.45) / 0.55))
        else:
            alpha = 40
        draw.line([(0, y), (W, y)], fill=(0, 0, 0, min(255, alpha)))
    base.paste(shade, (0, 0), shade)


def draw_brand(draw: ImageDraw.ImageDraw) -> None:
    x, y = 42, 36
    draw.rounded_rectangle((x, y, x + 58, y + 34), radius=6, fill=YELLOW)
    draw.rounded_rectangle((x + 58, y, x + 116, y + 34), radius=6, fill=(0, 0, 0))
    bebas = ImageFont.truetype(str(BEBAS_BOLD), 22)
    draw.text((x + 11, y + 4), "IMDb", fill=(0, 0, 0), font=bebas)
    draw.text((x + 126, y + 5), "Wrapped", fill=INK, font=ImageFont.truetype(str(BEBAS_BOLD), 28))


def draw_year_watermark(base: Image.Image) -> None:
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    font = ImageFont.truetype(str(BEBAS), 360)
    text = "2026"
    bbox = draw.textbbox((0, 0), text, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    draw.text((W - tw - 20, H - th - 10), text, fill=(255, 255, 255, 34), font=font)
    base.paste(layer, (0, 0), layer)


def draw_headline(base: Image.Image, count: int) -> None:
    draw = ImageDraw.Draw(base)
    bebas_xl = ImageFont.truetype(str(BEBAS), 118)
    bebas_l = ImageFont.truetype(str(BEBAS), 92)
    sans = ImageFont.truetype(SANS_REG, 24)

    x, y = 42, H - 250
    draw.text((x, y), "МОЁ", fill=YELLOW, font=bebas_xl)
    bbox = draw.textbbox((x, y), "МОЁ", font=bebas_xl)
    draw.text((bbox[2] + 14, y + 18), "ЛЕТО", fill=INK, font=bebas_l)
    draw.text((x, y + 112), "В КИНО", fill=INK, font=bebas_l)

    stat_y = y + 210
    draw.text((x, stat_y), f"{count} фильмов · июнь — август", fill=MUTED, font=sans)
    draw.rounded_rectangle((x, stat_y + 34, x + 72, stat_y + 40), radius=3, fill=YELLOW)


def main() -> None:
    movies = summer_movies()
    base = Image.new("RGB", (W, H), BG)
    draw_mosaic(base, movies)
    overlay_shade(base)
    draw_year_watermark(base)
    draw = ImageDraw.Draw(base)
    draw_brand(draw)
    draw_headline(base, len(movies))

    OUT.parent.mkdir(parents=True, exist_ok=True)
    base.save(OUT, "JPEG", quality=92, optimize=True, subsampling=0)
    print(f"Saved {OUT} ({len(movies)} movies)")


if __name__ == "__main__":
    main()
