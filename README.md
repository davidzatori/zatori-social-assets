# zatori-social-assets

Öffentliche Bildablage und Werkzeuge für den ZATORI Social Autopilot (Instagram @zatoriai).

- `posts/<datum>-<slug>/01.jpg …` – veröffentlichte Karussell-Slides (Instagram holt sie per Raw-URL)
- `posts/log.json` – Protokoll aller Veröffentlichungen
- `content/pool.md` – Materialpool: Serien, Hooks, Fakten mit Quellen, Regeln
- `tools/make_carousel.py` – erzeugt Slides aus einer JSON-Spezifikation
- `tools/publish_carousel.py` – veröffentlicht einen Slide-Ordner als Karussell
- `posts/reels/<datum>-<slug>/` – tägliches Reel: `spec.json`, `cover.jpg`, `caption.txt`, `timeline.json` (das Video liegt nur auf dem Branch `reel-video`, siehe unten)
- `posts/reels-log.json` – Protokoll aller Reel-Veröffentlichungen
- `tools/make_reel.py` + `tools/reel_capture.js` – rendert aus einer Zeilen-Spezifikation ein 1080×1920-Video (Chromium-Frames → ffmpeg), Stimme je Zeile aus `--audio DIR`
- `content/tts.json` – wo Davids Stimme liegt: lokaler Stimmklon auf dem Mac (`~/thedadofai/stimme`, `mac_command`), optional `url` für einen HTTP-Dienst; `tools/tts_fetch.py` holt die Stimme je Zeile von so einem Dienst. Keine Schlüssel im Repo
- `tools/reel_push.sh` – legt `reel.mp4` per Force-Push auf den Orphan-Branch `reel-video` (ohne Historie, täglich ersetzt; hält `main` klein). Der Branch `reel-2026-11-28-ki-abo-friedhof` ist ein leerer Testrest und kann in GitHub gelöscht werden
- `tools/publish_reel.py` – veröffentlicht ein Reel (REELS-Container, `is_ai_generated`, `--branch`, `--dry-run`)

- `telegram/` – Telegram-Autopilot für die ZATORI NATION: `plan.md` (Wochenplan und Regeln), `tg.py` (senden, IDs erkennen), `config.json` (Gruppen- und Themen-IDs), `log.json` (Protokoll). Gesendet wird per GitHub Actions (`.github/workflows/telegram.yml`) aus `telegram/outbox/`; der Bot-Token liegt nur als Repository-Secret `TELEGRAM_BOT_TOKEN`.

Bilder in diesem Repo sind öffentlich, weil sie ohnehin auf Instagram erscheinen. Hier liegen keine Zugangsdaten.
