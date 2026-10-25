"""Nerd Uncovered - Shorts script tool (web app).

Start:  double-click start_app.bat   (or: .venv\\Scripts\\streamlit run app.py)
"""
import contextlib
import io
import json
from datetime import datetime

import pandas as pd
import streamlit as st

from core.config import load_config
from core.daily import refresh, run_daily, schedule, schedule_status, unschedule
from core.db import connect
from core.discover import find_channels
from core.llm import _gemini_keys
from core.notify import send
from core.performance import hook_form, my_videos, type_factors
from core.pipeline import add_manual_script, generate_today, loads, scripts_made_today, write_for_topic
from core.settings import EDITABLE, apply as apply_settings, save_setting
from core.youtube import normalize_channel
from find_topics import ranked_topics

st.set_page_config(page_title="Nerd Uncovered", page_icon="🎌", layout="wide")

REJECT_REASONS = ["Hook too weak", "Too long", "Wrong fact", "Boring topic", "Not my style",
                  "Too close to the source", "Other"]
ANIME_COLORS = {"One Piece": "red", "Jujutsu Kaisen": "violet", "Black Clover": "green", "Dragon Ball": "orange"}
STATUS_COLORS = {"new": "blue", "approved": "green", "used": "violet", "rejected": "gray"}

st.markdown("""
<style>
  .block-container {padding-top: 2.2rem; max-width: 1150px;}
  #MainMenu, footer, [data-testid="stDecoration"] {visibility: hidden;}
  h1 {font-size: 2rem !important; margin-bottom: .2rem;}
  .subtitle {color: #9AA0B8; margin-top: -.4rem; margin-bottom: 1.4rem;}
  .idea {font-size: 1.05rem; font-weight: 600; margin: .35rem 0 .15rem 0;}
  .muted {color: #8C92AA; font-size: .85rem;}
  .step {color: #FF5C7A; font-weight: 700; font-size: .8rem; letter-spacing: .08em;}
  [data-testid="stMetricValue"] {font-size: 1.9rem;}
  div[data-testid="stVerticalBlockBorderWrapper"] {background: #141728;}
</style>
""", unsafe_allow_html=True)


# ---------------------------------------------------------------- shared helpers
def get_ctx():
    cfg = load_config()
    conn = connect(cfg["paths"]["database"])
    apply_settings(conn, cfg)
    return cfg, conn


cfg, conn = get_ctx()
enabled = [a["name"] for a in cfg["anime"] if a["enabled"]]


@st.cache_data(ttl=120, show_spinner=False)
def cached_schedule_status():
    return schedule_status()  # asks Windows (~2 s): cached so pages open instantly


def header(title: str, subtitle: str = ""):
    st.title(title)
    if subtitle:
        st.markdown(f'<div class="subtitle">{subtitle}</div>', unsafe_allow_html=True)


def anime_badge(name: str | None):
    st.badge(name or "?", color=ANIME_COLORS.get(name, "blue"))


