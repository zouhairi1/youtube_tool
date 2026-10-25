# YouTube Shorts Script Tool: Plan

**Channel:** [Nerd Uncovered](https://www.youtube.com/@Nerd.Uncovered)
**Niche:** 🎌 **Anime only**
**Goal:** Read the Shorts of other anime channels (in any language), find topics I have **not** covered yet, and write **up to 5 NEW English scripts per day** that are **more attractive** than the originals.

> **Golden rule:** the tool **never** gives back the transcript or a rewritten copy of it.
> Other channels are used only as **inspiration**: *which anime / which idea is trending*.
> Every script is **written from zero**, with a new angle, a stronger hook and a better structure.

---

## 1. Your choices

| Question | Your answer |
|---|---|
| Script language | English only |
| AI | Free / local AI (Ollama on your PC) |
| Interface | Small web app in the browser |
| Script contents | Title + hashtags, voiceover text |

**Your PC:** Intel UHD graphics (no NVIDIA GPU), 16 GB RAM, Python 3.11 installed. Ollama is not installed yet.
➡️ The AI will run on the **CPU**. This works, but it is slow: about **1–3 minutes per script**, so 5 scripts take about 10–15 minutes. That is fine for a daily job. (A faster free fallback is covered in section 9.)

---

## 2. How the tool works

```
 ┌──────────────────────┐      ┌──────────────────────────┐
 │ 1. MY CHANNEL        │      │ 2. OTHER CHANNELS (list) │
 │ Nerd Uncovered       │      │ any language             │
 └─────────┬────────────┘      └────────────┬─────────────┘
           │ get all my Shorts               │ get latest Shorts + views
           ▼                                 ▼
 ┌──────────────────────────────────────────────────────────┐
 │ 3. GET TRANSCRIPTS                                       │
 │  - YouTube subtitles (fast)                              │
 │  - if none → Whisper speech-to-text (on your PC)         │
 └─────────┬────────────────────────────────────────────────┘
           ▼
 ┌──────────────────────────────────────────────────────────┐
 │ 4. UNDERSTAND THE TOPIC (local AI)                       │
 │  transcript (any language) → 1 English topic sentence    │
 │  + 3–5 key facts                                         │
 └─────────┬────────────────────────────────────────────────┘
           ▼
 ┌──────────────────────────────────────────────────────────┐
 │ 5. SKIP REPEATED TOPICS                                  │
 │  compare with: my old Shorts + scripts already made      │
 │  (meaning comparison, works across languages)            │
 └─────────┬────────────────────────────────────────────────┘
           ▼
 ┌──────────────────────────────────────────────────────────┐
 │ 6. RANK TOPICS                                           │
 │  views vs channel average ("outlier" score) + recency    │
 └─────────┬────────────────────────────────────────────────┘
           ▼
 ┌──────────────────────────────────────────────────────────┐
 │ 7. WRITE MAX 5 SCRIPTS / DAY (local AI)                  │
 │  title + hook + voiceover (45–60 s) + hashtags           │
 │  written in my own words, not copied                     │
 └─────────┬────────────────────────────────────────────────┘
           ▼
 ┌──────────────────────────────────────────────────────────┐
 │ 8. WEB APP: review, edit, approve, export                │
 └──────────────────────────────────────────────────────────┘
```

---

## 3. Technologies you need

All of them are **free**.

| Part | Technology | Why |
|---|---|---|
| Language | **Python 3.11** (already installed) | Simple, and every library below is in Python |
| List channel Shorts + views | **yt-dlp** | Reads `youtube.com/@channel/shorts` without an API key |
| Get subtitles | **youtube-transcript-api** | Gets auto or manual captions in any language |
| Speech-to-text (no subtitles) | **faster-whisper** (model `small`) | Runs on CPU and understands about 100 languages |
| Audio download for Whisper | **yt-dlp** + **FFmpeg** | Downloads the audio only |
| **Script writer (main)** | **Claude** via the `claude` CLI (your Pro plan) | Won the Phase 4 test: best style, angles and facts, about 20–40 s per script, $0 extra |
| Video reader + backup writer | **Gemini** free tier (3 keys, automatic switching) | Flash-Lite reads a video in about 5 s, and Flash writes if Claude fails |
| ~~Local AI (Ollama + qwen2.5)~~ | **Removed (2026-10-25)** | Too slow on CPU (about 4–6 min per script) and it invented facts |
| Topic comparison (anti-repeat) | **sentence-transformers** with model `paraphrase-multilingual-MiniLM-L12-v2` | Compares meaning across languages: an Arabic video and an English one about the same topic match |
| Anime facts (anti-hallucination) | **Fandom wikis** (MediaWiki API) + **mwparserfromhell** | Free, no key needed. Deep lore: relatives, techniques, arcs, chapters. **Tested: works** |
| Airing season / trending | **AniList GraphQL API** | Free. Gives the anime airing this season, which get a ranking boost |
| Writer AI option B | **Google Gemini free tier** (`google-genai`) | Much better anime knowledge, about 10 s per script, free API key. We compare it with Ollama |
| Database | **SQLite** (built into Python) | One file, no server |
| Web app | **Streamlit** | A web page written in pure Python, no HTML/JS needed |
| Daily automatic run (optional) | **Windows Task Scheduler** | Runs the job every morning |

### Install list (later, when we build it)
```
1. Ollama for Windows  → https://ollama.com/download
   ollama pull qwen2.5:7b
   ollama pull qwen2.5:3b
2. FFmpeg              → winget install Gyan.FFmpeg
3. Python packages:
   pip install yt-dlp youtube-transcript-api faster-whisper ollama
               sentence-transformers streamlit pandas requests
```

**Disk space needed:** about 8 GB (AI models + Whisper).

---

## 4. Project folder structure

```
tool_youtube/
├── PLAN.md                  ← this file
├── app.py                   ← Streamlit web app (start here)
├── config.yaml              ← settings (my channel, scripts per day, AI model…)
├── data/
│   ├── tool.db              ← SQLite database
│   └── audio_tmp/           ← temporary audio for Whisper (auto-deleted)
├── core/
│   ├── youtube.py           ← list Shorts + views (yt-dlp)
│   ├── transcripts.py       ← subtitles + Whisper fallback
│   ├── llm.py               ← talk to Ollama
│   ├── topics.py            ← transcript → English topic + facts
│   ├── dedup.py             ← "did I already cover this?" check
│   ├── ranking.py           ← choose the best topics
│   └── scripts.py           ← write the final scripts
├── prompts/
│   ├── topic_extract.txt    ← prompt: summarize a video's topic
│   └── script_write.txt     ← prompt: write a Short script (my style)
└── exports/
    └── 2026-10-24/          ← one .md file per script, per day
```

---

## 5. Database (what we store)

| Table | Content |
|---|---|
| `channels` | url, name, language, is_mine (yes/no), active |
| `videos` | video_id, channel, title, views, upload date, duration |
| `transcripts` | video_id, language, text, source (subtitles / whisper) |
| `topics` | video_id, English topic, key facts, embedding (meaning vector) |
| `scripts` | date, topic, title, hook, voiceover, hashtags, status (new / approved / used / rejected) |

Data is saved, so a video is only downloaded and analyzed **once**.

---

## 6. Web app pages (Streamlit)

1. **📺 Channels**
   - My channel (fixed): button "Refresh my Shorts"
   - Add or remove other channels (paste a link). Each one shows its language, number of Shorts and last check
2. **🔍 Topics found**
   - Table of new topics: source channel, views, outlier score, "similar to my video X?" 
   - Buttons: ✅ use / ❌ skip forever
3. **✍️ Generate**
   - Button: "Generate today's scripts" (max 5, you can set the number)
   - Progress bar (because CPU AI is slow)
4. **📄 Scripts**
   - Each script: **Title**, **Hook**, **Voiceover**, **Hashtags**, word count, estimated seconds
   - Edit in place, "Regenerate", "Mark as used", "Copy" and "Export .md"
5. **🎌 Anime checklist**
   - ☑ Jujutsu Kaisen  ☑ One Piece  ☑ Black Clover  ☑ Dragon Ball
   - Check or uncheck the anime you want to work on. Only checked anime are used to find topics and write scripts
   - "+ Add anime" button (name + aliases such as "JJK" and "Gojo", so videos in any language are matched)
   - Each anime shows how many scripts were made for it, so you keep a balance
6. **⚙️ Settings**
   - Scripts per day, AI model, similarity threshold, how many Shorts per channel to check

---

## 7. Important rules (logic)

### Anti-repeat (skip repeated content)
- Each topic is turned into a "meaning vector" (embedding).
- If the similarity with **any of my old Shorts** or **any script already made** is **≥ 0.80**, the topic is skipped.
- When several competitor videos cover the same topic, they are grouped into one topic and the facts from all of them are combined.
- You can change the 0.80 value in Settings.

### Ranking (which topics are best)
- **Outlier score** = video views ÷ that channel's median views. A score above 2 means the video did much better than usual for that channel, which is a strong topic.
- Newer videos get a small bonus.
- The top 5 topics that are not repeats are used.

### Script format (target: 55–60 seconds ≈ 160–190 words, your real length)
```
TITLE:     (max 60 characters, curiosity)
VOICEOVER: ONE paragraph in the Nerd Uncovered style (see below);
           the first sentence is the hook
HASHTAGS:  #shorts #anime + anime name + 3–4 topic hashtags
```

### My style (learned from my 3 example scripts)
The full rules and examples are in `prompts/style_examples.md`. In short:
- Start with **"[Anime] fans realized / keep asking / This [Anime] fan mentioned…"** followed by a **bold claim**
- **One paragraph**, "!" on almost every sentence, **CAPS on 1–2 key words** per sentence
- Spoken connectors: *"Think about it!"*, *"You know what else…?"*, *"There's one catch, though!"*, *"But don't twist it,"*
- **Deep canon details** (names, attacks, places, newest arc), each fact bigger than the last
- **Twist** near the end, then **question + "Tell me in the comments!"** or a one-line punchline
- Three script types: **theory / what-if**, **character analysis**, **count / list**

Automatic style check after writing: word count 160–190, starts with "[Anime] fan(s)", has a twist line and an ending question or punchline. If the check fails, the script is rewritten.

### NEW scripts, not copies (most important rule)
The transcript is **never** shown to you and **never** sent to the writing AI. It is used in only one place:

```
competitor transcript ──► AI "reader" ──► { anime: "Jujutsu Kaisen",
  (any language)            (step 4)        idea: "why Gojo lost",
                                            type: "theory" }
                                                │
            transcript is thrown away here ✂️   │
                                                ▼
                         AI "writer" receives ONLY: anime + idea + real facts
                         from an anime database (see below) + my style examples
                                                │
                                                ▼
                         a brand-new script with a NEW angle
```

1. **Only the idea is kept.** Step 4 keeps the *anime + idea + type*. The transcript text is deleted from memory before writing starts.
2. **A new angle is required.** The writer must choose an angle that is different from the source video (see "Angle bank" below), so the same topic becomes a different video.
3. **Real facts come from an anime database**, not from the competitor: **Jikan API** (free MyAnimeList API) and **AniList API** (free) give characters, studio, episodes, dates, scores and voice actors. This means fewer invented facts and nothing copied.
4. **Automatic copy check.** After writing, the script is compared with the source transcript (meaning similarity plus shared sentences). If it is too close (similarity > 0.6 or any sentence of 8+ shared words), it is **rewritten automatically**.
5. **The YouTube "reused content" policy** can demonetize copied scripts, so this rule protects your channel.
6. ⚠️ Local AI can still make mistakes. **Check names, episodes and numbers** before you record.

### More attractive than the original (anime retention formula)
Every script follows this structure, built for Shorts retention:

| Time | Part | Example |
|---|---|---|
| 0–3 s | **Hook**: shock, question or bold claim | "Gojo didn't lose because of Sukuna. He lost because of *one* rule." |
| 3–10 s | **Stakes**: why fans should care | "And almost nobody noticed it in chapter 236." |
| 10–45 s | **Payoff**: 2–3 fast facts, each one "bigger" than the last | short sentences, one idea per line |
| 45–55 s | **Twist / last surprise** | the best fact is kept for the end |
| 55–60 s | **Loop or comment bait** | "Do you think he could've won? …" (the last line leads back to the first line for rewatches) |

**Angle bank** (the AI picks one that is different from the competitor's angle):
`hidden detail` · `fan theory` · `"X vs Y" comparison` · `ranking / top 3` · `behind the scenes (studio, mangaka)` · `"what if"` · `real-life inspiration` · `anime vs manga difference` · `power-scaling` · `"most fans don't know"` · `dark truth about a character`

**Attractiveness score:** the AI writes **3 hooks** for each script, then gives each a score from 1 to 10 for curiosity, clarity and emotion. Only the best hook is kept.

**Spoiler control:** each script gets a `spoiler: none / light / heavy` label. A heavy-spoiler script starts with a 1-second warning.

### Anime-specific anti-repeat
- Two topics are counted as the **same** only if it is the **same anime + same idea** (for example "Gojo's death"). The same anime with a new idea is allowed.
- Show "how many times I did this anime" in the app, so you can balance your channel (for example not 10 One Piece videos in a row).
- Trending boost: anime that are **airing this season** (from the AniList API) get a higher rank.

---

## 8. Build steps (phases)

| Phase | What we build | Result you can test |
|---|---|---|
| **0. Setup** | Install Ollama, models, FFmpeg, Python packages | `ollama run qwen2.5:7b` answers |
| **1. YouTube reader** | `youtube.py` + `transcripts.py` + database | Paste a channel link and see its Shorts + transcripts saved |
| **2. My channel memory** | Read all Nerd Uncovered Shorts and save their topics | The list of "topics I already did" |
| **3. Topic finder** | Topic extraction + anti-repeat + ranking | A list of fresh topics from other channels |
| **4. Script writer** | Prompt + generation + originality check | 5 scripts in `exports/` |
| **5. Web app** | Streamlit pages (section 6) | Everything works with buttons in the browser |
| **6. Automation (optional)** | Task Scheduler runs phases 1–4 every morning | Scripts are ready when you wake up |
| **7. Improve style** | Give the AI your 5 best scripts as examples | Scripts sound like *your* channel |

---

## 9. Limits and solutions

| Problem | Solution |
|---|---|
| CPU AI is slow (1–3 min/script) | Run it automatically at night (phase 6). Use the 3b model for the easy steps |
| Local AI quality is lower than paid AI | Use good example scripts in the prompt (phase 7). You can switch to a **free cloud API** later (Groq or Google Gemini free tier) by changing one setting in `config.yaml` |
| YouTube may block too many requests | Check only the last 20–30 Shorts per channel, pause between requests, and keep everything in the database |
| Some Shorts have no subtitles | Whisper fallback (about 20–40 s per Short on CPU) |
| Music-only Shorts with no speech | Use the title + description only, or skip the video |

---

## 9b. Test results (Phase 0)

| Test | Result |
|---|---|
| YouTube Shorts list + views (yt-dlp) | ✅ Works with no key and no block |
| Transcripts (FR competitor + my EN channel) | ✅ Works |
| `qwen2.5:3b`: guess the anime from a French title | ❌ Wrong anime → **detect the anime with the checklist aliases and hashtags first** (#jjk, #onepiece), and use the AI only as a backup |
| `qwen2.5:7b`: write a script in my style | ⚠️ Style is very good (181 words, CAPS, "!", twist, CTA), but **the facts were invented**, and it took 3.7 min |
| Fandom wiki facts (Naoya page) | ✅ Real facts, for example that Naoya is Maki's **cousin** |

**Decision:** the writer always gets **real wiki facts** and must use only those facts.

**Phase 4 result (2026-10-24):** the same 3 topics were written by Claude, Gemini and the local AI → **Claude = main writer, Gemini = backup**. The local AI was removed: it was slow and invented facts.

---

## 9c. Phase 7 (2026-10-25): your master prompt + learning

- **Writer prompt = `prompts/master_prompt.md`** (your prompt, unchanged). `prompts/automation.txt` adds the date, the covered list, the transcripts and a JSON answer format.
- **Claude searches the web** for the fact check (only the WebSearch/WebFetch tools, no file access). The Gemini backup uses Google Search.
- Output per script: topic tag, fact check (✅ ❌ ⚠️ 🆕 + sources), viral post, 3 title options, 130–210-word script, 5-row visual plan, pinned comment.
- Automatic checks: word count, banned words (god / kill / murder / spoiler), no "I/me/my", ends with a question, 5-row plan, no copied run of 5+ words, no sentence too close to the source. A failed check triggers 1 rewrite.
- Claude answers "SKIP" (already covered / can't verify) → the next topic is used automatically.
- Learning: the last 3 approved scripts (with your edits) + your reject reasons go into every prompt.
- "Add my own script" form → memory + style. Filters: skip live action, avoid words.
- 📈 Stats: views by anime / type / hook. Your published Shorts are linked to their scripts. Topic types that work on your channel get a ranking boost (×0.5 to ×2, after 3+ Shorts per type).

## 9d. Phase 6 + automation (2026-10-25)

- 🤖 **Daily automatic run**: a Windows scheduled task (`daily_run.bat`, turned on or off in ⚙️ Settings). It refreshes the channels, writes the scripts and sends them to Telegram. It wakes the PC from sleep and catches up if the PC was off. Logs are in `data/logs/`.
- 📱 **Telegram**: scripts + ⚠️ facts to check, sent to your phone (free bot).
- 🔎 **Channel discovery**: searches YouTube for "<anime> shorts / theory / explained" and suggests channels with Add/Ignore buttons.
- 🆕 **Recency**: each video's upload date is saved. Topics from the last 30 days rank ×1.3, and topics older than 2 years rank ×0.6. Optional max age.
- 🚀 **"Do everything now"** button on 🏠 Today.
- User guide: `HOW_TO_USE.md`.
- **NEXT (waiting for your OK on the script flow):** ElevenLabs voiceover audio.

---

## 10. Sharing with friends: LATER

For now the tool is **local only**: one user, on your PC.
When the tool is finished, we will look at every possible way to share it (your PC + a tunnel, a VPS, multi-user login, and so on).
To make that easy later, the AI provider stays a setting in `config.yaml` (`ollama` now, an online AI possible later).

---

## 11. Before we start building: what I need from you

1. ~~Competitor channels~~ ✅ First 3 saved in `config.yaml` (@philippegns, @Tensu023, @Simouche). More will come later.
2. ~~Anime list~~ ✅ Checklist: JJK, One Piece, Black Clover, Dragon Ball.
3. ~~Your best scripts~~ ✅ Done. 3 examples are saved in `prompts/style_examples.md`.
4. ~~Spoilers~~ ✅ Heavy spoilers allowed (setting in `config.yaml`).
