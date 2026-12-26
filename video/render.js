/* node render.js wide|tall out.mp4            the film, silent
   node render.js wide|tall stills DIR 1.2 3   single frames
   node render.js wide cues cues.json          the sound cue sheet */
const { chromium } = require('playwright'), { spawn } = require('child_process'), fs = require('fs'), path = require('path');
const [, , layout, target, ...rest] = process.argv, FPS = +process.env.FPS || 60, WORKERS = 4;
(async () => {
  const browser = await chromium.launch();
  const open = async () => { const p = await browser.newPage({ viewport: { width: 1920, height: 1350 } }); p.on('pageerror', e => { console.error(e.message); process.exit(1); });
    await p.goto('file://' + path.join(__dirname, `film.html?render&layout=${layout}`)); await p.evaluate(() => ready); return p; };
  const shot = (p, t, type) => p.evaluate(([t, type]) => { seek(t); return canvas.toDataURL(type, .96); }, [t, type]).then(s => Buffer.from(s.slice(s.indexOf(',') + 1), 'base64'));
  if (target === 'cues') fs.writeFileSync(rest[0], JSON.stringify(await (await open()).evaluate(() => ({ length: LENGTH, events: EVENTS }))));
  else if (target === 'stills') { const p = await open(); for (const t of rest.slice(1)) fs.writeFileSync(path.join(rest[0], `${layout}-${t}.jpg`), await shot(p, +t, 'image/jpeg')); }
  else {
    const pages = await Promise.all(Array.from({ length: WORKERS }, open)), total = Math.round(FPS * await pages[0].evaluate(() => LENGTH));
    const ff = spawn('ffmpeg', ['-v', 'error', '-y', '-f', 'image2pipe', '-c:v', 'mjpeg', '-framerate', FPS, '-i', '-', '-vf', 'scale=out_color_matrix=bt709:out_range=tv,format=yuv420p', '-c:v', 'libx264', '-preset', 'medium', '-crf', '17', '-r', FPS, '-colorspace', 'bt709', '-color_primaries', 'bt709', '-color_trc', 'bt709', '-movflags', '+faststart', target], { stdio: ['pipe', 'inherit', 'inherit'] });
    for (let i = 0; i < total; i += WORKERS) for (const b of await Promise.all(pages.slice(0, total - i).map((p, n) => shot(p, (i + n) / FPS, 'image/jpeg')))) if (!ff.stdin.write(b)) await new Promise(r => ff.stdin.once('drain', r));
    ff.stdin.end(); await new Promise(r => ff.on('close', r));
  }
  await browser.close();
})();
