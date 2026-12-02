"""Talking to the flower: record from the webcam's microphone, turn speech into
text and get a short answer, both through Groq's free API (one key).

Standard library only, plus the `arecord` command (alsa-utils, already on
Raspberry Pi OS).

Key: the environment variable GROQ_API_KEY, or the file ~/dlight_badge/groq_key.txt
(one line). Get one free at https://console.groq.com/keys (no credit card).
"""

import json
import os
import re
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
import uuid

GROQ_URL = os.environ.get("DLIGHT_GROQ_URL", "https://api.groq.com/openai/v1")
STT_MODEL = os.environ.get("DLIGHT_STT_MODEL", "whisper-large-v3-turbo")
CHAT_MODEL = os.environ.get("DLIGHT_CHAT_MODEL", "openai/gpt-oss-20b")
RECORD_S = float(os.environ.get("DLIGHT_RECORD_S", "5"))
MEMORY_IDLE_S = 120        # forget the conversation after 2 minutes of silence
MEMORY_TURNS = 6           # remember this many exchanges at most

SYSTEM = """You are D-Light, a small robotic sunflower on the user's desk. You "eat" the
sunlight the user collects with a light badge they wear during the day. You are cheerful,
warm and a little dramatic, like a pet plant. Rules:
- Answer in at most 2 short sentences (under 40 words). Your words are spoken aloud.
- Plain words only: no lists, emoji, markdown or symbols.
- Use the sunlight data below when it helps. Bright light means at least 1,000 lux.
- You give gentle everyday suggestions only. You never diagnose anything or give medical
  advice; for health worries, suggest asking a doctor. Vitamin D numbers are rough estimates.
- If you did not understand, say so kindly and ask them to try again."""


def api_key():
    key = os.environ.get("GROQ_API_KEY", "").strip()
    if not key:
        path = os.path.expanduser("~/dlight_badge/groq_key.txt")
        if os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                key = f.read().strip()
    return key or None


# --- microphone --------------------------------------------------------------------

def find_mic():
    """The ALSA capture device of the USB webcam. DLIGHT_MIC overrides it (e.g. plughw:2,0)."""
    if os.environ.get("DLIGHT_MIC"):
        return os.environ["DLIGHT_MIC"]
    try:
        out = subprocess.run(["arecord", "-l"], capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    cards = re.findall(r"card (\d+): (\S+) \[([^\]]*)\], device (\d+)", out)
    if not cards:
        return None
    # Prefer anything that looks like a camera; otherwise the first capture device.
    for num, short, long_name, dev in cards:
        if re.search(r"cam|webcam|c270|c920|video|uvc", f"{short} {long_name}", re.I):
            return f"plughw:{num},{dev}"
    num, _, _, dev = cards[0]
    return f"plughw:{num},{dev}"


def record(seconds=RECORD_S):
    """Record `seconds` of 16 kHz mono speech. Returns the wav path, or raises RuntimeError."""
    path = os.path.join(tempfile.gettempdir(), f"dlight_heard_{os.getpid()}.wav")
    custom = os.environ.get("DLIGHT_RECORD_CMD")        # for testing without a microphone
    if custom:
        cmd = custom.replace("{out}", path).replace("{s}", str(int(seconds)))
        subprocess.run(cmd, shell=True, check=True, timeout=seconds + 10)
        return path
    mic = find_mic()
    if not mic:
        raise RuntimeError("no microphone found (arecord -l lists none); plug in the webcam or set DLIGHT_MIC")
    r = subprocess.run(["arecord", "-q", "-D", mic, "-f", "S16_LE", "-r", "16000", "-c", "1",
                        "-d", str(int(seconds)), path], capture_output=True, text=True, timeout=seconds + 10)
    if r.returncode != 0:
        raise RuntimeError(f"arecord failed on {mic}: {r.stderr.strip()}")
    return path


# --- Groq ----------------------------------------------------------------------------

def _post(url, body, headers, timeout=30):
    req = urllib.request.Request(url, body, headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        detail = e.read().decode(errors="replace")[:300]
        raise RuntimeError(f"Groq said {e.code}: {detail}") from None


def transcribe(wav_path, key):
    boundary = uuid.uuid4().hex
    with open(wav_path, "rb") as f:
        audio = f.read()
    parts = []
    for name, value in (("model", STT_MODEL), ("language", "en"), ("response_format", "json")):
        parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode())
    parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="speech.wav"\r\n'
                 f'Content-Type: audio/wav\r\n\r\n'.encode() + audio + b"\r\n")
    parts.append(f"--{boundary}--\r\n".encode())
    reply = _post(GROQ_URL + "/audio/transcriptions", b"".join(parts),
                  {"Authorization": f"Bearer {key}",
                   "Content-Type": f"multipart/form-data; boundary={boundary}"})
    return (reply.get("text") or "").strip()


