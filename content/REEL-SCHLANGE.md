# Reel-Schlange (fertige Videos, 2× täglich)

Davids Entscheidung vom 21.12.2026: Die fertigen, von ihm abgenommenen Reels (Klick-Welt K…, News V…,
Weihnachten W… aus `~/thedadofai/trailer-ein-tag`) gehen automatisch auf Instagram @zatoriai, **zwei pro Tag:
07:30 und 17:00 (Europe/Berlin)**. Nur Instagram. TikTok und Shorts postet David weiter selbst.

## Dateien

- Steuerung: `content/reel-schlange.json` (main). Ein Eintrag je Video: `id`, `titel`, `prioritaet` (kleiner = früher),
  `status` (`frei` / `gepostet` / `gesperrt`), `abgenommen` (muss `ja` sein), `thema`, `sprechtext` (wörtlich, falls
  bekannt), `quelle_im_video`, `cta_im_video`, `nicht_vor` (frühestes Datum), `nur_am` (nur an genau diesem Datum,
  z. B. Heiligabend), `gepostet` (Datum, Platz, Permalink).
- Videos: Branch `reel-schlange` (wird NIE per Force-Push ersetzt, nur ergänzt), Ordner `posts/schlange/<id>/` mit
  `reel.mp4` (9:16, H.264, unter 95 MB) und `cover.jpg`.
- Veröffentlichen: DIREKT mit `python3 tools/publish_reel.py posts/schlange/<id> <caption> --branch reel-schlange
  --schlange <id> --platz <platz>`, wie beim täglichen Karussell. Der Zugang kommt aus dem Netzwerk-Secret der
  Cloud-Umgebung „Standard“; die Aufgabe muss in dieser Umgebung laufen. NICHT über `instagram/outbox/`: GitHub Actions
  ist seit 21.12.2026 gesperrt (Davids Entscheidung 22.12.: vorerst ohne GitHub-Zahlung weiter).
- Log: `posts/reels-log.json` (gemeinsam mit dem alten Hook-Reel-Autopiloten). Einträge der Schlange haben
  `"quelle": "schlange"` und `"platz": "morgen"` oder `"abend"`.

## Auswahl pro Lauf

1. Platz bestimmen: Lauf vor 12:00 Berlin = `morgen`, sonst `abend`.
2. Sperre: Gibt es in `posts/reels-log.json` schon einen Eintrag mit heutigem Datum, `quelle` `schlange` und diesem
   `platz`, ist der Platz belegt → nichts tun. Fehlt die Datei noch, ist der Platz frei.
3. Kandidaten: `status` `frei`, `abgenommen` `ja`, `nicht_vor` leer oder ≤ heute, `nur_am` leer oder = heute.
   Ein Eintrag mit `nur_am` = heute geht immer vor. Sonst kleinste `prioritaet`.
4. Nie dasselbe Video zweimal. Nie zwei Videos derselben Serie direkt nacheinander, wenn ein anderes frei ist
   (Abwechslung News/Klick-Welt), außer `nur_am` verlangt es.
5. Schlange leer: nichts posten, David kurz Bescheid geben (welche Videos noch auf Abnahme warten, falls bekannt).

## Caption: immer neu, maximal viral (Davids Vorgabe 21.12.2026)

Jede Caption wird frisch geschrieben, auch wenn es zu dem Video schon eine alte Caption gibt. Ton: **frechste Stufe**,
wie gesprochen, direkt, provokant, Umgangssprache erlaubt („kriegst“, „Kein Witz“), Du-Form, kurze Sätze, wenig Kommas.

Aufbau:
1. **Zeile 1 = Hook**, höchstens 12 Wörter, stoppt den Daumen. Eine neue Zuspitzung des Video-Hooks, nicht wörtlich
   dieselbe Zeile wie im Video. Muster: Provokation, Tabubruch, „Du bist nicht X. Du bist Y.“, unbequeme Wahrheit.
2. 2 bis 4 sehr kurze Absätze: der Schmerz des Zuschauers, ein Bild aus seinem Alltag, die Wendung.
3. Wenn im Video eine Zahl vorkommt: Quelle aus `quelle_im_video` in einer kurzen Zeile.
4. **Genau ein CTA**, passend zu `cta_im_video` (sagt das Video „Kommentier Check“, dann heißt der CTA genau so).
   Sonst abwechselnd: „Warteliste: Link in Bio“ / Stichwort kommentieren (ein Wort in Großbuchstaben) /
   „Schick das dem Kollegen, der …“ (Share-Trigger, zählt am meisten) / „Speichern.“
5. 3 bis 5 Hashtags am Ende, immer mit #ZATORIAI, sonst themenpassend und deutsch (#KI #Selbstständig
   #Unternehmer #Automatisierung #Makler #Handwerk #Vertrieb …).

Länge 300 bis 900 Zeichen. Emojis sparsam (0 bis 2). Keine Links. Nie siezen.

Grenzen (gelten auch in der frechsten Stufe): keine Preise/Tarife, keine Verdienst- oder Einkommensversprechen, keine
erfundenen Zahlen, keine Kundennamen, keine Beleidigung realer Personen oder Gruppen, keine Angst-Mache mit Gesundheit
oder Recht, keine Spitzenstellung („die beste“, „Nummer 1“), keine Wettbewerber schlechtmachen. Das Video ist von
David abgenommen und wird unverändert gepostet. Der Publisher setzt `is_ai_generated`.

## Neues Video aufnehmen (nach Davids Abnahme)

Wer ein Video abnimmt (Chat oder Aufgabe), trägt es so ein:
1. In der Status-Datei auf dem Mac die Zeile `- <Datum>: von David abgenommen` ergänzen (wie bei K8/K9).
2. `reel.mp4` (das 9x16-Video) und `cover.jpg` (Bild bei 2 s: `ffmpeg -ss 2 -i … -frames:v 1 -q:v 3 cover.jpg`) auf
   den Branch `reel-schlange` unter `posts/schlange/<id>/` committen und pushen (nicht force).
3. Eintrag in `content/reel-schlange.json` auf main ergänzen (Sprechtext wörtlich aus dem Auftrag, `nur_am` bei
   datumsgebundenen Videos wie Heiligabend, News bekommen eine kleine `prioritaet`, damit sie frisch rausgehen).

Der tägliche Auffüll-Lauf (06:40, Davids Mac) macht das zusätzlich automatisch für jede Status-Datei mit
„von David abgenommen“, deren Video noch nicht in der Schlange ist.
