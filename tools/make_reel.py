#!/usr/bin/env python3
"""
ZATORI Social Autopilot – Reel-Generator

Erzeugt aus einer JSON-Spezifikation ein Hochformat-Video (1080x1920, H.264, AAC)
im ZATORI-Look nach der Video-Spezifikation: Grund #0B0B0C, Schrift #F4F3F0,
Akzent #E10600 nur am Peak, Inter 500/700/800, negative Laufweite, Safe Zone
(oben 260, unten 520, links 120, rechts 200), Maskenreveal, Staffelung,
Korn 5,5 %, Vignette, Zähler linear. Kein KI-Schriftzug im Bild (Kennzeichnung über den
Plattform-Schalter, Gesamtkonzept 21.11.2026).

Aufruf:
    python3 tools/make_reel.py spec.json posts/reels/2026-11-28-ki-abo-friedhof [--audio DIR] [--fps 30]
    python3 tools/make_reel.py spec.json posts/reels/… --audio DIR --frames 1.3,8.5,43   (nur Vorschau-JPGs nach <ziel>/frames/)

Spec-Format (JSON):
{
  "kicker": "ABO-FRIEDHOF",
  "lines": [
    {"kind": "hook",  "vo": "KI-Tools sind der neue Abo-Friedhof.", "text": "KI-Tools sind der neue Abo-Friedhof", "sub": "Das Muster ist alt."},
    {"kind": "stat",  "vo": "Die Ausgaben dafür sind in einem Jahr um hundertacht Prozent gestiegen.", "value": "+108 %", "text": "mehr Ausgaben für KI-Apps"},
    {"kind": "point", "n": 1, "vo": "Jeder testet ein Tool, keiner kündigt es.", "text": "Jeder testet, keiner kündigt"},
    {"kind": "quote", "vo": "Ein KI-Abo ist auch nur ein Abo.", "text": "Ein KI-Abo ist auch nur ein Abo.", "peak": true},
    {"kind": "cta",   "vo": "Folge ZATORI AI für KI-Automatisierung ohne Buzzwords.", "text": "Folge @zatoriai", "sub": "KI-Automatisierung ohne Buzzwords"}
  ],
  "source": "Quelle: Zylo SaaS Management Index 2026",
  "audio": {"tempo": 1.14, "gap": 0.30}
}

- "vo": gesprochener Text (Zahlen ausgeschrieben). "text": verdichtete Einblendung (3 bis 8 Wörter).
- Audio: im Ordner --audio liegen 01.mp3, 02.mp3 … je Zeile (gleiche Reihenfolge). Fehlt eine
  Datei, wird die Dauer aus der Textlänge geschätzt und die Spur dort still gelassen.
- "peak": true auf genau einer Zeile; nur dort erscheint die Akzentfarbe.
- "hook_clip": {"file": "/pfad/h07.mov", "from": 0.0, "to": 4.8} (optional): gefilmter Hook von David, läuft
  VOR der Datenstrecke (max. 8 s), wird auf 1080x1920/30 fps normiert und auf -14 LUFS gebracht; das Cover
  kommt dann aus dem Clip. Die erste "hook"-Zeile der Spec entfällt in dem Fall (Davids Satz ist der Hook).
- Ausgabe: reel.mp4, cover.jpg, spec.json, timeline.json im Zielordner.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
FONTS = os.path.join(HERE, "fonts")
CAPTURE = os.path.join(HERE, "reel_capture.js")

W, H = 1080, 1920
FPS = 30


def run(cmd, **kw):
    r = subprocess.run(cmd, capture_output=True, text=True, **kw)
    if r.returncode != 0:
        raise SystemExit(f"Befehl fehlgeschlagen: {' '.join(cmd)}\n{r.stderr[-2000:]}")
    return r


def probe_duration(path):
    r = run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", path])
    return float(json.loads(r.stdout)["format"]["duration"])


def estimate_duration(text):
    # Deutsch, leicht angezogenes Tempo: rund 15,5 Zeichen je Sekunde plus Ansatz
    return max(1.4, len(text) / 15.5 + 0.35)


def prepare_audio(spec, audio_dir, work):
    """Je Zeile: Stille trimmen, Tempo anziehen, 48 kHz mono WAV. Liefert Dauern je Zeile."""
    tempo = float(spec.get("audio", {}).get("tempo", 1.14))
    durations, wavs = [], []
    for i, line in enumerate(spec["lines"], 1):
        src = None
        if audio_dir:
            for ext in ("mp3", "wav", "m4a"):
                p = os.path.join(audio_dir, f"{i:02d}.{ext}")
                if os.path.exists(p):
                    src = p
                    break
        if src:
            out = os.path.join(work, f"line{i:02d}.wav")
            af = ("silenceremove=start_periods=1:start_silence=0.05:start_threshold=-45dB,"
                  "areverse,silenceremove=start_periods=1:start_silence=0.08:start_threshold=-45dB,areverse,"
                  f"atempo={tempo}")
            run(["ffmpeg", "-y", "-loglevel", "error", "-i", src, "-af", af, "-ar", "48000", "-ac", "1", out])
            d = probe_duration(out)
            wavs.append(out)
        else:
            d = estimate_duration(line.get("vo", line.get("text", "")))
            wavs.append(None)
        durations.append(d)
    return durations, wavs


def build_timeline(spec, durations):
    gap = float(spec.get("audio", {}).get("gap", 0.30))
    t = 0.0
    tl = []
    for line, d in zip(spec["lines"], durations):
        hold = d + gap + (0.25 if line.get("kind") in ("hook", "quote") else 0.0)
        tl.append({"start": round(t, 3), "audio": round(d, 3), "end": round(t + hold, 3)})
        t += hold
    total = t + 0.5
    return tl, round(total, 3)


def assemble_audio(wavs, timeline, total, work, out_path):
    """Zeilen an ihre Startzeiten legen, mischen, zweistufig auf -14 LUFS / -1 dBTP normalisieren."""
    inputs, filters, labels = [], [], []
    for i, (wav, seg) in enumerate(zip(wavs, timeline)):
        if not wav:
            continue
        inputs += ["-i", wav]
        idx = len(inputs) // 2 - 1
        delay_ms = int(seg["start"] * 1000)
        filters.append(f"[{idx}:a]adelay={delay_ms}|{delay_ms}[a{idx}]")
        labels.append(f"[a{idx}]")
    mixed = os.path.join(work, "mix.wav")
    if not labels:
        run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=mono", "-t", str(total), mixed])
    else:
        fc = ";".join(filters) + ";" + "".join(labels) + f"amix=inputs={len(labels)}:normalize=0,apad=whole_dur={total}[out]"
        run(["ffmpeg", "-y", "-loglevel", "error"] + inputs + ["-filter_complex", fc, "-map", "[out]", "-ar", "48000", "-ac", "1", mixed])
        # Pass 1: messen
        r = subprocess.run(["ffmpeg", "-hide_banner", "-i", mixed, "-af", "loudnorm=I=-14:TP=-1:LRA=11:print_format=json", "-f", "null", "-"],
                           capture_output=True, text=True)
        m = re.search(r"\{[^{}]*\}\s*$", r.stderr.strip())
        if m:
            s = json.loads(m.group(0))
            af = (f"loudnorm=I=-14:TP=-1:LRA=11:measured_I={s['input_i']}:measured_TP={s['input_tp']}:"
                  f"measured_LRA={s['input_lra']}:measured_thresh={s['input_thresh']}:offset={s['target_offset']}:linear=true")
            norm = os.path.join(work, "norm.wav")
            run(["ffmpeg", "-y", "-loglevel", "error", "-i", mixed, "-af", af, "-ar", "48000", norm])
            mixed = norm
    shutil.copy(mixed, out_path)
    return out_path


def attach_hook(hook, motion_mp4, out_mp4, work):
    """Gefilmten Hook-Clip normieren (1080x1920, 30 fps, -14 LUFS) und vor die Datenstrecke schneiden."""
    src = os.path.expanduser(hook["file"])
    if not os.path.exists(src):
        raise SystemExit(f"Hook-Clip fehlt: {src}")
    a, b = float(hook.get("from", 0.0)), hook.get("to")
    dur = (float(b) - a) if b is not None else min(8.0, probe_duration(src) - a)
    if not 1.0 <= dur <= 8.0:
        raise SystemExit(f"Hook-Clip-Dauer {dur:.1f} s ungültig (1 bis 8 s)")
    norm = os.path.join(work, "hook.mp4")
    vf = "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,fps=30,format=yuv420p"
    # Ton zweistufig normalisieren: messen, dann anwenden
    r = subprocess.run(["ffmpeg", "-hide_banner", "-ss", str(a), "-t", str(dur), "-i", src, "-vn",
                        "-af", "loudnorm=I=-14:TP=-1:LRA=11:print_format=json", "-f", "null", "-"], capture_output=True, text=True)
    m = re.search(r"\{[^{}]*\}\s*$", r.stderr.strip())
    af = "loudnorm=I=-14:TP=-1:LRA=11"
    if m:
        st = json.loads(m.group(0))
        af += (f":measured_I={st['input_i']}:measured_TP={st['input_tp']}:measured_LRA={st['input_lra']}"
               f":measured_thresh={st['input_thresh']}:offset={st['target_offset']}:linear=true")
    run(["ffmpeg", "-y", "-loglevel", "error", "-ss", str(a), "-t", str(dur), "-i", src, "-vf", vf, "-af", af + ",aresample=48000",
         "-ac", "1", "-c:v", "libx264", "-crf", "20", "-preset", "medium", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", norm])
    # Datenstrecke hat Mono-AAC 48 kHz; beide per concat-Filter zusammenfügen (harter Schnitt, kein Fade)
    run(["ffmpeg", "-y", "-loglevel", "error", "-i", norm, "-i", motion_mp4, "-filter_complex",
         "[0:v][0:a][1:v][1:a]concat=n=2:v=1:a=1[v][a]", "-map", "[v]", "-map", "[a]",
         "-c:v", "libx264", "-crf", "22", "-maxrate", "5M", "-bufsize", "10M", "-preset", "medium", "-pix_fmt", "yuv420p",
         "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart", out_mp4])
    return norm, dur


def noise_png(path, size=540):
    from PIL import Image
    import random
    img = Image.new("L", (size, size))
    img.putdata([random.randint(0, 255) for _ in range(size * size)])
    img.save(path)


def font_face(name, file, weight):
    return f"@font-face{{font-family:'{name}';src:url('file://{os.path.join(FONTS, file)}');font-weight:{weight};}}"


HTML = r"""<!doctype html><html><head><meta charset="utf-8"><style>
__FONTS__
html,body{margin:0;padding:0;background:#0B0B0C;}
#stage{position:relative;width:1080px;height:1920px;overflow:hidden;background:#0B0B0C;font-family:'InterD','Inter',sans-serif;color:#F4F3F0;}
#bg{position:absolute;inset:0;background:radial-gradient(1200px 1400px at 50% 40%,#151518 0%,#0B0B0C 70%);}
#grain{position:absolute;inset:-60px;background-image:url('file://__NOISE__');background-size:540px 540px;opacity:.055;mix-blend-mode:screen;pointer-events:none;}
#vig{position:absolute;inset:0;background:radial-gradient(ellipse at 50% 45%,rgba(0,0,0,0) 55%,rgba(0,0,0,.5) 100%);pointer-events:none;}
.tag{font-family:'Inter';font-weight:700;font-size:26px;letter-spacing:.14em;text-transform:uppercase;}
.body{font-family:'Inter';font-weight:500;font-size:48px;letter-spacing:-.015em;line-height:1.22;}
.mid{font-family:'InterD';font-weight:700;font-size:70px;letter-spacing:-.035em;line-height:1.08;}
.big{font-family:'InterD';font-weight:800;font-size:116px;letter-spacing:-.05em;line-height:1.02;}
.hero{font-family:'InterD';font-weight:800;font-size:196px;letter-spacing:-.055em;line-height:1;font-variant-numeric:tabular-nums;}
.muted{color:rgba(244,243,240,.62);}
.faint{color:rgba(244,243,240,.40);}
.accent{color:#E10600;}
#anch{position:absolute;left:120px;top:262px;width:820px;}
#kick{display:flex;gap:18px;align-items:center;}
#kick .dash{width:34px;height:4px;background:#F4F3F0;}
#ai{margin-top:14px;}
#prog{position:absolute;left:120px;top:1392px;width:820px;height:2px;background:rgba(244,243,240,.16);}
#progf{height:2px;background:rgba(244,243,240,.8);width:0;}
#src{position:absolute;left:120px;top:1340px;width:820px;opacity:0;}
#scene{position:absolute;left:120px;top:360px;width:820px;height:960px;}
.w{display:inline-block;overflow:hidden;padding-bottom:.2em;margin-bottom:-.2em;vertical-align:top;}
.wi{display:inline-block;will-change:transform;}
.row{overflow:hidden;padding-bottom:.2em;margin-bottom:-.2em;}
.ri{will-change:transform;}
.sp{display:inline-block;width:.26em;}
.bar{position:absolute;left:0;top:0;width:6px;background:#E10600;transform-origin:top;}
</style></head><body><div id="stage">
<div id="bg"></div>
<div id="anch"><div id="kick"><div class="dash"></div><div class="tag">__KICKER__</div></div><div id="ai" class="tag faint" style="font-size:22px">ZATORI AI</div></div>
<div id="scene"></div>
<div id="src" class="tag faint" style="font-size:22px;letter-spacing:.06em;text-transform:none">__SOURCE__</div>
<div id="prog"><div id="progf"></div></div>
<div id="grain"></div><div id="vig"></div>
</div>
<script>
const SPEC=__SPEC__, TL=__TL__, TOTAL=__TOTAL__;
function bez(x1,y1,x2,y2){return function(x){if(x<=0)return 0;if(x>=1)return 1;let lo=0,hi=1,t=x;for(let i=0;i<24;i++){t=(lo+hi)/2;const cx=3*(1-t)*(1-t)*t*x1+3*(1-t)*t*t*x2+t*t*t;if(cx<x)lo=t;else hi=t;}return 3*(1-t)*(1-t)*t*y1+3*(1-t)*t*t*y2+t*t*t;};}
const ENTER=bez(.05,.7,.1,1),EXIT=bez(.3,0,.8,.15),POP=bez(.34,1.56,.64,1),MOVE=bez(.2,0,0,1);
const clamp=(v,a,b)=>Math.max(a,Math.min(b,v));
const scene=document.getElementById('scene');
let built=-1;
function words(text,cls){const frag=document.createElement('div');frag.className=cls;text.split(/\s+/).forEach((w,i)=>{if(i)frag.appendChild(Object.assign(document.createElement('span'),{className:'sp'}));const o=document.createElement('span');o.className='w';const n=document.createElement('span');n.className='wi';n.textContent=w;o.appendChild(n);frag.appendChild(o);});return frag;}
function fit(el,start,min,maxLines){let s=start;el.style.fontSize=s+'px';const lh=()=>parseFloat(getComputedStyle(el).lineHeight);while(s>min&&(el.scrollWidth>el.clientWidth+1||el.scrollHeight>lh()*maxLines+8)){s-=4;el.style.fontSize=s+'px';}return s;}
function build(i){scene.innerHTML='';const L=SPEC.lines[i];const k=L.kind;const wrap=document.createElement('div');wrap.style.position='absolute';wrap.style.left='0';wrap.style.width='820px';scene.appendChild(wrap);
 if(k==='hook'){const t=words(L.text,'big');wrap.appendChild(t);fit(t,116,72,4);if(L.sub){const s=document.createElement('div');s.className='row body muted';s.style.marginTop='48px';const si=document.createElement('div');si.className='ri';si.textContent=L.sub;s.appendChild(si);wrap.appendChild(s);}}
 else if(k==='stat'){const v=document.createElement('div');v.className='hero';v.id='hero';v.style.transformOrigin='left center';wrap.appendChild(v);fitHero(v,L.value);const lab=words(L.text,'mid');lab.style.marginTop='36px';wrap.appendChild(lab);fit(lab,70,44,3);}
 else if(k==='point'){const n=document.createElement('div');n.className='row mid faint';const ni=document.createElement('div');ni.className='ri';ni.textContent=String(L.n||i).padStart(2,'0');n.appendChild(ni);wrap.appendChild(n);const t=words(L.text,'big');t.style.marginTop='40px';wrap.appendChild(t);fit(t,104,64,4);if(L.sub){const s=document.createElement('div');s.className='row body muted';s.style.marginTop='40px';const si=document.createElement('div');si.className='ri';si.textContent=L.sub;s.appendChild(si);wrap.appendChild(s);}}
 else if(k==='quote'){const bar=document.createElement('div');bar.className='bar';bar.id='qbar';wrap.appendChild(bar);const t=words(L.text,'big');t.style.paddingLeft='44px';wrap.appendChild(t);fit(t,104,64,4);bar.style.height=t.offsetHeight+'px';if(!L.peak)bar.style.background='rgba(244,243,240,.8)';}
 else if(k==='cta'){const t=words(L.text,'big');wrap.appendChild(t);fit(t,116,72,3);if(L.sub){const s=document.createElement('div');s.className='row body muted';s.style.marginTop='40px';const si=document.createElement('div');si.className='ri';si.textContent=L.sub;s.appendChild(si);wrap.appendChild(s);}}
 const h=wrap.offsetHeight;wrap.style.top=Math.max(0,Math.min(260,(960-h)/2-140))+'px';
 if(L.peak&&k!=='quote'){wrap.querySelectorAll('.wi').forEach(e=>e.classList.add('accent'));}
 if(L.peak&&k==='quote'){/* Akzent am Peak: Balken rot, ein Schlüsselwort rot */const ws=wrap.querySelectorAll('.wi');const key=L.accent?[...ws].find(e=>e.textContent.replace(/[.,!?]/g,'')===L.accent):null;if(key)key.classList.add('accent');}
 built=i;}
function fitHero(v,val){v.textContent=val;let s=196;v.style.fontSize=s+'px';while(s>96&&v.scrollWidth>820){s-=8;v.style.fontSize=s+'px';}}
function parseVal(val){const m=val.match(/^(.*?)([\d.,]+)(.*)$/);if(!m)return null;const num=m[2];const dec=(num.split(',')[1]||'').length;const n=parseFloat(num.replace(/\./g,'').replace(',','.'));return {pre:m[1],n:n,dec:dec,post:m[3],thousands:num.includes('.')};}
function fmt(n,p){let s=n.toFixed(p.dec).replace('.',',');if(p.thousands){const [a,b]=s.split(',');s=a.replace(/\B(?=(\d{3})+(?!\d))/g,'.')+(b?','+b:'');}return p.pre+s+p.post;}
window.seek=function(t){
 t=clamp(t,0,TOTAL);
 // Hintergrund driftet, Korn flackert
 const bx=50+6*Math.sin(t*.21),by=40+5*Math.cos(t*.17);
 document.getElementById('bg').style.background=`radial-gradient(1200px 1400px at ${bx}% ${by}%,#151518 0%,#0B0B0C 70%)`;
 const g=document.getElementById('grain');const f=Math.floor(t*FPSJ)%7;g.style.backgroundPosition=`${(f*137)%540}px ${(f*89)%540}px`;
 document.getElementById('progf').style.width=(820*t/TOTAL)+'px';
 let i=TL.findIndex(s=>t<s.end);if(i<0)i=TL.length-1;const seg=TL[i];const L=SPEC.lines[i];
 if(built!==i)build(i);
 const src=document.getElementById('src');const si=(SPEC.lines[0]&&SPEC.lines[0].kind==='hook')?1:0;src.style.opacity=(i>=si&&SPEC.source&&TL[si])?clamp((t-TL[si].start-0.6)/.4,0,1)*0.9:0;
 const loc=t-seg.start,rem=seg.end-t;
 const exitD=.27;const q=(i<TL.length-1)?1-EXIT(clamp(rem/exitD,0,1)):0; // 0 → 1 beim Austritt
 scene.style.opacity=1-q;scene.style.transform=`translateY(${-28*q}px)`;
 // Eintritt gestaffelt: Wörter 50 ms, Zeilen 90 ms
 const wi=scene.querySelectorAll('.wi');wi.forEach((e,k)=>{const p=ENTER(clamp((loc-k*0.05)/.45,0,1));e.style.transform=`translateY(${(1-p)*106}%)`;});
 const ri=scene.querySelectorAll('.ri');ri.forEach((e,k)=>{const p=ENTER(clamp((loc-.25-k*0.09)/.45,0,1));e.style.transform=`translateY(${(1-p)*106}%)`;e.style.opacity=p;});
 const hero=document.getElementById('hero');if(hero){const pv=parseVal(L.value);const pop=POP(clamp(loc/.5,0,1));hero.style.transform=`scale(${0.92+0.08*pop})`;hero.style.opacity=clamp(loc/.2,0,1);if(pv){const c=clamp((loc-.1)/1.1,0,1);hero.textContent=fmt(pv.n*c,pv);}if(L.peak)hero.classList.add('accent');}
 const qb=document.getElementById('qbar');if(qb){qb.style.transform=`scaleY(${MOVE(clamp(loc/.5,0,1))})`;}
 if(L.peak){const pk=POP(clamp(loc/.5,0,1));scene.style.transform=`translateY(${-28*q}px) scale(${0.985+0.015*pk})`;}
};
const FPSJ=__FPS__;
</script></body></html>"""


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if len(args) < 2:
        print(__doc__)
        sys.exit(1)
    spec_path, out_dir = args[0], args[1].rstrip("/")
    audio_dir = None
    fps = FPS
    frames = None
    for i, a in enumerate(sys.argv):
        if a == "--audio":
            audio_dir = sys.argv[i + 1]
        if a == "--fps":
            fps = int(sys.argv[i + 1])
        if a == "--frames":
            frames = sys.argv[i + 1]
    with open(spec_path, "r", encoding="utf-8") as fh:
        spec = json.load(fh)
    lines = spec.get("lines", [])
    hook = spec.get("hook_clip")
    if hook and lines and lines[0].get("kind") == "hook":
        lines = lines[1:]
        spec["lines"] = lines
    if not 4 <= len(lines) <= 10:
        raise SystemExit(f"{len(lines)} Zeilen, erlaubt sind 4 bis 10")
    peaks = [l for l in lines if l.get("peak")]
    if len(peaks) != 1:
        # Standard: die Quote-Zeile, sonst die Stat-Zeile
        for l in lines:
            l.pop("peak", None)
        target = next((l for l in lines if l["kind"] == "quote"), next((l for l in lines if l["kind"] == "stat"), lines[1]))
        target["peak"] = True
    os.makedirs(out_dir, exist_ok=True)
    work = tempfile.mkdtemp(prefix="reel_")
    try:
        durations, wavs = prepare_audio(spec, audio_dir, work)
        timeline, total = build_timeline(spec, durations)
        if total > 90:
            raise SystemExit(f"Reel zu lang: {total:.1f} s (max. 90 s)")
        audio_path = assemble_audio(wavs, timeline, total, work, os.path.join(work, "audio.wav"))
        noise = os.path.join(work, "noise.png")
        noise_png(noise)
        fonts = "\n".join([
            font_face("Inter", "Inter-Medium.otf", 500),
            font_face("Inter", "Inter-SemiBold.otf", 600),
            font_face("Inter", "Inter-Regular.otf", 400),
            font_face("InterD", "InterDisplay-Bold.otf", 700),
            font_face("InterD", "InterDisplay-ExtraBold.otf", 800),
        ])
        html = (HTML.replace("__FONTS__", fonts).replace("__NOISE__", noise)
                .replace("__KICKER__", spec.get("kicker", ""))
                .replace("__SOURCE__", spec.get("source", ""))
                .replace("__SPEC__", json.dumps(spec, ensure_ascii=False))
                .replace("__TL__", json.dumps(timeline)).replace("__TOTAL__", str(total)).replace("__FPS__", str(fps)))
        html_path = os.path.join(work, "reel.html")
        with open(html_path, "w", encoding="utf-8") as fh:
            fh.write(html)
        video_only = os.path.join(work, "video.mp4")
        cover = os.path.join(out_dir, "cover.jpg")
        cover_t = min(timeline[0]["start"] + 1.0, timeline[0]["end"] - 0.4)
        if frames:
            fdir = os.path.join(out_dir, "frames")
            r = subprocess.run(["node", CAPTURE, html_path, fdir, str(fps), str(total), str(cover_t), cover, "frames=" + frames],
                               capture_output=True, text=True)
            if r.returncode != 0:
                raise SystemExit("Frame-Vorschau fehlgeschlagen:\n" + r.stderr[-3000:])
            print("Vorschau-Frames:", fdir, f"(Gesamtlänge {total:.1f} s, Zeilen: " +
                  ", ".join(f"{i+1}:{seg['start']:.1f}-{seg['end']:.1f}" for i, seg in enumerate(timeline)) + ")")
            return
        r = subprocess.run(["node", CAPTURE, html_path, video_only, str(fps), str(total), str(cover_t), cover], capture_output=True, text=True)
        if r.returncode != 0:
            raise SystemExit("Frame-Capture fehlgeschlagen:\n" + r.stderr[-3000:])
        final = os.path.join(out_dir, "reel.mp4")
        motion = os.path.join(work, "motion.mp4") if hook else final
        run(["ffmpeg", "-y", "-loglevel", "error", "-i", video_only, "-i", audio_path, "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
             "-ar", "48000", "-shortest", "-movflags", "+faststart", motion])
        hook_seconds = 0.0
        if hook:
            norm, hook_seconds = attach_hook(hook, motion, final, work)
            # Cover: Davids Gesicht aus dem Hook-Clip (bei 40 % der Clipdauer)
            run(["ffmpeg", "-y", "-loglevel", "error", "-ss", str(hook_seconds * 0.4), "-i", norm, "-frames:v", "1", "-q:v", "2", cover])
            total = round(total + hook_seconds, 3)
        shutil.copy(spec_path, os.path.join(out_dir, "spec.json"))
        with open(os.path.join(out_dir, "timeline.json"), "w", encoding="utf-8") as fh:
            json.dump({"fps": fps, "total": total, "hook_seconds": hook_seconds, "voiced": sum(1 for w in wavs if w), "lines": timeline}, fh, indent=2)
        print(f"{final}  ({total:.1f} s, {len(lines)} Zeilen, Stimme bei {sum(1 for w in wavs if w)}/{len(lines)} Zeilen)")
        print(cover)
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    main()
