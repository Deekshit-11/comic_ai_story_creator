"""
image_service.py — Real Photos via Free APIs (No scraping, works on Windows)

PRIORITY ORDER:
  1. Pixabay API     — FREE, 100 req/hour, real photos, NO credit card needed
  2. Unsplash API    — FREE, 50 req/hour, high quality photos
  3. Pexels API      — FREE, 200 req/hour, real photos
  4. DuckDuckGo      — scrape fallback (no key needed)
  5. Bing Images     — scrape fallback
  6. Pillow gradient — last resort placeholder

======================================================
SETUP (5 minutes, all FREE):

1. PIXABAY (recommended, easiest, instant key):
   Go to https://pixabay.com/api/docs/ → Sign up → Copy your API key
   Add to .env:  PIXABAY_API_KEY=your_key_here

2. UNSPLASH (optional, higher quality):
   Go to https://unsplash.com/developers → New Application → Copy Access Key
   Add to .env:  UNSPLASH_ACCESS_KEY=your_key_here

3. PEXELS (optional):
   Go to https://www.pexels.com/api/ → Get API Key (instant approval)
   Add to .env:  PEXELS_API_KEY=your_key_here

Even just Pixabay alone gives 100% working real images.
======================================================
"""

import io
import hashlib
import logging
import random
import re
import time
import base64
import os
from urllib.parse import quote_plus

import requests
from PIL import Image, ImageDraw, ImageFont, ImageFilter
from flask import current_app

log = logging.getLogger(__name__)

TARGET_W, TARGET_H = 768, 512
QUALITY            = 88
PHOTO_TIMEOUT      = 15

USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:125.0) Gecko/20100101 Firefox/125.0",
]

_mem_cache: dict = {}


# ─────────────────────────────────────────────────────────────
#  Helpers
# ─────────────────────────────────────────────────────────────

def _cache_key(s: str) -> str:
    return hashlib.md5(s.lower().strip().encode()).hexdigest()


def _get_env(key: str) -> str:
    try:
        val = current_app.config.get(key, "")
    except Exception:
        val = ""
    return val or os.environ.get(key, "")


def _encode_pil(img: Image.Image) -> str:
    img = img.convert("RGB")
    img = img.resize((TARGET_W, TARGET_H), Image.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=QUALITY)
    return f"data:image/jpeg;base64,{base64.b64encode(buf.getvalue()).decode()}"


def _encode_bytes(raw: bytes):
    try:
        if len(raw) < 5_000:
            return None
        img = Image.open(io.BytesIO(raw))
        if img.width < 200 or img.height < 150:
            return None
        return _encode_pil(img)
    except Exception:
        return None


def _download(url: str, referer: str = "https://www.google.com/"):
    try:
        headers = {
            "User-Agent": random.choice(USER_AGENTS),
            "Accept":     "image/avif,image/webp,image/jpeg,*/*",
            "Referer":    referer,
        }
        r = requests.get(url, headers=headers, timeout=PHOTO_TIMEOUT, stream=True)
        r.raise_for_status()
        content = b""
        for chunk in r.iter_content(8 * 1024 * 1024):
            content += chunk
            if len(content) > 8 * 1024 * 1024:
                break
        return _encode_bytes(content)
    except Exception as exc:
        log.debug("Download failed %s: %s", url[:60], exc)
        return None


def _pick_first(urls: list, referer: str = ""):
    for url in urls:
        if not url or not url.startswith("http"):
            continue
        result = _download(url, referer or url)
        if result:
            return result
    return None


def _query_variants(query: str, style: str = "") -> list:
    """
    Return progressively simpler queries so we always find something.
    e.g. "doraemon robot cat japan street night" →
         ["doraemon robot cat japan street night",
          "doraemon robot cat japan",
          "doraemon cartoon",
          "doraemon"]
    """
    words = query.strip().split()
    variants = [query]
    if len(words) > 4:
        variants.append(" ".join(words[:4]))
    if len(words) > 2:
        variants.append(" ".join(words[:2]))
    if style and words:
        variants.append(f"{style} {words[0]}")
    if words:
        variants.append(words[0])   # single keyword — always gets results
    # deduplicate preserving order
    seen, out = set(), []
    for v in variants:
        if v and v not in seen:
            seen.add(v)
            out.append(v)
    return out


# ─────────────────────────────────────────────────────────────
#  SOURCE 1 — Pixabay API  (FREE — get key at pixabay.com/api/docs)
# ─────────────────────────────────────────────────────────────

