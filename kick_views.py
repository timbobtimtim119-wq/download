#!/usr/bin/env python3
# kick_views.py — licensed Kick clip/live tool
from __future__ import annotations

import json
import os
import random
import re
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Optional, Dict, Any, List, Tuple
from urllib.parse import urljoin

# ── runtime bootstrap ─────────────────────────────────────────────
# When frozen (the .exe) all deps are already inside the binary.
# When run as .py, pull missing packages into a hidden TEMP folder.
def _bootstrap():
    if getattr(sys, "frozen", False):
        return  # PyInstaller already packed everything
    try:
        from bootstrap import ensure_deps
        ensure_deps(silent=True)
    except Exception:
        pass

_bootstrap()

try:
    import requests
    from requests.adapters import HTTPAdapter
except ImportError as e:
    print("  [ERR] requests missing and could not be installed.")
    print("  This .exe was not built correctly. Rebuild with build.bat")
    print(" ", e)
    input("  Press Enter to exit...")
    sys.exit(1)

from shared_license import validate_key, format_key, _canon

# ── paths / license store (hidden TEMP — not next to the exe) ──────
def app_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def _license_dir() -> Path:
    """Hidden folder under LOCALAPPDATA / TEMP — same namespace as bootstrap."""
    import hashlib
    base = os.environ.get("LOCALAPPDATA") or os.environ.get("TEMP") or os.environ.get("TMP")
    if not base:
        base = str(Path.home() / ".cache")
    tag = hashlib.sha1(b"kick-views-runtime-v1").hexdigest()[:12]
    d = Path(base) / f".{tag}"
    d.mkdir(parents=True, exist_ok=True)
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.kernel32.SetFileAttributesW(str(d), 0x02)  # HIDDEN
        except Exception:
            pass
    return d


LICENSE_FILE = _license_dir() / "license.key"


def load_saved_license() -> Optional[str]:
    try:
        if LICENSE_FILE.is_file():
            raw = LICENSE_FILE.read_text(encoding="utf-8").strip()
            if validate_key(raw):
                return _canon(raw)
    except Exception:
        pass
    return None


def save_license(key: str) -> None:
    LICENSE_FILE.write_text(format_key(key) + "\n", encoding="utf-8")


def license_gate() -> bool:
    saved = load_saved_license()
    if saved:
        print(f"  {GREEN}license ok{R}  {DIM}{format_key(saved)}{R}")
        return True
    print(f"  {YELLOW}license required{R}")
    print(f"  {DIM}get a key from the Discord bot · 16 characters{R}")
    print()
    for attempt in range(5):
        print(f"  {GREEN}+ license key > {R}", end="", flush=True)
        try:
            entered = input().strip()
        except EOFError:
            return False
        if validate_key(entered):
            save_license(entered)
            print(f"  {GREEN}licensed · saved to {LICENSE_FILE.name}{R}")
            print()
            return True
        print(f"  {RED}invalid key{R}")
    return False


# ── console ─────────────────────────────────────────────────────────
def _ansi():
    if sys.platform != "win32":
        return
    try:
        import ctypes
        h = ctypes.windll.kernel32.GetStdHandle(-11)
        mode = ctypes.c_uint32()
        if ctypes.windll.kernel32.GetConsoleMode(h, ctypes.byref(mode)):
            ctypes.windll.kernel32.SetConsoleMode(h, mode.value | 0x0004)
    except Exception:
        pass

_ansi()

R = "\033[0m"
DIM = "\033[2m"
GREEN = "\033[92m"
YELLOW = "\033[93m"
RED = "\033[91m"
WHITE = "\033[97m"
RAINBOW = ["\033[91m", "\033[93m", "\033[92m", "\033[96m", "\033[94m", "\033[95m"]

ART = r"""
                    ████                        
                 ████████████                   
              ██████████████████                
            ████████████████████████            
          ████████████████████████████          
        ████████████████████████████████        
       ██████████████████████████████████       
      ████████████████████████████████████      
     ████████████      ████      ██████████     
    ██████████            ██            ██████    
   ████████                                  ████   
  ████████                                    ████  
 ████████                                      ████ 
 ████████          ████          ████          ████ 
 ████████         ██████        ██████         ████ 
 ████████          ████          ████          ████ 
 ████████                                      ████ 
  ████████              ████████              ████  
   ████████            ██████████            ████   
    ████████            ████████            ████    
     ████████                              ████     
      ████████                            ████      
       ██████████                      ██████       
        ████████████████████████████████████        
          ████████████████████████████████          
            ████████████████████████████            
              ██████████████████████                
                 ████████████████                   
                    ████████                        
"""


def rainbow_art(text: str) -> str:
    out = []
    for i, line in enumerate(text.splitlines()):
        if not line.strip():
            out.append(line)
            continue
        buf = []
        for j, ch in enumerate(line):
            buf.append(ch if ch == " " else RAINBOW[(i + j) % len(RAINBOW)] + ch)
        out.append("".join(buf) + R)
    return "\n".join(out)


