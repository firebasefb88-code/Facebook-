"""
================================================================================
THE LOYAL PAW — DOG/PET LOVERS FACEBOOK AI CONTENT AUTOMATION SYSTEM
================================================================================
Builds a complete, ready-to-publish Facebook post end to end, following a
7-day content calendar that rotates both the TOPIC and the POST FORMAT
(reflection / humor / tip / quote / engagement-question), so nothing feels
repetitive even though it runs fully automatically every day.

Includes automatic RETRY + MULTI-MODEL FALLBACK for Gemini 503 / 429 errors
so your daily GitHub Actions run succeeds even when one model is busy.

Runs for FREE in the cloud via GitHub Actions (see .github/workflows/daily_post.yml).
================================================================================
"""

import os
import random
import textwrap
import time
from datetime import datetime, timezone
from pathlib import Path
import requests
from PIL import Image, ImageDraw, ImageFont


# --------------------------------------------------------------------------
# CONFIG
# --------------------------------------------------------------------------
PEXELS_API_KEY = os.environ.get("PEXELS_API_KEY", "").strip()
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "").strip()

# Primary model + automatic free-tier fallbacks if Google returns 503 / 429
GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-3.8-flash").strip()
GEMINI_FALLBACK_MODELS = [
    GEMINI_MODEL,
    "gemini-3.6-flash",
    "gemini-3.5-flash-lite",
    "gemini-3-flash-preview",
]
GEMINI_RETRY_DELAYS = [10, 20, 35]  # seconds to wait on 503/429 before retrying

FB_PAGE_ID = os.environ.get("FB_PAGE_ID", "").strip()
FB_PAGE_TOKEN = os.environ.get("FB_PAGE_TOKEN", "").strip()
PRODUCT_LINK = os.environ.get("PRODUCT_LINK", "").strip()

FONT_PATH = "Poppins-ExtraBold.ttf"
FONT_URL = "https://github.com/google/fonts/raw/main/ofl/poppins/Poppins-ExtraBold.ttf"

BRAND = {
    "name": "The Loyal Paw",
    "accent": (224, 152, 75),    # #E0984B warm amber
    "forest": (59, 82, 73),      # #3B5249 deep forest green
    "cream": (250, 243, 232),    # #FAF3E8
}

# --------------------------------------------------------------------------
# 7-DAY CONTENT CALENDAR — each day has its own TOPIC *and* FORMAT
# --------------------------------------------------------------------------
DAILY_PLAN = {
    "Monday":    {"topic": "the comfort and emotional support dogs give during a hard day",
                  "format": "reflection",
                  "image_query": "person hugging dog comfort"},
    "Tuesday":   {"topic": "funny, relatable things dogs do that only owners understand",
                  "format": "humor",
                  "image_query": "funny dog expression indoor"},
    "Wednesday": {"topic": "a simple, practical dog training or care tip for everyday owners",
                  "format": "tip",
                  "image_query": "dog training outdoor park"},
    "Thursday":  {"topic": "the unconditional loyalty and love dogs give their owners",
                  "format": "quote",
                  "image_query": "loyal dog looking up at owner"},
    "Friday":    {"topic": "a fun question to spark comments about dog quirks and habits",
                  "format": "engagement",
                  "image_query": "happy dog playing park"},
    "Saturday":  {"topic": "the heartwarming bond between dogs and their whole family",
                  "format": "reflection",
                  "image_query": "family cuddling dog at home"},
    "Sunday":    {"topic": "quiet gratitude for the simple joy of having a dog in your life",
                  "format": "reflection",
                  "image_query": "dog owner walking sunset"},
}

PRODUCT_CTA_DAYS = {"Wednesday"}

FORMAT_INSTRUCTIONS = {
    "reflection": """Structure:
Line 1: a short, warm title (5-9 words).
Blank line.
1-2 short paragraphs (3-4 sentences each): a warm, relatable reflection a dog
owner would nod along to.
End with one gentle closing line.""",
    "humor": """Structure:
Line 1: a short, funny/relatable title.
Blank line.
One short paragraph (2-4 sentences): playful, light humor any dog owner
instantly recognizes — never mean, never at the dog's expense.
End with a short punchy one-liner.""",
    "tip": """Structure:
Line 1: a title naming the tip clearly (e.g. One Trick That Stops Leash Pulling).
Blank line.
2-3 short, simple, beginner-friendly sentences explaining the tip.
End with one encouraging line.""",
    "quote": """Structure:
Line 1: a short ORIGINAL inspirational line about dogs/loyalty (not a real or
famous quote — must be entirely new wording).
Blank line.
One short paragraph (2-3 sentences) warmly expanding on it.""",
    "engagement": """Structure:
Line 1: a fun, specific question to the audience about their own dog.
Blank line.
One short paragraph inviting comments, friendly and casual.
End with a clear call-to-action, e.g. Tag a friend whose dog does this""",
}

