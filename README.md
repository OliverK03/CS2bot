# CS2 AI Chatbot

A lightweight Python chatbot for **Counter-Strike 2** that reads live `[ALL]` match chat from `console.log`, generates short, context-aware replies via the **Google Gemini API** (`gemini-3.5-flash-lite`), and sends them in-game using a CS2 config trigger (`ai_reply.cfg`).

---

## Features

* **Live `console.log` Tailer:** Watches CS2's `[ALL]` chat in real time, stripping `[DEAD]` tags and Steam Unicode direction marks while ignoring your own manual messages and bot auto-replies.
* **Per-Player & Match Memory:** Tracks the last 10 exchanges per player alongside the last 25 global match chat lines so replies stay relevant to ongoing banter.
* **Anti-Repetition & Burst Protection:**
  * Prevents repeating opening words from recent replies.
  * Collapses rapid chat bursts so the bot only answers the newest message instead of firing delayed chains.
  * Drops stale messages older than `MAX_MESSAGE_AGE_SEC` (default `8s`).
* **Chat-Safe Output:** Strips stray HTML/XML tags, quotes, semicolons, newlines, and broken Unicode graphic emojis while preserving classic chat emoticons and kaomoji.
* **Session JSON Logging:** Saves incoming chat and bot replies to `chat_history.json` during a session and automatically resets the file on restart.
* **Environment-Based Config:** Keeps your API key, in-game name, CS2 path, and custom `SYSTEM_PROMPT` out of source control via `.env`.

---

## Installation

1. **Clone the repository:**
   ```bash
   git clone [https://github.com/OliverK03/CS2_AI_chatbot.git](https://github.com/OliverK03/CS2_AI_chatbot.git)
   cd CS2_AI_chatbot
   ```

2. **Create and activate a virtual environment (optional but recommended):**
   ```bash
   python -m venv .venv
   .venv\Scripts\activate
   ```

3. **Install dependencies:**
   ```bash
   pip install google-genai python-dotenv pydirectinput
   ```

---

## Configuration

### 1. Set Up `.env`

Copy `.env.example` to `.env`:
```bash
copy .env.example .env
```

Edit `.env` with your values:
```env
GEMINI_API_KEY=your_gemini_api_key_here
YOUR_IN_GAME_NAME=YourExactCS2Name
CS2_PATH=C:\Program Files (x86)\Steam\steamapps\common\Counter-Strike Global Offensive\game\csgo
MODEL_ID=gemini-3.5-flash-lite
SYSTEM_PROMPT="You are a playful CS2 all-chat player. Keep replies short (1-5 words)."
```

### 2. Configure CS2 Launch Options & Keybind

1. **Steam Launch Options:**
   * Open **Steam** -> right-click **Counter-Strike 2** -> **Properties** -> **General**.
   * Add the following to **Launch Options**:
     ```text
     -condebug -conclearlog +exec autoexec.cfg
     ```
   * `-condebug` writes console output (including `[ALL]` chat) to `game\csgo\console.log`.
   * `-conclearlog` clears old log entries each time CS2 starts.

2. **Bind the Trigger Key in CS2:**
   * By default, `cs2_bot.py` writes `say "<reply>"` to `game\csgo\cfg\ai_reply.cfg` and presses `alt`.
   * Add this bind to your `autoexec.cfg` (or run it in the CS2 developer console):
     ```cfg
     bind "alt" "exec ai_reply"
     ```
   *(If you already use `Alt` in-game, change the key in both your CS2 bind and `pydirectinput.press(...)` in `cs2_bot.py`.)*

---

## Usage

1. Start **Counter-Strike 2** and join a match.
2. Run the bot script:
   ```bash
   python cs2_bot.py
   ```
3. Once `console.log` is detected, the terminal will display:
   ```text
   Reset chat history file: ...\chat_history.json
   Listening to CS2 match chat...
   ```

---

## Project Structure

```text
CS2_AI_chatbot/
├── cs2_bot.py        # Main chat watcher, Gemini client, and CS2 trigger script
├── .env.example      # Template for environment variables
├── .gitignore        # Excludes .env, chat_history.json, ai_reply.cfg, and venv
└── README.md         # Setup and usage documentation
```

---

## Troubleshooting

* **Stuck on `Waiting for CS2 console.log...`:**
  * Verify `CS2_PATH` in `.env` points to the exact `...\Counter-Strike Global Offensive\game\csgo` folder on the drive where CS2 is installed (not `...\game\csgo\cfg`).
  * Ensure `-condebug` is added to CS2's Steam launch options and you have joined a match or server.
* **`Missing GEMINI_API_KEY` or `Missing SYSTEM_PROMPT`:**
  * Confirm `.env` exists in the same folder as `cs2_bot.py` and contains non-empty values for both variables.

---

## Disclaimer

This tool automates chat messages using CS2's built-in `-condebug` log and config execution (`exec ai_reply`). Use responsibly, keep replies respectful, and follow Valve's server rules and terms of service.
