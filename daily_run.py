"""Daily automatic run (started by Windows Task Scheduler via daily_run.bat).
Log: data/logs/daily_<date>.log"""
import contextlib
from datetime import date
from pathlib import Path

from core.config import ROOT, load_config
from core.daily import run_daily
from core.db import connect
from core.settings import apply as apply_settings


def main():
    cfg = load_config()
    conn = connect(cfg["paths"]["database"])
    apply_settings(conn, cfg)
    logs = ROOT / "data" / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    with open(logs / f"daily_{date.today()}.log", "a", encoding="utf-8") as log, contextlib.redirect_stdout(log):
        print(f"===== daily run {date.today()} =====")
        try:
            done = run_daily(conn, cfg)
            print(f"===== done: {len(done)} script(s) =====")
        except Exception as ex:
            print(f"ERROR: {ex}")


if __name__ == "__main__":
    main()