MUSIC_CREDITS = [
    "Golden Days — Peder B. Helland",
    "Light Steps — Asher Fulero",
    "Warm Mornings — Chris Haugen",
    "Happy Paws — Scott Buckley",
]


def _today():
    return datetime.now(timezone.utc).strftime("%A")


def todays_plan():
    return DAILY_PLAN[_today()]


def ensure_font():
    font_file = Path(FONT_PATH)
    if font_file.exists() and font_file.stat().st_size > 10_000:
        return
    try:
        r = requests.get(FONT_URL, timeout=20)
        if r.status_code == 200 and len(r.content) > 10_000:
            font_file.write_bytes(r.content)
    except requests.RequestException:
        pass


# --------------------------------------------------------------------------
# 1. IMAGE SOURCING (Pexels — free for commercial use)
# --------------------------------------------------------------------------
def fetch_image(query, out_path="background.jpg"):
    if not PEXELS_API_KEY:
        raise RuntimeError("Set PEXELS_API_KEY first.")
    url = "https://api.pexels.com/v1/search"
    headers = {"Authorization": PEXELS_API_KEY}
    params = {"query": query, "orientation": "landscape", "per_page": 15}
    r = requests.get(url, headers=headers, params=params, timeout=20)
    r.raise_for_status()
    results = r.json().get("photos", [])
    if not results:
        raise ValueError(f"No Pexels results for query: {query!r}")
    photo = random.choice(results[:8])
    img_url = photo["src"].get("large2x") or photo["src"]["large"]
    img_bytes = requests.get(img_url, timeout=25).content
    with open(out_path, "wb") as f:
        f.write(img_bytes)
    return out_path, photo["photographer"], photo["url"]


# --------------------------------------------------------------------------
# 2. CAPTION WRITING — Gemini free tier with retry + model fallback
# --------------------------------------------------------------------------
def generate_caption(topic, fmt):
    if not GEMINI_API_KEY:
        raise RuntimeError("Set GEMINI_API_KEY first (free key: https://aistudio.google.com/apikey)")

    prompt = f"""Write a short Facebook post for "The Loyal Paw", a page for dog/pet lovers,
about this topic: "{topic}"

{FORMAT_INSTRUCTIONS[fmt]}

Rules:
- Audience: general English-speaking international dog owners (not any one
  country's slang).
- Wording must be entirely original — never copy lines from existing posts,
  quotes, or published text.
- No quotation marks anywhere in the output.
- No markdown asterisks or headings.
- Warm, conversational, plain language — nothing clichéd or stiff."""

    payload = {"contents": [{"parts": [{"text": prompt}]}]}

    # Deduplicate model list while preserving order
    models_to_try = list(dict.fromkeys(m for m in GEMINI_FALLBACK_MODELS if m))
    last_error = None

    for model in models_to_try:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        for attempt in range(len(GEMINI_RETRY_DELAYS) + 1):
            try:
                print(f"[Gemini] Trying {model} (attempt {attempt + 1})...")
                r = requests.post(url, params={"key": GEMINI_API_KEY}, json=payload, timeout=35)

                # Retry on temporary overload / rate limit / server error
                if r.status_code in (429, 500, 502, 503, 504):
                    last_error = f"{r.status_code} {r.reason} for {model}"
                    if attempt < len(GEMINI_RETRY_DELAYS):
                        wait_s = GEMINI_RETRY_DELAYS[attempt]
                        print(f"[Gemini] {last_error} — waiting {wait_s}s before retry...")
                        time.sleep(wait_s)
                        continue
                    print(f"[Gemini] {model} exhausted retries, switching to fallback model...")
                    break

                # If model name not found (404), skip straight to next fallback
                if r.status_code == 404:
                    last_error = f"404 Not Found for {model}"
                    print(f"[Gemini] {last_error} — switching to fallback model...")
                    break

                r.raise_for_status()
                data = r.json()
                text = data["candidates"][0]["content"]["parts"][0]["text"].strip()
                lines = [ln.strip() for ln in text.splitlines()]
                if lines:
                    lines[0] = lines[0].replace("*", "").replace('"', "").replace("#", "").strip()
                print(f"[Gemini] Success with {model}!")
                return "\n".join(lines).strip()

            except requests.RequestException as exc:
                last_error = str(exc)
                if attempt < len(GEMINI_RETRY_DELAYS):
                    wait_s = GEMINI_RETRY_DELAYS[attempt]
                    print(f"[Gemini] Network error ({exc}) — waiting {wait_s}s before retry...")
                    time.sleep(wait_s)
                    continue
                print(f"[Gemini] {model} failed after retries: {exc}")
                break

    raise RuntimeError(f"All Gemini models failed. Last error: {last_error}")


