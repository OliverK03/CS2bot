from collections import defaultdict, deque
import json
import os
import re
import time
from dotenv import load_dotenv
from google import genai
from google.genai import types
import pydirectinput

load_dotenv()

# --- CONFIGURATION ---
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
YOUR_IN_GAME_NAME = os.getenv("YOUR_IN_GAME_NAME", "").strip()
CS2_PATH = os.getenv(
    "CS2_PATH",
    r"C:\Program Files (x86)\Steam\steamapps\common\Counter-Strike Global Offensive\game\csgo",
).strip()
MODEL_ID = os.getenv("MODEL_ID", "gemini-3.5-flash-lite").strip()
SYSTEM_PROMPT = os.getenv("SYSTEM_PROMPT", "").strip()

if not GEMINI_API_KEY:
    raise ValueError("Missing GEMINI_API_KEY. Set it in your .env file before running.")

if not SYSTEM_PROMPT:
    raise ValueError("Missing SYSTEM_PROMPT. Set it in your .env file before running.")

MAX_PLAYER_EXCHANGES = 10   # Remember last 10 exchanges per player
MAX_GLOBAL_CHAT_LINES = 25  # Remember last 25 chat lines in the match
MAX_REPLY_CHARS = 120       # Safe ceiling for CS2 chat box
MAX_SAVED_JSON_LINES = 2000 # Cap JSON file size (set to None for unlimited)
MAX_MESSAGE_AGE_SEC = 8     # Skip replying if a message is older than this

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
HISTORY_FILE = os.path.join(BASE_DIR, "chat_history.json")
LOG_FILE = os.path.join(CS2_PATH, "console.log")
REPLY_CFG = os.path.join(CS2_PATH, "cfg", "ai_reply.cfg")

client = genai.Client(api_key=GEMINI_API_KEY)
pydirectinput.PAUSE = 0.05

# Memory structures
recent_bot_replies = set()
player_threads = defaultdict(lambda: deque(maxlen=MAX_PLAYER_EXCHANGES))
player_msg_counts = defaultdict(int)
recent_chat = deque(maxlen=MAX_GLOBAL_CHAT_LINES)
bot_recent_outputs = deque(maxlen=6)
all_chat_history = []

# Strip standalone Unicode graphic emojis while preserving kaomoji symbols
UNICODE_EMOJI_RE = re.compile(
    "["
    "\U0001F300-\U0001F4A4"
    "\U0001F4A6-\U0001F9FF"
    "\U0001FA00-\U0001FAFF"
    "\u2600-\u2660"
    "\u2662-\u26FF"
    "\u2700-\u27BF"
    "]+",
    flags=re.UNICODE,
)


def save_history():
    try:
        data_to_save = all_chat_history
        if MAX_SAVED_JSON_LINES is not None:
            data_to_save = all_chat_history[-MAX_SAVED_JSON_LINES:]

        tmp_file = HISTORY_FILE + ".tmp"
        with open(tmp_file, "w", encoding="utf-8") as f:
            json.dump(data_to_save, f, ensure_ascii=False, indent=2)
        os.replace(tmp_file, HISTORY_FILE)
    except Exception as e:
        print(f"Failed to save chat history JSON: {e}")


def reset_history():
    all_chat_history.clear()
    try:
        if os.path.exists(HISTORY_FILE):
            os.remove(HISTORY_FILE)
        save_history()
        print(f"Reset chat history file: {HISTORY_FILE}")
    except Exception as e:
        print(f"Failed to reset chat history JSON: {e}")


def record_json_entry(speaker, message, source="player"):
    entry = {
        "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
        "speaker": speaker,
        "source": source,  # "player", "self", or "bot"
        "message": message,
    }
    all_chat_history.append(entry)
    save_history()


def is_own_message(raw_line, player):
    bot_name = YOUR_IN_GAME_NAME.strip().lower()
    if not bot_name:
        return False
    return bot_name in player.lower() or bot_name in raw_line.lower()


def remember_message(player, message):
    player_msg_counts[player] += 1
    recent_chat.append(f"{player}: {message}")
    player_threads[player].append([message, None])
    record_json_entry(player, message, source="player")


def clean_reply_text(text):
    cleaned = (text or "").strip()
    cleaned = re.sub(r"</?[a-zA-Z0-9_-]+/?>", "", cleaned).strip()
    cleaned = UNICODE_EMOJI_RE.sub("", cleaned).strip()
    cleaned = cleaned.replace('"', "").replace(";", "").replace("\n", " ")
    cleaned = re.sub(r"\s{2,}", " ", cleaned)
    return cleaned[:MAX_REPLY_CHARS].strip()


