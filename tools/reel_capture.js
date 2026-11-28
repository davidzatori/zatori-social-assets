// ZATORI Social Autopilot – Frame-Capture für make_reel.py
// Aufruf: node reel_capture.js <html> <video_out.mp4> <fps> <total_s> <cover_t> <cover_out.jpg>
// Lädt die Reel-Seite, ruft je Frame window.seek(t) auf und streamt JPEGs in ffmpeg.
const { chromium } = require('playwright');
const { spawn } = require('child_process');
const fs = require('fs');

(async () => {
  const [html, out, fpsS, totalS, coverTS, coverOut, framesArg] = process.argv.slice(2);
  const fps = parseFloat(fpsS), total = parseFloat(totalS), coverT = parseFloat(coverTS);
  const n = Math.ceil(total * fps);
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1080, height: 1920 }, deviceScaleFactor: 1 });
  await page.goto('file://' + html);
  await page.evaluate(() => document.fonts.ready);
  await page.evaluate(() => window.seek(0));

  // Nur Vorschau-Frames? (frames=1.3,8.5,…) → JPGs neben dem Cover, kein Video
  if (framesArg && framesArg.startsWith('frames=')) {
    const dir = out; fs.mkdirSync(dir, { recursive: true });
    for (const ts of framesArg.slice(7).split(',')) {
      const t = parseFloat(ts);
      await page.evaluate((t) => window.seek(t), t);
      fs.writeFileSync(`${dir}/t${t.toFixed(1).replace('.', '_')}.jpg`, await page.screenshot({ type: 'jpeg', quality: 85 }));
    }
    await browser.close();
    console.log('frames only');
    return;
  }

  // Cover zuerst
  await page.evaluate((t) => window.seek(t), coverT);
  fs.writeFileSync(coverOut, await page.screenshot({ type: 'jpeg', quality: 92 }));

  const ff = spawn('ffmpeg', ['-y', '-loglevel', 'error', '-f', 'image2pipe', '-vcodec', 'mjpeg', '-r', String(fps), '-i', '-',
    '-an', '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-crf', '23', '-maxrate', '5M', '-bufsize', '10M', '-preset', 'medium', '-r', String(fps), out], { stdio: ['pipe', 'inherit', 'inherit'] });
  const done = new Promise((res, rej) => ff.on('exit', (c) => (c === 0 ? res() : rej(new Error('ffmpeg exit ' + c)))));

  for (let i = 0; i < n; i++) {
    const t = i / fps;
    await page.evaluate((t) => window.seek(t), t);
    const buf = await page.screenshot({ type: 'jpeg', quality: 94 });
    if (!ff.stdin.write(buf)) await new Promise((r) => ff.stdin.once('drain', r));
    if (i % 150 === 0) process.stderr.write(`frame ${i}/${n}\n`);
  }
  ff.stdin.end();
  await done;
  await browser.close();
  console.log(`frames ${n}`);
})().catch((e) => { console.error(e); process.exit(1); });