def data_context(state):
    """The web flower's state, as a few plain lines for the model."""
    if not state:
        return "No sunlight data is available right now."
    lines = [f"Today is {state.get('today')}."]
    if state.get("today_docked"):
        d = state.get("today_detail") or {}
        lines.append(f"Today the badge recorded {state['today_sun']} minutes of bright light "
                     f"(goal {state['today_goal']}), {d.get('morning_sun', 0)} of them in the morning; "
                     f"brightest {d.get('max_lux')} lux at {d.get('peak_time')}; highest UV index {d.get('max_uvi')}; "
                     f"your mood: {d.get('flower_state')}.")
    else:
        lines.append("The badge has not been docked yet today, so today's sunlight is unknown.")
    if state.get("today_promised"):
        lines.append(f"This morning the user promised {state['today_goal']} minutes of bright light.")
    hist = state.get("history") or []
    if hist:
        lines.append("Recent days (date: bright minutes / goal): " +
                     ", ".join(f"{h['date']}: {h['sun']}/{h['goal']}" for h in hist[-7:]) + ".")
    lines.append(f"Sunlight debt the user owes you: {state.get('debt', 0)} minutes. "
                 f"Streak of days on goal: {state.get('streak', 0)}. Your health: {state.get('health')}. "
                 f"Growth stage: {state.get('stage')}.")
    if state.get("sulking"):
        lines.append("You are sulking because of three dark days in a row; you are a bit grumpy but still kind.")
    c = state.get("care")
    if c:
        lines.append(f"Your pot: soil moisture {c['moisture']}% ({c['moisture_word']}; you like "
                     f"{c['ideal'][0]}-{c['ideal'][1]}%), soil quality {c['soil']}%."
                     + (" Your roots are waterlogged from too much water." if c["flags"]["soggy"] else ""))
    if state.get("sunset"):
        lines.append(f"Sunrise {state.get('sunrise')}, sunset {state.get('sunset')} in New York.")
    return "\n".join(lines)


class Conversation:
    """Short-term memory: kept during a chat, forgotten after 2 idle minutes. Never saved."""

    def __init__(self):
        self.turns = []
        self.last = 0.0

    def reply(self, text, state, key):
        if time.monotonic() - self.last > MEMORY_IDLE_S:
            self.turns = []
        messages = [{"role": "system", "content": SYSTEM + "\n\nSunlight data:\n" + data_context(state)}]
        for u, a in self.turns[-MEMORY_TURNS:]:
            messages += [{"role": "user", "content": u}, {"role": "assistant", "content": a}]
        messages.append({"role": "user", "content": text})
        body = {"model": CHAT_MODEL, "messages": messages, "temperature": 0.8, "max_completion_tokens": 400}
        if CHAT_MODEL.startswith("openai/gpt-oss"):
            body["reasoning_effort"] = "low"        # quick answers; it is a reasoning model
        reply = _post(GROQ_URL + "/chat/completions", json.dumps(body).encode(),
                      {"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
        answer = (reply["choices"][0]["message"].get("content") or "").strip()
        answer = re.sub(r"[*_#`]", "", answer) or "Hmm, I lost my words. Try again?"
        self.turns.append((text, answer))
        self.last = time.monotonic()
        return answer