def get_ai_reply(player, message):
    count = player_msg_counts[player]
    past_exchanges = list(player_threads[player])[:-1]

    if past_exchanges:
        history_lines = []
        for idx, (old_msg, old_reply) in enumerate(past_exchanges, start=1):
            entry = f"#{idx} {player} said: {old_msg}"
            if old_reply:
                entry += f" -> You replied: {old_reply}"
            history_lines.append(entry)
        player_context = (
            f"History with {player} (this is their message #{count} in this match):\n"
            + "\n".join(history_lines)
        )
    else:
        player_context = f"First message from {player} in this match."

    past_recent_lines = "\n".join(list(recent_chat)[:-1]) or "(none)"
    avoid_lines = "\n".join(f"- {r}" for r in bot_recent_outputs) or "(none yet)"

    prompt = (
        f"Earlier match chat (for context only, ignore its language):\n{past_recent_lines}\n\n"
        f"{player_context}\n\n"
        f"Your last replies (DO NOT reuse these opening words, phrasing, or joke angles):\n{avoid_lines}\n\n"
        f"=== REPLY TO THIS MESSAGE ONLY (MATCH THIS MESSAGE'S LANGUAGE) ===\n"
        f"{player}: {message}"
    )

    reply = ""
    candidate = ""

    recent_openers = {
        r.split()[0].lower().strip(".,!?")
        for r in list(bot_recent_outputs)[-3:]
        if r.split()
    }

    for _ in range(2):
        response = client.models.generate_content(
            model=MODEL_ID,
            contents=prompt,
            config=types.GenerateContentConfig(
                system_instruction=SYSTEM_PROMPT,
                max_output_tokens=120,
                temperature=1.0,
                thinking_config=types.ThinkingConfig(
                    thinking_level=types.ThinkingLevel.MINIMAL,
                ),
            ),
        )
        candidate = clean_reply_text(response.text)

        cand_opener = (
            candidate.split()[0].lower().strip(".,!?") if candidate.split() else ""
        )

        if cand_opener and cand_opener in recent_openers:
            continue

        reply = candidate
        break

    if not reply:
        reply = candidate

    if player_threads[player]:
        player_threads[player][-1][1] = reply
    recent_chat.append(f"{YOUR_IN_GAME_NAME} (you): {reply}")
    bot_recent_outputs.append(reply)
    record_json_entry(player, reply, source="bot")

    return reply


def trigger_in_game_chat(reply_text):
    if not reply_text:
        return

    with open(REPLY_CFG, "w", encoding="utf-8") as f:
        f.write(f'say "{reply_text}"\n')

    recent_bot_replies.add(reply_text.strip().lower())
    if len(recent_bot_replies) > 30:
        recent_bot_replies.clear()

    time.sleep(0.05)
    pydirectinput.press("alt")


def parse_all_chat_line(raw_line):
    if "[ALL]" not in raw_line:
        return None

    after_all = raw_line.split("[ALL]", 1)[1].strip()
    if ":" not in after_all:
        return None

    player_raw, message = after_all.split(":", 1)
    player = (
        player_raw.replace("[DEAD]", "")
        .replace("\u200e", "")
        .replace("\u200f", "")
        .strip()
    )
    message = message.strip()
    if not message:
        return None

    return after_all, player, message


def watch_chat():
    reset_history()

    print("Waiting for CS2 console.log...")
    while not os.path.exists(LOG_FILE):
        time.sleep(1)

    with open(LOG_FILE, "r", encoding="utf-8", errors="ignore") as f:
        f.seek(0, os.SEEK_END)
        print("Listening to CS2 match chat...")

        while True:
            batch_targets = []
            batch_start = time.time()

            while True:
                line = f.readline()
                if not line:
                    break

                parsed = parse_all_chat_line(line.strip())
                if not parsed:
                    continue

                after_all, player, message = parsed

                if message.lower() in recent_bot_replies:
                    continue

                if is_own_message(after_all, player):
                    recent_chat.append(f"{player} (you): {message}")
                    record_json_entry(player, message, source="self")
                    continue

                remember_message(player, message)
                print(f"[Chat] {player} (#{player_msg_counts[player]}): {message}")
                batch_targets.append((player, message, time.time()))

            if not batch_targets:
                time.sleep(0.15)
                continue

            latest_player, latest_message, msg_time = batch_targets[-1]

            if (time.time() - msg_time) > MAX_MESSAGE_AGE_SEC or (time.time() - batch_start) > MAX_MESSAGE_AGE_SEC:
                print("[Skip] Message too old to answer live.")
                continue

            try:
                reply = get_ai_reply(latest_player, latest_message)
                print(f"[AI] -> {reply}")
                trigger_in_game_chat(reply)
            except Exception as e:
                print(f"Error: {e}")


if __name__ == "__main__":
    watch_chat()