def clear():
    os.system("cls" if sys.platform == "win32" else "clear")


def banner():
    clear()
    try:
        sys.stdout.write("\033]0;kick clip views\007")
        sys.stdout.flush()
    except Exception:
        pass
    print(rainbow_art(ART))
    print(f"  {DIM}kick views  ·  licensed{R}")
    print()


# ── engine (clips + basic live HTTP path) ───────────────────────────
CLIP_ID_RE = re.compile(r"(clip_[\w-]+)", re.IGNORECASE)
CHANNEL_RE = re.compile(
    r"(?:https?://)?(?:www\.)?kick\.com/([A-Za-z0-9_-]+)(?:[/?#].*)?$",
    re.I,
)
M3U8_RE = re.compile(r"https://[^\s\"'<>\\]+?\.m3u8[^\s\"'<>\\]*", re.I)
_NOT = {"api", "video", "videos", "clip", "clips", "categories", "category", "search", "login", "browse"}

UAS = [
    "Mozilla/5.0 (iPhone; CPU iPhone OS 17_2 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1",
    "Mozilla/5.0 (Linux; Android 14; SM-S911B) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
]

_local = threading.local()


def extract_clip_id(text: str) -> Optional[str]:
    m = CLIP_ID_RE.search(text or "")
    return m.group(1) if m else None


def extract_slug(text: str) -> Optional[str]:
    text = (text or "").strip()
    if extract_clip_id(text):
        return None
    m = CHANNEL_RE.match(text)
    if m and m.group(1).lower() not in _NOT:
        return m.group(1)
    if re.fullmatch(r"[A-Za-z0-9_-]{2,40}", text) and not text.lower().startswith("clip_"):
        if text.lower() not in _NOT:
            return text
    return None


def make_session() -> requests.Session:
    s = requests.Session()
    s.headers.update({
        "User-Agent": random.choice(UAS),
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": "en-US,en;q=0.9",
        "Origin": "https://kick.com",
        "Referer": "https://kick.com/",
        "Connection": "keep-alive",
    })
    ad = HTTPAdapter(pool_connections=32, pool_maxsize=32, max_retries=1)
    s.mount("https://", ad)
    return s


def session() -> requests.Session:
    s = getattr(_local, "s", None)
    if s is None:
        s = make_session()
        _local.s = s
    return s


def get_clip_views(clip_id: str) -> Optional[int]:
    s = make_session()
    for url in (
        f"https://mobile.kick.com/api/v1/clips/{clip_id}",
        f"https://kick.com/api/v2/clips/{clip_id}",
    ):
        try:
            r = s.get(url, timeout=8)
            if r.status_code == 200:
                data = r.json()
                clip = data.get("clip") or data.get("data") or data
                if isinstance(clip, dict):
                    vc = clip.get("view_count", clip.get("views"))
                    if vc is not None:
                        return int(vc)
        except Exception:
            continue
    return None


def _walk_media(obj, found: List[str]):
    if isinstance(obj, dict):
        for v in obj.values():
            if isinstance(v, str) and v.startswith("http") and any(
                x in v.lower() for x in (".m3u8", ".mp4", "playback", "video")
            ):
                if v not in found:
                    found.append(v)
            else:
                _walk_media(v, found)
    elif isinstance(obj, list):
        for i in obj[:25]:
            _walk_media(i, found)


def resolve_media(clip_id: str) -> List[str]:
    s = make_session()
    found: List[str] = []
    for url in (
        f"https://mobile.kick.com/api/v1/clips/{clip_id}",
        f"https://kick.com/api/v2/clips/{clip_id}",
    ):
        try:
            r = s.get(url, timeout=10)
            if r.status_code != 200:
                continue
            try:
                _walk_media(r.json(), found)
            except Exception:
                pass
            for m in M3U8_RE.finditer(r.text or ""):
                if m.group(0) not in found:
                    found.append(m.group(0))
            if found:
                break
        except Exception:
            continue
    return found


def pull_segments(s: requests.Session, m3u8: str, n: int = 2) -> int:
    hits = 0
    try:
        r = s.get(m3u8, headers={**dict(s.headers), "Accept": "*/*", "Referer": "https://kick.com/"}, timeout=8)
        if r.status_code != 200:
            return 0
        hits += 1
        base = m3u8.rsplit("/", 1)[0] + "/"
        segs = []
        for line in (r.text or "").splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            segs.append(line if line.startswith("http") else urljoin(base, line))
        for seg in segs[:n]:
            try:
                sr = s.get(seg, headers={**dict(s.headers), "Accept": "*/*"}, timeout=6, stream=True)
                next(sr.iter_content(1024), None)
                sr.close()
                if 200 <= sr.status_code < 300:
                    hits += 1
            except Exception:
                continue
    except Exception:
        pass
    return hits