def ago(ts: str | None) -> str:
    if not ts:
        return "never"
    try:
        delta = datetime.now() - datetime.fromisoformat(ts.replace("T", " ")[:19])
    except ValueError:
        return ts[:16]
    mins = int(delta.total_seconds() // 60)
    if mins < 60:
        return f"{max(mins, 1)} min ago"
    if mins < 1440:
        return f"{mins // 60} h ago"
    return f"{mins // 1440} days ago"


class LiveLog(io.StringIO):
    """print() output shown live in the page."""

    def __init__(self, box):
        super().__init__()
        self.box, self.lines = box, []

    def write(self, s):
        for line in s.splitlines():
            if line.strip():
                self.lines.append(line)
        self.box.code("\n".join(self.lines[-25:]) or "...", language=None)
        return len(s)


def run_with_log(title: str, fn):
    with st.status(title, expanded=True) as status:
        box = st.empty()
        with contextlib.redirect_stdout(LiveLog(box)):
            try:
                result = fn()
                status.update(label=f"{title}: done ✅", state="complete", expanded=False)
                return result
            except Exception as ex:
                print(f"ERROR: {ex}")
                status.update(label=f"{title}: failed ❌", state="error")


# ---------------------------------------------------------------- 🏠 Today
def page_today():
    made, limit = scripts_made_today(conn), cfg["scripts_per_day"]
    topics = ranked_topics(conn, cfg)
    last = conn.execute("SELECT MAX(last_check) FROM channels").fetchone()[0]
    waiting = conn.execute("SELECT COUNT(*) FROM scripts WHERE status='new' AND provider != 'manual'").fetchone()[0]
    auto = cached_schedule_status()

    header("Today 👋", datetime.now().strftime("%A %d %B") + " · your anime Shorts studio")

    cols = st.columns(4)
    for col, (label, value) in zip(cols, [("Scripts today", f"{made} / {limit}"), ("Topics ready", len(topics)),
                                          ("Waiting for review", waiting), ("Channels checked", ago(last))]):
        with col.container(border=True):
            st.metric(label, value)

    with st.container(border=True):
        a, b = st.columns([3, 1.3], vertical_alignment="center")
        a.markdown("### 🚀 Daily routine")
        a.markdown('<span class="muted">Finds new topics, writes your scripts with a web fact check, '
                   'and sends them to Telegram.</span>', unsafe_allow_html=True)
        a.caption(f"🤖 Automatic: {'every day at ' + auto if auto else 'off · turn it on in Settings'}")
        if b.button("Do everything now", type="primary", width="stretch", icon=":material/rocket_launch:"):
            done = run_with_log("Daily routine", lambda: run_daily(conn, cfg))
            if done:
                st.success(f"{len(done)} script(s) ready: open **Scripts**")

    st.markdown("#### Or step by step")
    left, right = st.columns(2)
    with left.container(border=True, height=230):
        st.markdown('<div class="step">STEP 1</div>', unsafe_allow_html=True)
        st.markdown("**Find new topics**")
        st.caption("Reads the new Shorts of every channel and finds fresh ideas. Slow the first time with new channels.")
        if st.button("Refresh channels", icon=":material/refresh:", width="stretch"):
            run_with_log("Refreshing", lambda: refresh(conn, cfg))
    with right.container(border=True, height=230):
        st.markdown('<div class="step">STEP 2</div>', unsafe_allow_html=True)
        st.markdown("**Write today's scripts**")
        left_today = max(limit - made, 0)
        if left_today == 0:
            st.success(f"All {limit} scripts done today 🎉")
        else:
            n = st.number_input("How many", 1, left_today, left_today, label_visibility="collapsed")
            st.caption("About 1 to 3 minutes per script.")
            if st.button(f"Write {n} script(s)", icon=":material/edit_note:", width="stretch"):
                done = run_with_log("Writing scripts", lambda: generate_today(conn, cfg, int(n)))
                if done:
                    st.success(f"{len(done)} script(s) ready: open **Scripts**")


# ---------------------------------------------------------------- 🔍 Topics
def page_topics():
    topics = ranked_topics(conn, cfg)
    header("Topics", "The best ideas from your competitors, ranked for you")
    pick = st.pills("Anime", enabled, default=enabled, selection_mode="multi", label_visibility="collapsed")
    topics = [t for t in topics if t["anime"] in (pick or [])]
    st.caption(f"{len(topics)} topics · **×N** = that video got N× more views than its channel usually gets · "
               "🎯 = this kind of topic works well on your channel")

    for t in topics[:40]:
        with st.container(border=True):
            a, b = st.columns([5, 1.3], vertical_alignment="center")
            with a:
                age = t["age_days"]
                when = "" if age is None else ("🆕 " if age <= 30 else "") + (
                    f"{age} days ago" if age < 60 else f"{age // 30} months ago")
                tags = st.columns([1.6, 1, 1, 3])
                with tags[0]:
                    anime_badge(t["anime"])
                tags[1].badge(f"×{t['outlier']}", color="primary")
                if t["fit"] != 1.0:
                    tags[2].badge(f"🎯 ×{t['fit']}", color="green")
                st.markdown(f'<div class="idea">{t["idea"]}</div>', unsafe_allow_html=True)
                st.markdown(f'<span class="muted">{t["views"]:,} views · {when} · {t["channel"]} · '
                            f'{t["type"]}</span>', unsafe_allow_html=True)
            with b:
                if st.button("Write", key=f"w{t['video_id']}", type="primary", icon=":material/edit:",
                             width="stretch"):
                    with st.spinner("Claude is researching and writing (1-3 min)..."):
                        s = write_for_topic(conn, cfg, t["video_id"])
                    (st.warning(s["skip"]) if s["skip"] else st.success("Done: open **Scripts**"))
                if st.button("Skip", key=f"s{t['video_id']}", icon=":material/close:", width="stretch"):
                    conn.execute("UPDATE topics SET status='skipped' WHERE video_id=?", (t["video_id"],))
                    conn.commit()
                    st.rerun()

    with st.expander("Hidden topics (already done, repeats, skipped)"):
        rows = conn.execute("SELECT status, idea, similar_to FROM topics "
                            "WHERE status IN ('done_by_me','duplicate','skipped') ORDER BY status").fetchall()
        st.dataframe(pd.DataFrame([dict(r) for r in rows]), hide_index=True, width="stretch")


# ---------------------------------------------------------------- 📄 Scripts
def script_card(s):
    sid = s["id"]
    facts, problems = loads(s["fact_check"]), loads(s["problems"])
    to_check = [f for f in facts if f.startswith(("❌", "⚠️"))]
    with st.container(border=True):
        top = st.columns([1.6, 1.2, 1.4, 4])
        with top[0]:
            anime_badge(s["anime"])
        top[1].badge(s["status"], color=STATUS_COLORS.get(s["status"], "gray"))
        if to_check or problems:
            top[2].badge(f"⚠️ {len(to_check) + len(problems)} to check", color="orange")
        st.markdown(f"### {s['topic_tag'] or s['title']}")

        tab_script, tab_facts, tab_plan, tab_post = st.tabs(["📝 Script", "🔎 Fact check", "🎬 Visual plan",
                                                              "📣 Post & comment"])
        with tab_script:
            options = loads(s["title_options"])
            if options:
                title = st.radio("Title", options, key=f"t{sid}",
                                 index=options.index(s["title"]) if s["title"] in options else 0)
            else:
                title = st.text_input("Title", s["title"], key=f"t{sid}")
            voice = st.text_area("Script", s["voiceover"], height=200, key=f"v{sid}")
            tags = st.text_input("Hashtags", s["hashtags"], key=f"h{sid}")
            st.caption(f"{len(voice.split())} words · {s['provider']} · {ago(s['created_at'])}"
                       + (" · ✅ published" if s["published_video_id"] else ""))
        with tab_facts:
            if not facts:
                st.caption("No fact check for this script.")
            for f in facts:
                (st.error if f.startswith("❌") else st.warning if f.startswith("⚠️") else st.success)(f)
            for p in problems:
                st.warning(f"Check: {p}")
            if s["sources"]:
                st.caption(f"Sources: {s['sources']}")
        with tab_plan:
            plan = loads(s["visual_plan"])
            if plan:
                st.dataframe(pd.DataFrame(plan).rename(columns={"time": "Time", "visual": "Visual",
                                                                "overlay": "Text overlay"}),
                             hide_index=True, width="stretch")
            else:
                st.caption("No visual plan for this script.")
        with tab_post:
            st.markdown(f"**Viral post**  \n{s['viral_post'] or '-'}")
            st.markdown(f"**Pinned comment**  \n{s['pinned_comment'] or '-'}")
            st.code(f"{s['viral_post'] or ''}\n\n{title}\n\n{voice}\n\n{s['pinned_comment'] or ''}\n\n{tags}",
                    language=None)
            st.caption("☝️ Copy everything with the button on the right of the box")

        c = st.columns(5)
        if c[0].button("Approve", key=f"ok{sid}", type="primary", icon=":material/check:", width="stretch"):
            conn.execute("UPDATE scripts SET title=?, voiceover=?, hashtags=?, status='approved' WHERE id=?",
                         (title, voice, tags, sid))
            conn.commit()
            st.rerun()
        if c[1].button("Used", key=f"used{sid}", icon=":material/movie:", width="stretch"):
            conn.execute("UPDATE scripts SET title=?, voiceover=?, hashtags=?, status='used' WHERE id=?",
                         (title, voice, tags, sid))
            conn.commit()
            st.rerun()
        if c[2].button("Save", key=f"save{sid}", icon=":material/save:", width="stretch"):
            conn.execute("UPDATE scripts SET title=?, voiceover=?, hashtags=? WHERE id=?", (title, voice, tags, sid))
            conn.commit()
            st.toast("Saved")
        if s["video_id"] and c[3].button("Rewrite", key=f"re{sid}", icon=":material/autorenew:", width="stretch"):
            with st.spinner("Writing a new version (1-3 min)..."):
                conn.execute("UPDATE scripts SET status='rejected', reject_reason=COALESCE(reject_reason,"
                             "'Rewrite requested') WHERE id=?", (sid,))
                conn.commit()
                write_for_topic(conn, cfg, s["video_id"])
            st.rerun()
        with c[4].popover("Reject", icon=":material/thumb_down:", width="stretch"):
            reason = st.selectbox("Why?", REJECT_REASONS, key=f"why{sid}")
            other = st.text_input("Details (optional)", key=f"whyt{sid}")
            if st.button("Reject", key=f"rej{sid}"):
                why = f"{reason}: {other}" if other else reason
                conn.execute("UPDATE scripts SET status='rejected', reject_reason=? WHERE id=?", (why, sid))
                conn.commit()
                st.rerun()


def page_scripts():
    header("Scripts", "Review, edit and approve. Every approval and reject reason teaches Claude your style")
    view = st.segmented_control("Show", ["To review", "Approved", "Used", "Rejected"], default="To review",
                                label_visibility="collapsed")
    status = {"To review": "new", "Approved": "approved", "Used": "used", "Rejected": "rejected"}[view or "To review"]
    rows = conn.execute("SELECT * FROM scripts WHERE provider != 'manual' AND status=? ORDER BY id DESC",
                        (status,)).fetchall()
    if not rows:
        st.info("Nothing here yet.")
    for s in rows:
        script_card(s)

    with st.expander("➕ Add one of my own scripts to the memory"):
        with st.form("manual", clear_on_submit=True, border=False):
            st.caption("For scripts you wrote yourself: the topic is never suggested again, "
                       "and Claude learns your style from it.")
            anime = st.selectbox("Anime", [a["name"] for a in cfg["anime"]])
            tag = st.text_input("Topic (3-6 words)", placeholder="Luffy immune to Hancock")
            text = st.text_area("Script")
            if st.form_submit_button("Add", type="primary") and text.strip() and tag.strip():
                add_manual_script(conn, anime, text, tag.strip())
                st.success("Added to the memory")


# ---------------------------------------------------------------- 📈 Stats
def page_stats():
    header("Stats", "What works on your channel")
    vids = pd.DataFrame(my_videos(conn))
    if vids.empty:
        st.info("Refresh the channels first.")
        return
    vids["hook"] = vids["viral_post"].map(hook_form)
    cols = st.columns(3)
    for col, (label, value) in zip(cols, [("My Shorts", len(vids)),
                                          ("Median views", f"{int(vids['views'].median()):,}"),
                                          ("Made with this tool", int(vids["script_id"].notna().sum()))]):
        with col.container(border=True):
            st.metric(label, value)

    left, right = st.columns(2)
    for box, col, title in [(left, "anime", "By anime"), (right, "type", "By topic type")]:
        with box.container(border=True):
            st.markdown(f"**{title}** · median views")
            g = vids.groupby(col)["views"].median().sort_values(ascending=False)
            st.bar_chart(g, horizontal=True, height=260)

    tool = vids[vids["script_id"].notna()]
    if not tool.empty:
        with st.container(border=True):
            st.markdown("**By hook** · scripts made with the tool")
            st.bar_chart(tool.groupby("hook")["views"].median(), horizontal=True, height=220)

    with st.container(border=True):
        st.markdown("**🎯 Ranking boost**")
        boost = type_factors(conn)
        if boost:
            st.caption("Topic types that beat your median rank higher in Topics (×0.5 to ×2).")
            st.dataframe(pd.DataFrame(sorted(boost.items(), key=lambda x: -x[1]), columns=["Type", "Boost"]),
                         hide_index=True)
        else:
            st.caption("Starts when a topic type has at least 3 of your Shorts.")

    with st.expander("All my Shorts"):
        st.dataframe(vids[["title", "views", "anime", "type", "hook"]].sort_values("views", ascending=False),
                     hide_index=True, width="stretch")


# ---------------------------------------------------------------- 📺 Channels
def page_channels():
    header("Channels", f"Your channel: {cfg['my_channel']}")
    tab_mine, tab_find = st.tabs(["📺 My competitors", "🔎 Find new channels"])

    with tab_mine:
        with st.form("add_channel", clear_on_submit=True, border=False):
            a, b = st.columns([5, 1], vertical_alignment="bottom")
            url = a.text_input("Add a channel (any language)", placeholder="https://www.youtube.com/@name")
            if b.form_submit_button("Add", type="primary", width="stretch") and url.strip():
                conn.execute("INSERT OR IGNORE INTO channels(url, is_mine, active) VALUES(?,0,1)",
                             (normalize_channel(url),))
                conn.execute("UPDATE channels SET active=1 WHERE url=?", (normalize_channel(url),))
                conn.commit()
                st.success("Added: click Refresh channels on the Today page to read its Shorts.")

        rows = conn.execute(
            """SELECT c.url, c.name, c.is_mine, c.active, c.last_check, COUNT(v.video_id) AS shorts,
                      SUM(CASE WHEN v.anime IS NOT NULL THEN 1 ELSE 0 END) AS anime_shorts
               FROM channels c LEFT JOIN videos v ON v.channel_url = c.url
               GROUP BY c.url ORDER BY c.is_mine DESC, c.name""").fetchall()
        for r in rows:
            with st.container(border=True):
                a, b = st.columns([5, 1], vertical_alignment="center")
                badge = "⭐ my channel" if r["is_mine"] else ("active" if r["active"] else "paused")
                a.markdown(f"**{r['name'] or r['url']}** &nbsp; `{badge}`")
                a.markdown(f'<span class="muted">{r["shorts"]} Shorts read · {r["anime_shorts"] or 0} about my anime'
                           f' · checked {ago(r["last_check"])}</span>', unsafe_allow_html=True)
                if not r["is_mine"] and b.button("Pause" if r["active"] else "Resume", key=r["url"],
                                                 icon=":material/pause:" if r["active"] else ":material/play_arrow:",
                                                 width="stretch"):
                    conn.execute("UPDATE channels SET active=? WHERE url=?", (0 if r["active"] else 1, r["url"]))
                    conn.commit()
                    st.rerun()

    with tab_find:
        st.caption("Searches YouTube for Shorts about your checked anime (1-3 min). "
                   "Add only channels where someone TALKS (theories, explanations), not clips or edits.")
        if st.button("Search YouTube", type="primary", icon=":material/search:"):
            run_with_log("Searching YouTube", lambda: find_channels(conn, cfg))
        for r in conn.execute("SELECT * FROM channel_suggestions WHERE status='new' "
                              "ORDER BY anime, median_views DESC").fetchall():
            with st.container(border=True):
                a, b, c = st.columns([5, 1, 1], vertical_alignment="center")
                with a:
                    anime_badge(r["anime"])
                    st.markdown(f"**{r['name']}** · {r['videos']} Shorts found · median {r['median_views']:,} views")
                    st.markdown(f'<span class="muted">e.g. {r["example"]} · {r["url"]}</span>', unsafe_allow_html=True)
                if b.button("Add", key=f"add{r['url']}", type="primary", width="stretch"):
                    conn.execute("INSERT OR IGNORE INTO channels(url, is_mine, active) VALUES(?,0,1)", (r["url"],))
                    conn.execute("UPDATE channel_suggestions SET status='added' WHERE url=?", (r["url"],))
                    conn.commit()
                    st.rerun()
                if c.button("Ignore", key=f"ign{r['url']}", width="stretch"):
                    conn.execute("UPDATE channel_suggestions SET status='ignored' WHERE url=?", (r["url"],))
                    conn.commit()
                    st.rerun()


# ---------------------------------------------------------------- 🎌 Anime
def page_anime():
    header("Anime", "Turn on the anime you work on. Nicknames help find videos in any language")
    counts = dict(conn.execute(
        "SELECT anime, COUNT(*) FROM scripts WHERE status != 'rejected' GROUP BY anime").fetchall())
    available = dict(conn.execute("SELECT anime, COUNT(*) FROM topics WHERE status='new' GROUP BY anime").fetchall())

    cols = st.columns(2)
    for i, a in enumerate(conn.execute("SELECT * FROM anime ORDER BY name").fetchall()):
        with cols[i % 2].container(border=True):
            top_l, top_r = st.columns([3, 1], vertical_alignment="center")
            with top_l:
                anime_badge(a["name"])
                st.caption(f"{counts.get(a['name'], 0)} scripts · {available.get(a['name'], 0)} topics ready")
            on = top_r.toggle("On", bool(a["enabled"]), key=f"on{a['name']}")
            aliases = st.text_input("Nicknames", ", ".join(json.loads(a["aliases"])), key=f"al{a['name']}")
            wiki = st.text_input("Fandom wiki", a["wiki"] or "", key=f"wk{a['name']}")
            new = (int(on), json.dumps([x.strip() for x in aliases.split(",") if x.strip()], ensure_ascii=False),
                   wiki.strip() or None)
            if new != (a["enabled"], a["aliases"], a["wiki"]):
                conn.execute("UPDATE anime SET enabled=?, aliases=?, wiki=? WHERE name=?", (*new, a["name"]))
                conn.commit()
                st.toast(f"{a['name']} saved")
            if on and available.get(a["name"], 0) == 0:
                st.caption("⚠️ No topics yet: add a channel that covers it")

    with st.expander("➕ Add an anime"):
        with st.form("add_anime", clear_on_submit=True, border=False):
            name = st.text_input("Name", placeholder="Naruto")
            aliases = st.text_input("Nicknames", placeholder="Naruto Shippuden, Sasuke, Kakashi")
            wiki = st.text_input("Fandom wiki", placeholder="https://naruto.fandom.com")
            if st.form_submit_button("Add", type="primary") and name.strip():
                conn.execute("INSERT OR IGNORE INTO anime(name, enabled, aliases, wiki) VALUES(?,1,?,?)",
                             (name.strip(), json.dumps([x.strip() for x in aliases.split(",") if x.strip()]),
                              wiki.strip() or None))
                conn.commit()
                st.rerun()


# ---------------------------------------------------------------- ⚙️ Settings
def page_settings():
    header("Settings")
    tab_gen, tab_auto, tab_tg, tab_ai = st.tabs(["General", "🤖 Automatic run", "📱 Telegram", "🧠 AI"])

    with tab_gen, st.form("settings", border=False):
        a, b = st.columns(2)
        per_day = a.number_input(EDITABLE["scripts_per_day"], 1, 20, int(cfg["scripts_per_day"]))
        per_channel = b.number_input(EDITABLE["shorts_per_channel"], 5, 100, int(cfg["shorts_per_channel"]))
        model = a.selectbox(EDITABLE["ai.claude_model"], ["sonnet", "opus"],
                            index=["sonnet", "opus"].index(cfg["ai"]["claude_model"]),
                            help="Opus = best quality but uses your Pro limit faster")
        max_age = b.number_input(EDITABLE["max_topic_age_days"], 0, 3650, int(cfg.get("max_topic_age_days") or 0))
        dedup = st.slider(EDITABLE["dedup_threshold"], 0.60, 0.95, float(cfg["dedup_threshold"]), 0.01)
        live = st.toggle(EDITABLE["filters.skip_live_action"], bool(cfg["filters"]["skip_live_action"]))
        avoid = st.text_input(EDITABLE["filters.avoid_words"], ", ".join(cfg["filters"]["avoid_words"]),
                              placeholder="ecchi, hentai")
        if st.form_submit_button("Save", type="primary", icon=":material/save:"):
            for key, value in [("scripts_per_day", per_day), ("shorts_per_channel", per_channel),
                               ("dedup_threshold", dedup), ("ai.claude_model", model),
                               ("filters.skip_live_action", live),
                               ("filters.avoid_words", [w.strip() for w in avoid.split(",") if w.strip()]),
                               ("max_topic_age_days", int(max_age))]:
                save_setting(conn, key, value)
            st.toast("Saved")
            st.rerun()

    with tab_auto:
        auto = cached_schedule_status()
        st.markdown(f"Status: **{'🟢 on, every day at ' + auto if auto else '⚪ off'}**")
        st.caption("Every day at this time, Windows refreshes the channels, writes your scripts and sends them to "
                   "Telegram. It wakes the PC from sleep and runs later if the PC was off. The app and Claude Code "
                   "do NOT need to be open. Logs: data/logs/")
        hhmm = st.time_input("Time", value=pd.to_datetime(auto or "07:00").time(), step=900)
        a, b, _ = st.columns([1, 1, 3])
        if a.button("Turn on" if not auto else "Update", type="primary", icon=":material/schedule:", width="stretch"):
            res = schedule(hhmm.strftime("%H:%M"))
            cached_schedule_status.clear()
            st.toast("Daily run is on" if res == "ok" else res)
            st.rerun()
        if auto and b.button("Turn off", icon=":material/block:", width="stretch"):
            res = unschedule()
            cached_schedule_status.clear()
            st.toast("Daily run is off" if res == "ok" else res)
            st.rerun()

    with tab_tg:
        st.caption("Get your scripts on your phone. Setup steps: HOW_TO_USE.md")
        with st.form("telegram", border=False):
            token = st.text_input(EDITABLE["telegram.token"], cfg["telegram"]["token"], type="password")
            chat = st.text_input(EDITABLE["telegram.chat_id"], cfg["telegram"]["chat_id"])
            if st.form_submit_button("Save", type="primary", icon=":material/save:"):
                save_setting(conn, "telegram.token", token.strip())
                save_setting(conn, "telegram.chat_id", chat.strip())
                st.toast("Saved")
                st.rerun()
        if cfg["telegram"]["token"] and st.button("Send a test message", icon=":material/send:"):
            try:
                send(cfg, "🎌 Nerd Uncovered: Telegram works! Your scripts will arrive here.")
                st.success("Sent: check Telegram")
            except Exception as ex:
                st.error(f"Failed: {ex}")

    with tab_ai:
        st.markdown(f"- **Writer:** Claude `{cfg['ai']['claude_model']}` (your Pro plan) with a web fact check\n"
                    f"- **Backup writer:** Gemini `{cfg['ai']['gemini_model']}` with Google Search\n"
                    f"- **Video reader:** Gemini `{cfg['ai']['gemini_reader_model']}`\n"
                    f"- **Gemini keys found:** {len(_gemini_keys(cfg['ai']))}\n"
                    f"- **Writer prompt:** `prompts/master_prompt.md` (edit it to change the style)")


# ---------------------------------------------------------------- navigation
with st.sidebar:
    st.markdown("## 🎌 Nerd Uncovered")
    st.caption("Anime Shorts script studio")

nav = st.navigation({
    "Create": [
        st.Page(page_today, title="Today", icon=":material/home:", default=True),
        st.Page(page_topics, title="Topics", icon=":material/lightbulb:"),
        st.Page(page_scripts, title="Scripts", icon=":material/description:"),
    ],
    "Insights": [st.Page(page_stats, title="Stats", icon=":material/bar_chart:")],
    "Setup": [
        st.Page(page_channels, title="Channels", icon=":material/smart_display:"),
        st.Page(page_anime, title="Anime", icon=":material/auto_awesome:"),
        st.Page(page_settings, title="Settings", icon=":material/settings:"),
    ],
})

with st.sidebar:
    st.divider()
    st.caption("**Working on**")
    for name in enabled:
        anime_badge(name)
    st.caption(f"✍️ Claude {cfg['ai']['claude_model']} · backup Gemini")

nav.run()
