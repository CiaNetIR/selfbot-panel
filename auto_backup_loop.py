"""Independent automatic backup loop.

Runs in a daemon thread with an flock guard so only one process (bot or
panel) performs backups. Schedule: startup + 00/06/12/18 Asia/Tehran.
"""
import fcntl, os, threading, time
from datetime import datetime, timedelta
from pathlib import Path
try:
    from zoneinfo import ZoneInfo
    TZ = ZoneInfo("Asia/Tehran")
except Exception:
    TZ = None
BASE = Path(__file__).resolve().parent
HOURS = (0, 6, 12, 18)
_lock_fh = None

def _log(msg):
    try:
        d = BASE / "logs"; d.mkdir(exist_ok=True)
        with open(d / "auto-backup-loop.log", "a", encoding="utf-8") as f:
            f.write(f"{datetime.now(TZ).isoformat()} {msg}\n")
    except OSError:
        pass

def _make_backup():
    import subprocess, sys
    code = (
        "import os,sys; sys.path.insert(0, os.getcwd());"
        "from cianet.core import build_backup_zip, validate_backup_zip, _decrypt_cnb1_to_temp;"
        "from pathlib import Path; from datetime import datetime;"
        "Path('backups').mkdir(exist_ok=True);"
        "p=Path('backups')/('auto-'+datetime.now().strftime('%Y-%m-%d_%H%M%S')+'.zip');"
        "ok=build_backup_zip(str(p)); print('BUILD',ok);"
        "pw=os.environ.get('CIANET_BACKUP_PASS') or Path('backup-password.txt').read_text(encoding='utf-8').strip();"
        "plain=_decrypt_cnb1_to_temp(str(p),pw) if ok else None;"
        "valid=validate_backup_zip(plain) if plain else False;"
        "print('VALIDATE',valid); print('FILE',p, p.stat().st_size if p.exists() else 0);"
        "sys.exit(0 if ok and valid else 1)"
    )
    r = subprocess.run([sys.executable, "-c", code], cwd=str(BASE), capture_output=True, text=True, timeout=600)
    _log(f"MAKE rc={r.returncode} {r.stdout.strip()[-300:]} {r.stderr.strip()[-300:]}")
    return r.returncode == 0

def _next_delay(now):
    cands = []
    for d in (0, 1):
        for h in HOURS:
            t = (now + timedelta(days=d)).replace(hour=h, minute=0, second=0, microsecond=0)
            if t > now: cands.append(t)
    return max(1, (min(cands) - now).total_seconds())

def _run():
    global _lock_fh
    try:
        _lock_fh = open(BASE / ".auto-backup.lock", "w")
        fcntl.flock(_lock_fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        _log("SKIP another process owns backup loop"); return
    _log(f"STARTED hours={','.join(map(str,HOURS))} Asia-Tehran pid={os.getpid()}")
    try: _make_backup()
    except Exception as e: _log(f"ERROR startup backup {e}")
    while True:
        delay = _next_delay(datetime.now(TZ))
        waited = 0
        while waited < delay:
            step = min(60, delay - waited); time.sleep(step); waited += step
            _log(f"HEARTBEAT tehran={datetime.now(TZ).isoformat()}")
        try: _make_backup()
        except Exception as e: _log(f"ERROR scheduled backup {e}")

def start_auto_backup_loop():
    if os.environ.get("CIANET_AUTO_BACKUP", "1").strip().lower() in ("0","false","no"):
        return None
    t = threading.Thread(target=_run, name="auto-backup-loop", daemon=True)
    t.start(); return t
