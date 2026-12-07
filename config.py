"""Everything you are likely to change lives here."""
import os

# --- Channel identity -------------------------------------------------------
NICHE = "mind-blowing space and science facts"
LANGUAGE = "English"

# edge-tts voice. List all voices with:  edge-tts --list-voices
# Examples: en-US-AndrewNeural, en-US-AriaNeural, en-GB-RyanNeural,
#           ar-AE-HamdanNeural, es-ES-AlvaroNeural, hi-IN-MadhurNeural
VOICE = "en-US-AndrewNeural"
VOICE_RATE = "+8%"  # slightly faster reads better on Shorts

# --- Video ------------------------------------------------------------------
TARGET_SECONDS = 40       # target spoken length (Shorts allow up to 3 min)
SECONDS_PER_CLIP = 4      # how often the stock footage changes
CAPTION_WORDS_PER_LINE = 3
CAPTION_FONT = "DejaVu Sans"  # installed on the GitHub runner via fonts-dejavu-core

# --- YouTube ----------------------------------------------------------------
# "public" is ignored (forced to private) by YouTube for API projects that
# have not passed Google's audit. See README, "Known catches".
PRIVACY = os.environ.get("YT_PRIVACY", "public")
CATEGORY_ID = "27"  # 27 = Education, 28 = Science & Technology, 24 = Entertainment

# --- AI text model (Gemini free tier) ---------------------------------------
# Model names get retired over time. Override with the GEMINI_MODEL env var
# (or repo variable) if you ever get a 404.
# Tried in order; if one is overloaded (503) the next is used.
GEMINI_MODELS = [m for m in (os.environ.get("GEMINI_MODEL"),
                             "gemini-flash-latest",
                             "gemini-flash-lite-latest",
                             "gemini-2.5-flash",
                             "gemini-2.5-flash-lite") if m]
