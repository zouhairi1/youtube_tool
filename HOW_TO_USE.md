# How to use the Nerd Uncovered script tool

## Start the app

1. Open the folder `C:\Users\DELL\Desktop\tool_youtube`.
2. **Double-click `start_app.bat`**. A black window opens. **Keep it open**, because it is the app's engine.
3. Your browser opens **http://localhost:8501** (if it doesn't, type that address yourself).
4. To stop the app, close the black window.

> **You do NOT need Claude Code open.** The app calls Claude by itself through your Pro plan.
> Your PC must be on, connected to the internet, and logged in to Claude Code (it already is).

---

## First test (about 15 minutes)

| Step | Where | What to do |
|---|---|---|
| 1 | 🎌 **Anime** | Check the anime you want (JJK, One Piece, Black Clover, Dragon Ball) |
| 2 | 📺 **Channels** | Click **🔎 Find new channels**, then **➕ Add** the good ones (especially Black Clover and Dragon Ball) |
| 3 | 🏠 **Today** | Click **🔄 Refresh channels + find topics** (the first time with new channels is slow: up to 30 to 60 min) |
| 4 | 🔍 **Topics** | Look at the list. **❌ Skip** the bad topics, and click **✍️ Write** on one good topic (1 to 3 min) |
| 5 | 📄 **Scripts** | Read the script, the fact check (red ❌ / orange ⚠️ = check these!), the visual plan and the pinned comment |
| 6 | 📄 **Scripts** | Choose a title, edit the text if needed, then click **✅ Approve**, or **❌ Reject → choose why** |
| 7 | 🏠 **Today** | Click **✍️ Generate** for the rest of today's scripts |

Every approved script (with your edits) and every reject reason **teaches Claude** for the next scripts.

---

## Every day

**Automatic (recommended):** ⚙️ **Settings → 🤖 Daily automatic run → choose a time → ✅ Turn on**.
Every day at that time, Windows refreshes the channels, writes your scripts and sends them to Telegram,
even if the app is closed. Then you only:
1. Open the app → 📄 **Scripts** → check ⚠️ facts → **✅ Approve** or **❌ Reject**
2. Record your Short → click **🎬 Used**

**Manual:** 🏠 **Today → 🚀 Do everything now**.

---

## Telegram (get the scripts on your phone, free)

1. In Telegram, search **@BotFather** → send `/newbot` → choose a name → it gives you a **token**
   (like `123456:ABC...`).
2. Open your new bot and send it any message (for example "hi").
3. In your browser, open `https://api.telegram.org/bot<YOUR_TOKEN>/getUpdates`
   and look for `"chat":{"id": 123456789` → that number is your **chat id**.
4. In the app: ⚙️ **Settings → 📱 Telegram** → paste the token and chat id → **💾 Save** → **📨 Send a test message**.

---

## Other useful things

- 📄 Scripts → bottom: **➕ Add one of my own scripts**, for scripts you wrote yourself. The topic is never suggested again.
- 📈 **Stats**: which anime, topic types and hooks get you the most views.
- ⚙️ **Settings**: scripts per day, Claude Sonnet/Opus, skip live action, avoid words, max video age.
- To change the writing style, edit **`prompts/master_prompt.md`**.
- Every script is also saved as a file in **`exports\<date>\`**.
- Logs of the automatic run are in **`data\logs\`**.

## If something goes wrong

| Problem | Fix |
|---|---|
| Page doesn't open | Is the black window still open? Double-click `start_app.bat` again |
| "No new topics" | 🏠 Today → 🔄 Refresh, or add channels |
| Writer says Claude failed | Your Pro limit may be reached: Gemini takes over automatically, or try later |
| A topic is skipped with "SKIP: ..." | Claude couldn't verify the facts or the topic is already covered. The next topic is used |
| Refresh is very slow | YouTube is blocking subtitles, so Whisper is reading the audio. It's normal for new channels |
