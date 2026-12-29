"""
================================================================================
THE LOYAL PAW — DOG/PET LOVERS FACEBOOK AI CONTENT AUTOMATION SYSTEM
================================================================================
Builds a complete, ready-to-publish Facebook post end to end, following a
7-day content calendar that rotates both the TOPIC and the POST FORMAT
(reflection / humor / tip / quote / engagement-question), so nothing feels
repetitive even though it runs fully automatically every day.

Runs for FREE in the cloud via GitHub Actions (see .github/workflows/daily_post.yml).
No PC needed — set up entirely from a phone browser.

--------------------------------------------------------------------------------
WHAT YOU NEED (all free):
--------------------------------------------------------------------------------
  1. Pexels API key   -> https://www.pexels.com/api/            (copyright-free photos)
  2. Gemini API key   -> https://aistudio.google.com/apikey     (free tier)
  3. (optional, auto-posting) Facebook Page Access Token with
     pages_manage_posts -> https://developers.facebook.com/
  4. (optional) PRODUCT_LINK — your Gumroad/Payhip link for the thing you're
     selling (e.g. a Puppy Training Guide PDF). Only gets mentioned on the
     Wednesday "tip" post, so it never feels spammy.
================================================================================
"""

import os
import random
import textwrap
from datetime import datetime, timezone
import requests
from PIL import Image, ImageDraw, ImageFont


# --------------------------------------------------------------------------
# CONFIG
# --------------------------------------------------------------------------
PEXELS_API_KEY = os.environ.get("PEXELS_API_KEY", "")
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")
GEMINI_MODEL = "gemini-3.8-flash"  # Google's recommended free-tier text model (Dec 2026)
                                     # check https://ai.google.dev/gemini-api/docs/models if this changes

FB_PAGE_ID = os.environ.get("FB_PAGE_ID", "")
FB_PAGE_TOKEN = os.environ.get("FB_PAGE_TOKEN", "")
PRODUCT_LINK = os.environ.get("PRODUCT_LINK", "")  # e.g. your Gumroad Puppy Training Guide link

FONT_PATH = "Poppins-ExtraBold.ttf"  # download from Google Fonts — rounder/friendlier than
                                        # a prayer-page serif, fits a pet-brand tone better

BRAND = {
    "name": "The Loyal Paw",
    "accent": (224, 152, 75),    # #E0984B warm amber
    "forest": (59, 82, 73),      # #3B5249 deep forest green
    "cream": (250, 243, 232),    # #FAF3E8
}

# --------------------------------------------------------------------------
# 7-DAY CONTENT CALENDAR — each day has its own TOPIC *and* FORMAT, so the
# week never feels like the same post reworded.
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

# Only mention the product on the one day it fits naturally (the tip post) —
# every other day stays pure engagement, which is also what keeps organic
# reach and monetization eligibility healthy.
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
Line 1: a title naming the tip clearly (e.g. "One Trick That Stops Leash Pulling").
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
End with a clear call-to-action, e.g. "Tag a friend whose dog does this 👇\"""",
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


# --------------------------------------------------------------------------
# 1. IMAGE SOURCING (Pexels — free for commercial use)
# --------------------------------------------------------------------------
def fetch_image(query, out_path="background.jpg"):
    if not PEXELS_API_KEY:
        raise RuntimeError("Set PEXELS_API_KEY first.")
    url = "https://api.pexels.com/v1/search"
    headers = {"Authorization": PEXELS_API_KEY}
    params = {"query": query, "orientation": "landscape", "per_page": 15}
    r = requests.get(url, headers=headers, params=params, timeout=15)
    r.raise_for_status()
    results = r.json().get("photos", [])
    if not results:
        raise ValueError(f"No Pexels results for query: {query!r}")
    photo = random.choice(results[:6])  # some variety instead of always the #1 result
    img_bytes = requests.get(photo["src"]["large2x"], timeout=15).content
    with open(out_path, "wb") as f:
        f.write(img_bytes)
    return out_path, photo["photographer"], photo["url"]


# --------------------------------------------------------------------------
# 2. CAPTION WRITING — Gemini free tier (REST API, no extra SDK needed)
# --------------------------------------------------------------------------
def generate_caption(topic, fmt):
    if not GEMINI_API_KEY:
        raise RuntimeError("Set GEMINI_API_KEY first (free key: https://aistudio.google.com/apikey)")

    url = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent"
    prompt = f"""Write a short Facebook post for "The Loyal Paw", a page for dog/pet lovers,
about this topic: "{topic}"

{FORMAT_INSTRUCTIONS[fmt]}

Rules:
- Audience: general English-speaking international dog owners (not any one
  country's slang).
- Wording must be entirely original — never copy lines from existing posts,
  quotes, or published text.
- No quotation marks anywhere in the output.
- Warm, conversational, plain language — nothing clichéd or stiff."""

    payload = {"contents": [{"parts": [{"text": prompt}]}]}
    r = requests.post(url, params={"key": GEMINI_API_KEY}, json=payload, timeout=30)
    r.raise_for_status()
    data = r.json()
    return data["candidates"][0]["content"]["parts"][0]["text"].strip()


# --------------------------------------------------------------------------
# 3. TEXT-ON-IMAGE OVERLAY (The Loyal Paw visual identity)
# --------------------------------------------------------------------------
def overlay_title(image_path, title, out_path="post_ready.jpg"):
    img = Image.open(image_path).convert("RGB")
    W, H = img.size

    gradient = Image.new("L", (1, H), 0)
    for y in range(H):
        gradient.putpixel((0, y), int(255 * max(0, (y - H * 0.55) / (H * 0.45))))
    gradient = gradient.resize((W, H))
    black = Image.new("RGB", (W, H), (0, 0, 0))
    img = Image.composite(black, img, gradient.point(lambda p: int(p * 0.65)))

    draw = ImageDraw.Draw(img)
    font_size = int(W * 0.065)
    try:
        font = ImageFont.truetype(FONT_PATH, font_size)
    except OSError:
        font = ImageFont.load_default()

    wrapped = textwrap.fill(title, width=22)
    bbox = draw.multiline_textbbox((0, 0), wrapped, font=font, align="center")
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    x, y = (W - tw) // 2, H - th - int(H * 0.10)
    draw.multiline_text((x, y), wrapped, font=font, fill=BRAND["cream"], align="center")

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
# 5. OPTIONAL: auto-publish to your Facebook Page (official Graph API)
# --------------------------------------------------------------------------
def post_to_facebook(page_id, page_access_token, image_path, caption):
    url = f"https://graph.facebook.com/v19.0/{page_id}/photos"
    with open(image_path, "rb") as img_file:
        r = requests.post(
            url,
            data={"caption": caption, "access_token": page_access_token, "published": True},
            files={"source": img_file},
            timeout=30,
        )
    r.raise_for_status()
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