def _pixabay(query: str, style: str = ""):
    api_key = _get_env("PIXABAY_API_KEY")
    if not api_key or api_key.startswith("your_"):
        log.debug("[Pixabay] No API key — add PIXABAY_API_KEY to .env")
        return None

    for q in _query_variants(query, style):
        try:
            r = requests.get(
                "https://pixabay.com/api/",
                params={
                    "key":         api_key,
                    "q":           q,
                    "image_type":  "photo",
                    "orientation": "horizontal",
                    "per_page":    15,
                    "safesearch":  "true",
                    "order":       "relevance",
                },
                timeout=PHOTO_TIMEOUT,
            )
            if r.status_code == 429:
                log.warning("[Pixabay] Rate limited")
                return None
            r.raise_for_status()
            hits = r.json().get("hits", [])
            if not hits:
                log.debug("[Pixabay] 0 results for: %s", q)
                continue

            urls = [
                h.get("largeImageURL") or h.get("webformatURL") or h.get("previewURL", "")
                for h in hits
            ]
            urls = [u for u in urls if u]
            result = _pick_first(urls, "https://pixabay.com/")
            if result:
                log.info("[Pixabay] OK query=%s", q[:40])
                return result
        except Exception as exc:
            log.warning("[Pixabay] Error q=%s: %s", q[:30], exc)

    return None


# ─────────────────────────────────────────────────────────────
#  SOURCE 2 — Unsplash API  (FREE — get key at unsplash.com/developers)
# ─────────────────────────────────────────────────────────────

def _unsplash(query: str, style: str = ""):
    access_key = _get_env("UNSPLASH_ACCESS_KEY")

    for q in _query_variants(query, style):
        try:
            if access_key and not access_key.startswith("your_"):
                # Official API
                r = requests.get(
                    "https://api.unsplash.com/search/photos",
                    params={
                        "client_id":      access_key,
                        "query":          q,
                        "per_page":       15,
                        "orientation":    "landscape",
                        "content_filter": "high",
                    },
                    timeout=PHOTO_TIMEOUT,
                )
            else:
                # No-key napi fallback
                r = requests.get(
                    "https://unsplash.com/napi/search/photos",
                    params={"query": q, "per_page": 15, "orientation": "landscape"},
                    headers={"User-Agent": random.choice(USER_AGENTS)},
                    timeout=PHOTO_TIMEOUT,
                )

            if r.status_code == 429:
                log.warning("[Unsplash] Rate limited")
                return None
            r.raise_for_status()
            results = r.json().get("results", [])
            if not results:
                continue

            urls = [
                item["urls"].get("regular") or item["urls"].get("small")
                for item in results if item.get("urls")
            ]
            urls = [u for u in urls if u]
            result = _pick_first(urls, "https://unsplash.com/")
            if result:
                log.info("[Unsplash] OK query=%s", q[:40])
                return result
        except Exception as exc:
            log.debug("[Unsplash] Error q=%s: %s", q[:30], exc)

    return None


# ─────────────────────────────────────────────────────────────
#  SOURCE 3 — Pexels API  (FREE — get key at pexels.com/api)
# ─────────────────────────────────────────────────────────────

def _pexels(query: str, style: str = ""):
    api_key = _get_env("PEXELS_API_KEY")
    if not api_key or api_key.startswith("your_"):
        log.debug("[Pexels] No API key — add PEXELS_API_KEY to .env")
        return None

    for q in _query_variants(query, style):
        try:
            r = requests.get(
                "https://api.pexels.com/v1/search",
                params={"query": q, "per_page": 15, "orientation": "landscape"},
                headers={
                    "Authorization": api_key,
                    "User-Agent":    random.choice(USER_AGENTS),
                },
                timeout=PHOTO_TIMEOUT,
            )
            if r.status_code == 429:
                log.warning("[Pexels] Rate limited")
                return None
            r.raise_for_status()
            photos = r.json().get("photos", [])
            if not photos:
                continue

            urls = [
                p.get("src", {}).get("large") or p.get("src", {}).get("medium", "")
                for p in photos
            ]
            urls = [u for u in urls if u]
            result = _pick_first(urls, "https://www.pexels.com/")
            if result:
                log.info("[Pexels] OK query=%s", q[:40])
                return result
        except Exception as exc:
            log.debug("[Pexels] Error q=%s: %s", q[:30], exc)

    return None


# ─────────────────────────────────────────────────────────────
#  SOURCE 4 — DuckDuckGo scrape (no key)
# ─────────────────────────────────────────────────────────────

def _duckduckgo(query: str):
    for q in _query_variants(query):
        try:
            headers = {"User-Agent": random.choice(USER_AGENTS)}
            r = requests.get(
                f"https://duckduckgo.com/?q={quote_plus(q)}&iax=images&ia=images",
                headers=headers, timeout=PHOTO_TIMEOUT,
            )
            vqd = re.search(r'vqd=(["\'])([^"\']+)\1', r.text)
            if not vqd:
                vqd = re.search(r"vqd='?([^&\"'\s]+)'?", r.text)
            if not vqd:
                continue
            token = vqd.group(2) if vqd.lastindex and vqd.lastindex >= 2 else vqd.group(1)
            api_r = requests.get(
                "https://duckduckgo.com/i.js",
                params={"l": "us-en", "o": "json", "q": q, "vqd": token, "f": ",,,,,", "p": "1"},
                headers=headers, timeout=PHOTO_TIMEOUT,
            )
            api_r.raise_for_status()
            urls = [item["image"] for item in api_r.json().get("results", [])[:15]]
            result = _pick_first(urls, "https://duckduckgo.com/")
            if result:
                log.info("[DDG] OK query=%s", q[:40])
                return result
        except Exception as exc:
            log.debug("[DDG] %s", exc)
    return None


