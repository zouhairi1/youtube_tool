"""The full daily routine, used by the 🏠 Today page and by the Windows scheduled task."""
import subprocess
import time

from core.config import ROOT
from core.notify import scripts_message, send
from core.performance import link_published
from core.pipeline import generate_today, scripts_made_today
from core.youtube import upload_date
from find_topics import extract_missing, mark_repeats
from sync import sync_all

TASK_NAME = "NerdUncoveredDaily"


def backfill_dates(conn, limit: int = 40) -> None:
    """Upload dates for topics that don't have one yet (videos read before dates were saved)."""
    rows = conn.execute(
        """SELECT v.video_id FROM videos v JOIN topics tp ON tp.video_id = v.video_id
           WHERE v.upload_date IS NULL AND tp.status = 'new' LIMIT ?""", (limit,)).fetchall()
    if rows:
        print(f"Reading upload dates of {len(rows)} video(s)...")
    for r in rows:
        conn.execute("UPDATE videos SET upload_date=? WHERE video_id=?", (upload_date(r[0]) or "unknown", r[0]))
        conn.commit()
        time.sleep(1)


def refresh(conn, cfg) -> None:
    sync_all(conn, cfg)
    print("\nReading new transcripts...")
    extract_missing(conn, cfg)
    mark_repeats(conn, cfg)
    link_published(conn, cfg)
    backfill_dates(conn)


def run_daily(conn, cfg) -> list[dict]:
    refresh(conn, cfg)
    left = max(cfg["scripts_per_day"] - scripts_made_today(conn), 0)
    print(f"\nWriting {left} script(s)...")
    done = generate_today(conn, cfg, left) if left else []
    try:
        send(cfg, scripts_message(done))
    except Exception as ex:
        print(f"Telegram failed: {ex}")
    return done


# ---------------------------------------------------------------- Windows Task Scheduler

def _ps(script: str) -> subprocess.CompletedProcess:
    return subprocess.run(["powershell", "-NoProfile", "-Command", script], capture_output=True, text=True)


def schedule(hhmm: str) -> str:
    """Daily task at hhmm: wakes the PC from sleep, runs later if the PC was off."""
    bat = ROOT / "daily_run.bat"
    r = _ps(
        f"$a = New-ScheduledTaskAction -Execute '{bat}';"
        f"$t = New-ScheduledTaskTrigger -Daily -At '{hhmm}';"
        "$s = New-ScheduledTaskSettingsSet -WakeToRun -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Hours 3);"
        f"Register-ScheduledTask -TaskName '{TASK_NAME}' -Action $a -Trigger $t -Settings $s -Force | Out-Null"
    )
    return r.stderr.strip() or "ok"


def unschedule() -> str:
    r = _ps(f"Unregister-ScheduledTask -TaskName '{TASK_NAME}' -Confirm:$false")
    return r.stderr.strip() or "ok"


def schedule_status() -> str | None:
    """'HH:MM' if the daily task exists, else None."""
    r = _ps(f"$t = Get-ScheduledTask -TaskName '{TASK_NAME}' -ErrorAction SilentlyContinue;"
            "if ($t) { ([datetime]$t.Triggers[0].StartBoundary).ToString('HH:mm') }")
    return r.stdout.strip() or None
