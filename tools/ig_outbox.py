#!/usr/bin/env python3
"""
ZATORI Social Autopilot – Instagram-Outbox (läuft in GitHub Actions, .github/workflows/instagram.yml)

Die Cloud-Aufgaben veröffentlichen nicht mehr selbst. Sie legen einen Auftrag als JSON in
instagram/outbox/ ab und pushen. Dieser Lauf veröffentlicht mit dem Repository-Secret IG_TOKEN
und legt den Auftrag danach nach instagram/sent/ (mit Ergebnis) oder instagram/failed/ (mit Fehler).

Auftrag (instagram/outbox/<YYYY-MM-DD>-<art>-<platz|post>-<id>.json):
{
  "art": "reel" | "karussell",
  "ordner": "posts/schlange/k4-chat",      # bei reel: Ordner mit reel.mp4 + cover.jpg
  "branch": "reel-schlange",               # nur reel, Standard main
  "caption": "…",
  "schlange_id": "k4-chat", "platz": "morgen",   # nur Reel-Schlange
  "hook": "h03",                           # nur alter Hook-Reel-Autopilot
  "dry_run": false
}

Aufruf: python3 tools/ig_outbox.py flush | check
"""
import glob
import json
import os
import subprocess
import sys
import time

os.environ["TZ"] = "Europe/Berlin"
time.tzset()

OUT, SENT, FAILED = "instagram/outbox", "instagram/sent", "instagram/failed"
SCHLANGE = "content/reel-schlange.json"


def sauber(text):
    tok = os.environ.get("IG_TOKEN", "")
    return text.replace(tok, "***") if tok else text


def check():
    tok = os.environ.get("IG_TOKEN", "").strip()
    if not tok:
        res = "FEHLER kein Repository-Secret IG_TOKEN"
    else:
        out = subprocess.run(["curl", "-sS", f"https://graph.instagram.com/v21.0/me?fields=username&access_token={tok}"],
                             capture_output=True, text=True, timeout=60).stdout
        try:
            d = json.loads(out)
            res = f"OK {d['username']}" if "username" in d else f"FEHLER {d.get('error', {}).get('code')} {d.get('error', {}).get('message')}"
        except Exception:
            res = "FEHLER keine JSON-Antwort"
    os.makedirs("instagram", exist_ok=True)
    with open("instagram/status.txt", "a", encoding="utf-8") as fh:
        fh.write(f"{time.strftime('%Y-%m-%d %H:%M')} {sauber(res)}\n")
    print(sauber(res))
    return res.startswith("OK")


def schlange_markieren(sid, platz, permalink):
    if not os.path.exists(SCHLANGE):
        return
    q = json.load(open(SCHLANGE, encoding="utf-8"))
    for e in q.get("eintraege", []):
        if e.get("id") == sid:
            e["status"] = "gepostet"
            e["gepostet"] = {"datum": time.strftime("%Y-%m-%d"), "platz": platz, "permalink": permalink}
    json.dump(q, open(SCHLANGE, "w", encoding="utf-8"), ensure_ascii=False, indent=2)


def letzter_log(pfad):
    try:
        return json.load(open(pfad, encoding="utf-8"))[-1]
    except Exception:
        return {}


def flush():
    os.makedirs(SENT, exist_ok=True)
    os.makedirs(FAILED, exist_ok=True)
    auftraege = sorted(glob.glob(f"{OUT}/*.json"))
    if not auftraege:
        print("Outbox leer.")
        return
    for pfad in auftraege:
        name = os.path.basename(pfad)
        job = json.load(open(pfad, encoding="utf-8"))
        # Nur Aufträge von heute: liegengebliebene (z. B. nach einer Sperre) nie gesammelt nachposten
        if name[:10] < time.strftime("%Y-%m-%d"):
            job["ergebnis"] = {"zeit": time.strftime("%Y-%m-%d %H:%M"), "ok": False, "ausgabe": "verfallen: Auftrag nicht vom heutigen Tag"}
            json.dump(job, open(f"{FAILED}/{name}", "w", encoding="utf-8"), ensure_ascii=False, indent=2)
            os.remove(pfad)
            continue
        cap = "/tmp/caption.txt"
        open(cap, "w", encoding="utf-8").write(job.get("caption", ""))
        if job.get("art") == "reel":
            cmd = ["python3", "tools/publish_reel.py", job["ordner"], cap, "--branch", job.get("branch", "main")]
            if job.get("schlange_id"):
                cmd += ["--schlange", job["schlange_id"], "--platz", job.get("platz", "abend")]
            if job.get("hook"):
                cmd += ["--hook", job["hook"]]
            log = "posts/reels-log.json"
        else:
            cmd = ["python3", "tools/publish_carousel.py", job["ordner"], cap]
            log = "posts/log.json"
        if job.get("dry_run"):
            cmd.append("--dry-run")
        # Reel-Video liegt auf einem anderen Branch: Dateien für die lokalen Prüfungen holen
        if job.get("art") == "reel" and job.get("branch", "main") != "main":
            os.makedirs(job["ordner"], exist_ok=True)
            for f in ("reel.mp4", "cover.jpg"):
                subprocess.run(["git", "show", f"origin/{job['branch']}:{job['ordner']}/{f}"],
                               stdout=open(f"{job['ordner']}/{f}", "wb"), check=False)
        vorher = letzter_log(log)
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=1500)
        ausgabe = sauber((r.stdout + "\n" + r.stderr).strip())[-3000:]
        print(f"== {name}\n{ausgabe}")
        nachher = letzter_log(log)
        ok = r.returncode == 0
        job["ergebnis"] = {"zeit": time.strftime("%Y-%m-%d %H:%M"), "ok": ok, "ausgabe": ausgabe[-1200:]}
        if ok and not job.get("dry_run") and nachher != vorher:
            job["ergebnis"]["permalink"] = nachher.get("permalink")
            if job.get("schlange_id"):
                schlange_markieren(job["schlange_id"], job.get("platz"), nachher.get("permalink"))
        ziel = SENT if ok else FAILED
        json.dump(job, open(f"{ziel}/{name}", "w", encoding="utf-8"), ensure_ascii=False, indent=2)
        os.remove(pfad)
        # Reel-Dateien vom Video-Branch nicht auf main liegen lassen
        if job.get("art") == "reel" and job.get("branch", "main") != "main":
            for f in ("reel.mp4", "cover.jpg"):
                try:
                    os.remove(f"{job['ordner']}/{f}")
                except FileNotFoundError:
                    pass


if __name__ == "__main__":
    aktion = sys.argv[1] if len(sys.argv) > 1 else "flush"
    if aktion == "check":
        sys.exit(0 if check() else 1)
    if not check():
        print("Instagram-Zugang ungültig: Aufträge bleiben in der Outbox.")
        sys.exit(1)
    flush()