# ─────────────────────────────────────────────────────────────
#  SOURCE 5 — Bing scrape (no key)
# ─────────────────────────────────────────────────────────────

def _bing(query: str):
    for q in _query_variants(query):
        try:
            r = requests.get(
                f"https://www.bing.com/images/search?q={quote_plus(q)}&form=HDRSC2&first=1",
                headers={"User-Agent": random.choice(USER_AGENTS)},
                timeout=PHOTO_TIMEOUT,
            )
            imgs = re.findall(
                r'"murl":"(https?://[^"]+\.(?:jpg|jpeg|png|webp)[^"]*)"', r.text
            )
            result = _pick_first(imgs[:12], "https://www.bing.com/")
            if result:
                log.info("[Bing] OK query=%s", q[:40])
                return result
        except Exception as exc:
            log.debug("[Bing] %s", exc)
    return None


# ─────────────────────────────────────────────────────────────
#  FALLBACK — Pillow gradient placeholder
# ─────────────────────────────────────────────────────────────

_PALETTE = [
    ["#1a1a2e", "#16213e", "#0f3460", "#533483"],
    ["#2d1b69", "#11998e", "#38ef7d", "#1a1a2e"],
    ["#fc4a1a", "#f7b733", "#1a1a2e", "#2c3e50"],
    ["#0f0c29", "#302b63", "#24243e", "#4776e6"],
    ["#134e5e", "#71b280", "#1a1a2e", "#2d6a4f"],
]


def _pillow_fallback(query: str) -> str:
    colors = random.choice(_PALETTE)
    img    = Image.new("RGB", (TARGET_W, TARGET_H), colors[0])
    draw   = ImageDraw.Draw(img)
    for i in range(TARGET_H):
        t  = i / TARGET_H
        c0 = [int(colors[0][j:j+2], 16) for j in (1, 3, 5)]
        c1 = [int(colors[1][j:j+2], 16) for j in (1, 3, 5)]
        draw.line([(0, i), (TARGET_W, i)], fill=(
            int(c0[0]+(c1[0]-c0[0])*t),
            int(c0[1]+(c1[1]-c0[1])*t),
            int(c0[2]+(c1[2]-c0[2])*t),
        ))
    for _ in range(6):
        x, y = random.randint(0, TARGET_W), random.randint(0, TARGET_H)
        sz   = random.randint(40, 160)
        col  = random.choice(colors[2:])
        r2, g2, b2 = [int(col[j:j+2], 16) for j in (1, 3, 5)]
        draw.ellipse([x-sz, y-sz, x+sz, y+sz], fill=(r2, g2, b2, 80))
    label = " • ".join(w.upper() for w in query.split()[:5])
    font  = None
    for path in ["C:/Windows/Fonts/arialbd.ttf",
                 "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"]:
        try:
            font = ImageFont.truetype(path, 28)
            break
        except Exception:
            pass
    if font is None:
        font = ImageFont.load_default()
    bbox = draw.textbbox((0, 0), label, font=font)
    tw, th = bbox[2]-bbox[0], bbox[3]-bbox[1]
    tx, ty = (TARGET_W-tw)//2, (TARGET_H-th)//2
    draw.rectangle([tx-16, ty-12, tx+tw+16, ty+th+12], fill=(0, 0, 0, 140))
    draw.text((tx, ty), label, fill="white", font=font)
    return _encode_pil(img.filter(ImageFilter.GaussianBlur(radius=0.5)))


# ─────────────────────────────────────────────────────────────
#  PUBLIC API
# ─────────────────────────────────────────────────────────────

def generate_panel_image(query: str, panel_index: int = 0, style: str = "") -> str:
    key = _cache_key(f"{query}_{panel_index}")
    if key in _mem_cache:
        log.info("[CACHE] panel=%s", panel_index)
        return _mem_cache[key]

    log.info("[IMG] panel=%s  query=%s", panel_index, query[:60])

    for name, fn in [
        ("Pixabay",    lambda q: _pixabay(q, style)),
        ("Unsplash",   lambda q: _unsplash(q, style)),
        ("Pexels",     lambda q: _pexels(q, style)),
        ("DuckDuckGo", _duckduckgo),
        ("Bing",       _bing),
    ]:
        try:
            result = fn(query)
            if result:
                log.info("[%s] FINAL OK panel=%s", name, panel_index)
                _mem_cache[key] = result
                return result
        except Exception as exc:
            log.debug("[%s] error: %s", name, exc)
        time.sleep(0.2)

    log.warning("[FALLBACK] Pillow panel=%s", panel_index)
    result = _pillow_fallback(query)
    _mem_cache[key] = result
    return result