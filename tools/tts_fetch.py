#!/usr/bin/env python3
"""
ZATORI Social Autopilot – Stimme vom eigenen TTS-Dienst holen

Spricht jede "vo"-Zeile einer Reel-Spezifikation einzeln ein und legt 01.wav/mp3 … im Zielordner ab.
Der Dienst wird in content/tts.json beschrieben, damit Skript und Aufgabentext dienstunabhängig bleiben.

Aufruf:
    python3 tools/tts_fetch.py /tmp/reel/spec.json /tmp/reel/audio
    python3 tools/tts_fetch.py --test "Sechsunddreißig Prozent aller Lizenzen werden nie benutzt." /tmp/reel/test.wav

content/tts.json (Beispiel, Felder je nach Dienst):
{
  "url": "https://tts.example.com/v1/synthesize",
  "method": "POST",
  "headers": {"Content-Type": "application/json"},
  "body": {"text": "{text}", "language": "de", "speaker": "david", "speed": 1.0},
  "body_type": "json",                 # json | form
  "response": "audio",                 # audio | json_url:<feld> | json_base64:<feld>
  "format": "wav",                     # Dateiendung der Antwort
  "timeout": 120,
  "sentence_pause": 0.0
}
- "{text}" wird durch den Zeilentext ersetzt (auch verschachtelt in Objekten/Listen).
- Zugangsdaten gehören NICHT in diese Datei: Der Proxy der Cloud-Umgebung injiziert sie je Host
  (Netzwerk-Secret), genau wie beim Instagram-Token.
- Nach jeder Datei wird mit ffprobe geprüft, dass Ton drin ist (Dauer > 0,3 s).
"""
import base64
import json
import os
import subprocess
import sys
import time
import urllib.request
import urllib.error

HERE = os.path.dirname(os.path.abspath(__file__))
CONFIG = os.path.join(HERE, "..", "content", "tts.json")


def load_config(path):
    if not os.path.exists(path):
        sys.exit(f"FEHLER: {path} fehlt. TTS-Dienst ist nicht konfiguriert.")
    with open(path, "r", encoding="utf-8") as fh:
        cfg = json.load(fh)
    if not cfg.get("url"):
        sys.exit(f"FEHLER: In {path} ist keine url gesetzt. TTS-Dienst ist nicht konfiguriert.")
    return cfg


def fill(obj, text):
    if isinstance(obj, str):
        return obj.replace("{text}", text)
    if isinstance(obj, dict):
        return {k: fill(v, text) for k, v in obj.items()}
    if isinstance(obj, list):
        return [fill(v, text) for v in obj]
    return obj


def request(cfg, text):
    body = fill(cfg.get("body", {"text": "{text}"}), text)
    headers = dict(cfg.get("headers", {}))
    method = cfg.get("method", "POST").upper()
    url = cfg["url"]
    data = None
    if method == "GET":
        from urllib.parse import urlencode
        url = url + ("&" if "?" in url else "?") + urlencode(body)
    elif cfg.get("body_type", "json") == "form":
        from urllib.parse import urlencode
        data = urlencode(body).encode()
        headers.setdefault("Content-Type", "application/x-www-form-urlencoded")
    else:
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        headers.setdefault("Content-Type", "application/json")
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=int(cfg.get("timeout", 120))) as r:
        return r.read(), r.headers.get("Content-Type", "")


def to_audio(cfg, raw, ctype):
    mode = cfg.get("response", "audio")
    if mode == "audio":
        return raw
    payload = json.loads(raw.decode("utf-8"))
    kind, _, field = mode.partition(":")
    val = payload
    for part in field.split("."):
        val = val[part]
    if kind == "json_url":
        with urllib.request.urlopen(val, timeout=int(cfg.get("timeout", 120))) as r:
            return r.read()
    if kind == "json_base64":
        return base64.b64decode(val)
    sys.exit(f"FEHLER: unbekannter response-Modus {mode}")


def duration(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", path],
                       capture_output=True, text=True)
    try:
        return float(json.loads(r.stdout)["format"]["duration"])
    except Exception:
        return 0.0


def synth(cfg, text, out_path, tries=2):
    last = None
    for attempt in range(1, tries + 1):
        try:
            raw, ctype = request(cfg, text)
            audio = to_audio(cfg, raw, ctype)
            with open(out_path, "wb") as fh:
                fh.write(audio)
            d = duration(out_path)
            if d < 0.3:
                raise RuntimeError(f"Antwort enthält keinen Ton (Dauer {d:.2f} s, Content-Type {ctype})")
            return d
        except urllib.error.HTTPError as e:
            last = f"HTTP {e.code}: {e.read()[:300]!r}"
        except Exception as e:  # Netzwerk, JSON, Ton
            last = str(e)
        if attempt < tries:
            time.sleep(3)
    sys.exit(f"FEHLER: Stimme für »{text[:60]}…« nicht erhalten: {last}")


def main():
    args = sys.argv[1:]
    cfg_path = CONFIG
    if "--config" in args:
        i = args.index("--config")
        cfg_path = args[i + 1]
        del args[i:i + 2]
    cfg = load_config(cfg_path)
    ext = cfg.get("format", "wav")
    if args and args[0] == "--test":
        text, out = args[1], args[2]
        d = synth(cfg, text, out)
        print(f"OK {out} ({d:.2f} s)")
        return
    if len(args) < 2:
        print(__doc__)
        sys.exit(1)
    spec_path, out_dir = args[0], args[1]
    with open(spec_path, "r", encoding="utf-8") as fh:
        spec = json.load(fh)
    os.makedirs(out_dir, exist_ok=True)
    total = 0.0
    for i, line in enumerate(spec["lines"], 1):
        text = line.get("vo") or line.get("text")
        out = os.path.join(out_dir, f"{i:02d}.{ext}")
        d = synth(cfg, text, out)
        total += d
        print(f"{i:02d} {d:5.2f} s  {text[:70]}")
    print(f"Fertig: {len(spec['lines'])} Zeilen, {total:.1f} s Sprache in {out_dir}")


if __name__ == "__main__":
    main()
