#!/usr/bin/env python3
"""
ZATORI Social Autopilot – Reel auf Instagram veröffentlichen

Nimmt einen Reel-Ordner (reel.mp4, cover.jpg), der bereits auf GitHub gepusht ist,
und eine Caption-Datei. Legt den REELS-Container an, wartet auf FINISHED und
veröffentlicht. Das Reel wird als KI-generiert gekennzeichnet (is_ai_generated).

Der Instagram-Token wird NICHT übergeben: Der Proxy der Cloud-Umgebung setzt ihn
automatisch für graph.instagram.com ein.

Aufruf:
    python3 tools/publish_reel.py posts/reels/2026-11-28-ki-abo-friedhof caption.txt
    python3 tools/publish_reel.py posts/reels/2026-11-28-ki-abo-friedhof caption.txt --dry-run

--dry-run legt den Container an und wartet auf FINISHED, veröffentlicht aber nicht.
--branch reel-video: Video und Cover liegen auf dem Branch aus tools/reel_push.sh (Standard: main).
--hook h03: verwendeter Hook-Clip, wird mit ins Log geschrieben.
--schlange <id> --platz morgen|abend: Video aus der Reel-Schlange (content/REEL-SCHLANGE.md), kommt mit ins Log.
Schreibt bei Erfolg einen Eintrag in posts/reels-log.json (Datum, Ordner, Media-ID, Permalink).
"""
import json
import os
import subprocess
import sys
import time

os.environ["TZ"] = "Europe/Berlin"
time.tzset()

API = "https://graph.instagram.com/v21.0"
RAW = "https://raw.githubusercontent.com/davidzatori/zatori-social-assets/main"
LOG = "posts/reels-log.json"


def curl(args):
    out = subprocess.run(["curl", "-sS"] + args, capture_output=True, text=True, timeout=90)
    try:
        return json.loads(out.stdout)
    except json.JSONDecodeError:
        return {"error": {"message": f"Keine JSON-Antwort: {out.stdout[:300]} {out.stderr[:300]}"}}


TOKEN = os.environ.get("IG_TOKEN", "").strip()  # GitHub Actions: Repository-Secret; sonst setzt der Proxy ihn


def post(path, data):
    args = ["-X", "POST", f"{API}/{path}"]
    if TOKEN:
        args += ["--data-urlencode", f"access_token={TOKEN}"]
    for k, v in data.items():
        args += ["--data-urlencode", f"{k}={v}"]
    return curl(args)


def get(path, fields):
    url = f"{API}/{path}?fields={fields}"
    if TOKEN:
        url += "&access_token=" + TOKEN
    return curl([url])


def fail(msg, payload=None):
    print("FEHLER:", msg)
    if payload is not None:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    sys.exit(1)


def public(url):
    # HEAD statt Voll-Download: große Videos haben aus der Cloud-Umgebung den 60-s-Timeout gerissen (22.12.2026).
    code = subprocess.run(["curl", "-sS", "-I", "-L", "-o", "/dev/null", "-w", "%{http_code}", url],
                          capture_output=True, text=True, timeout=60).stdout.strip()
    return code == "200"


def wait_finished(container_id, tries=40, delay=15):
    st = {}
    for _ in range(tries):
        st = get(container_id, "status_code,status")
        code = st.get("status_code")
        if code == "FINISHED":
            return st
        if code in ("ERROR", "EXPIRED"):
            fail(f"Container {container_id} im Status {code}", st)
        time.sleep(delay)
    fail(f"Container {container_id} wurde nicht fertig", st)


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        sys.exit(1)
    folder = sys.argv[1].rstrip("/")
    caption_file = sys.argv[2]
    dry = "--dry-run" in sys.argv
    branch = "main"
    if "--branch" in sys.argv:
        branch = sys.argv[sys.argv.index("--branch") + 1]
    raw = RAW.rsplit("/main", 1)[0] + "/" + branch
    hook = sys.argv[sys.argv.index("--hook") + 1] if "--hook" in sys.argv else None
    schlange = sys.argv[sys.argv.index("--schlange") + 1] if "--schlange" in sys.argv else None
    platz = sys.argv[sys.argv.index("--platz") + 1] if "--platz" in sys.argv else None
    if schlange and platz not in ("morgen", "abend"):
        fail("--schlange braucht --platz morgen oder abend")

    video = os.path.join(folder, "reel.mp4")
    cover = os.path.join(folder, "cover.jpg")
    if not os.path.exists(video):
        fail(f"{video} fehlt")
    size_mb = os.path.getsize(video) / 1e6
    if size_mb > 95:
        fail(f"Video zu groß ({size_mb:.1f} MB), GitHub-Raw liefert nur bis 100 MB")
    with open(caption_file, "r", encoding="utf-8") as fh:
        caption = fh.read().strip()
    if len(caption) > 2200:
        fail(f"Caption zu lang ({len(caption)} Zeichen, max. 2200)")
    if caption.count("#") > 5:
        fail("Mehr als 5 Hashtags in der Caption")

    video_url = f"{raw}/{folder}/reel.mp4"
    cover_url = f"{raw}/{folder}/cover.jpg" if os.path.exists(cover) else None
    for u in [video_url] + ([cover_url] if cover_url else []):
        if not public(u):
            fail(f"Nicht öffentlich erreichbar: {u}. Wurde gepusht?")
    print(f"Video öffentlich erreichbar ({size_mb:.1f} MB).")

    data = {"media_type": "REELS", "video_url": video_url, "caption": caption,
            "share_to_feed": "true", "is_ai_generated": "true"}
    if cover_url:
        data["cover_url"] = cover_url
    r = post("me/media", data)
    if "id" not in r:
        fail("Reel-Container fehlgeschlagen", r)
    container = r["id"]
    print("Reel-Container:", container)
    st = wait_finished(container)
    print("Container fertig:", container, st.get("status", ""))

    if dry:
        print("DRY RUN: nicht veröffentlicht. Container verfällt nach 24 h.")
        return

    r = post("me/media_publish", {"creation_id": container})
    if "id" not in r:
        fail("Veröffentlichung fehlgeschlagen", r)
    media_id = r["id"]
    info = get(media_id, "permalink,timestamp")
    entry = {
        "date": time.strftime("%Y-%m-%d"),
        "folder": folder,
        "media_id": media_id,
        "permalink": info.get("permalink"),
        "branch": branch,
        "hook": hook,
        "quelle": "schlange" if schlange else "hook",
        "schlange_id": schlange,
        "platz": platz,
        "caption_first_line": caption.splitlines()[0][:120],
    }
    log = []
    if os.path.exists(LOG):
        with open(LOG, "r", encoding="utf-8") as fh:
            log = json.load(fh)
    log.append(entry)
    with open(LOG, "w", encoding="utf-8") as fh:
        json.dump(log, fh, ensure_ascii=False, indent=2)
    print("VERÖFFENTLICHT:", json.dumps(entry, ensure_ascii=False))


if __name__ == "__main__":
    main()