# --------------------------------------------------------------------------
# 3. TEXT-ON-IMAGE OVERLAY (The Loyal Paw visual identity)
# --------------------------------------------------------------------------
def overlay_title(image_path, title, out_path="post_ready.jpg"):
    ensure_font()
    img = Image.open(image_path).convert("RGB")
    W, H = img.size

    gradient = Image.new("L", (1, H), 0)
    for y in range(H):
        gradient.putpixel((0, y), int(255 * max(0, (y - H * 0.52) / (H * 0.48))))
    gradient = gradient.resize((W, H))
    black = Image.new("RGB", (W, H), (0, 0, 0))
    img = Image.composite(black, img, gradient.point(lambda p: int(p * 0.68)))

    draw = ImageDraw.Draw(img)
    font_size = int(W * 0.062)
    try:
        font = ImageFont.truetype(FONT_PATH, font_size)
    except OSError:
        font = ImageFont.load_default()

    wrapped = textwrap.fill(title, width=22)
    bbox = draw.multiline_textbbox((0, 0), wrapped, font=font, align="center", spacing=10)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    x, y = (W - tw) // 2, H - th - int(H * 0.10)
    draw.multiline_text((x + 2, y + 2), wrapped, font=font, fill=(0, 0, 0), align="center", spacing=10)
    draw.multiline_text((x, y), wrapped, font=font, fill=BRAND["cream"], align="center", spacing=10)

    img.save(out_path, quality=92)
    return out_path


# --------------------------------------------------------------------------
# 4. FULL POST BUILDER
# --------------------------------------------------------------------------
def build_post():
    plan = todays_plan()
    day = _today()

    caption_full = generate_caption(plan["topic"], plan["format"])
    title_line = caption_full.splitlines()[0].strip()

    img_path, photographer, photo_url = fetch_image(plan["image_query"])
    final_img = overlay_title(img_path, title_line)

    music = random.choice(MUSIC_CREDITS)
    final_caption = f"{caption_full}\n\n🎵 {music}\n@topfans"

    if day in PRODUCT_CTA_DAYS and PRODUCT_LINK:
        final_caption += f"\n\n🐾 Want the full guide? {PRODUCT_LINK}"

    return {
        "image_path": final_img,
        "caption": final_caption,
        "photo_credit": f"Photo by {photographer} on Pexels — {photo_url}",
        "topic": plan["topic"],
        "format": plan["format"],
    }


# --------------------------------------------------------------------------
# 5. AUTO-PUBLISH TO FACEBOOK PAGE (official Graph API)
# --------------------------------------------------------------------------
def post_to_facebook(page_id, page_access_token, image_path, caption):
    url = f"https://graph.facebook.com/v21.0/{page_id}/photos"
    with open(image_path, "rb") as img_file:
        r = requests.post(
            url,
            data={"caption": caption, "access_token": page_access_token, "published": "true"},
            files={"source": img_file},
            timeout=45,
        )
    if not r.ok:
        raise RuntimeError(f"Facebook API Error {r.status_code}: {r.text}")
    return r.json()


# --------------------------------------------------------------------------
if __name__ == "__main__":
    post = build_post()
    print("FORMAT:", post["format"], "| TOPIC:", post["topic"])
    print("\nCAPTION:\n", post["caption"])
    print("\nIMAGE FILE:", post["image_path"])
    print("CREDIT:", post["photo_credit"])

    if FB_PAGE_ID and FB_PAGE_TOKEN:
        result = post_to_facebook(FB_PAGE_ID, FB_PAGE_TOKEN, post["image_path"], post["caption"])
        print("\nPublished to Facebook:", result)
    else:
        print("\n(FB_PAGE_ID / FB_PAGE_TOKEN not set — post built but not auto-published.)")