def send_one_clip(clip_id: str, media: List[str]) -> bool:
    s = session()
    api_ok = media_ok = False
    local = list(media)
    for api in (
        f"https://mobile.kick.com/api/v1/clips/{clip_id}",
        f"https://mobile.kick.com/api/v2/clips/{clip_id}",
    ):
        try:
            r = s.get(api, timeout=7)
            if r.status_code == 200:
                api_ok = True
                if not local:
                    try:
                        _walk_media(r.json(), local)
                    except Exception:
                        pass
                break
            if r.status_code == 429:
                time.sleep(0.4)
                return False
        except Exception:
            continue
    if local:
        t = random.choice(local[:3])
        if ".m3u8" in t.lower():
            media_ok = pull_segments(s, t, 2) > 0
        else:
            try:
                r = s.get(t, headers={**dict(s.headers), "Accept": "*/*", "Range": "bytes=0-16383"}, timeout=6, stream=True)
                next(r.iter_content(1024), None)
                r.close()
                media_ok = 200 <= r.status_code < 300 or r.status_code == 206
            except Exception:
                pass
    time.sleep(random.uniform(0.08, 0.35))
    return bool(api_ok or media_ok)


def run_job(clip_id: str, amount: int, workers: int = 40) -> dict:
    media = resolve_media(clip_id)
    views_before = get_clip_views(clip_id)
    ok = bad = 0
    lock = threading.Lock()
    start = time.time()
    stop = threading.Event()

    def ui():
        while not stop.wait(0.12):
            with lock:
                o, b = ok, bad
            elapsed = max(0.01, time.time() - start)
            rps = o / elapsed
            vc = views_before if views_before is not None else "?"
            sys.stdout.write(
                f"\r{GREEN}views sent: {o}/{amount} | views count: {vc} | "
                f"rps: {rps:.1f} | status: running | licensed{R}   "
            )
            sys.stdout.flush()

    threading.Thread(target=ui, daemon=True).start()
    workers = max(8, min(workers, 60))

    def task(_):
        return send_one_clip(clip_id, media)

    with ThreadPoolExecutor(max_workers=workers) as pool:
        futs = [pool.submit(task) for _ in range(amount)]
        for f in as_completed(futs):
            try:
                success = bool(f.result())
            except Exception:
                success = False
            with lock:
                if success:
                    ok += 1
                else:
                    bad += 1

    stop.set()
    time.sleep(0.15)
    time.sleep(1.5)
    views_after = get_clip_views(clip_id)
    elapsed = max(0.01, time.time() - start)
    gained = None
    if views_before is not None and views_after is not None:
        gained = max(0, views_after - views_before)
    return {
        "success": ok,
        "failed": bad,
        "elapsed": round(elapsed, 2),
        "rps": round(ok / elapsed, 1),
        "views_before": views_before,
        "views_after": views_after,
        "gained": gained,
    }


def main():
    banner()
    if not license_gate():
        print(f"{RED}no valid license — exiting{R}")
        return 1

    print(f"  {GREEN}+ clip url/id > {R}", end="", flush=True)
    raw = input().strip()
    clip_id = extract_clip_id(raw)
    if not clip_id:
        print(f"{RED}need a clip id / clip URL (clip_…){R}")
        return 1

    print(f"  {GREEN}+ how much views to send to {WHITE}{clip_id}{GREEN} > {R}", end="", flush=True)
    try:
        amount = int(input().strip().replace(",", ""))
    except Exception:
        print(f"{RED}bad amount{R}")
        return 1
    if amount < 1:
        return 1
    amount = min(amount, 200_000)

    print()
    result = run_job(clip_id, amount, workers=min(60, max(20, amount // 40)))
    vc = result.get("views_after") or result.get("views_before")
    print(
        f"\r{GREEN}views sent: {result['success']}/{amount} | views count: {vc if vc is not None else '?'} | "
        f"rps: {result['rps']:.1f} | status: success | licensed{R}   "
    )
    print()
    line = f"  {DIM}elapsed {result['elapsed']}s · ok {result['success']} · fail {result['failed']}"
    if result.get("gained") is not None:
        line += f" · kick +{result['gained']}"
    print(line + R)
    print()
    return 0


def _run_safe():
    """Keep the console open on any uncaught error so users see the message."""
    try:
        main()
    except SystemExit:
        raise
    except Exception as e:
        print()
        print(f"  [ERR] crash: {e}")
        import traceback
        traceback.print_exc()
        print()
        input("  Press Enter to exit...")
        raise SystemExit(1)



if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        print(f"\n{YELLOW}stopped{R}")
        raise SystemExit(130)
    except Exception as e:
        print()
        print(f"  [ERR] crash: {e}")
        import traceback
        traceback.print_exc()
        print()
        try:
            input("  Press Enter to exit...")
        except Exception:
            pass
        raise SystemExit(1)
