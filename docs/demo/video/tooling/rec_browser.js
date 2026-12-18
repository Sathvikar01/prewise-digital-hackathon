// Record one browser shot: headful Chromium (kiosk) on an Xvfb display, captured with ffmpeg x11grab.
// Usage: node rec_browser.js shot.json   (mode "record" | "shot" (PNG screenshot) | "chip" (transparent PNG))
const { chromium } = require('playwright');
const { spawn, execSync } = require('child_process');
const fs = require('fs');

const sleep = ms => new Promise(r => setTimeout(r, ms));
(async () => {
  const S = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
  if (S.mode === 'chip' || S.mode === 'shot') {
    const b = await chromium.launch();
    const p = await b.newPage({ viewport: { width: 1920, height: S.h || 1080 } });
    await p.goto(S.url);
    await p.waitForTimeout(400);
    await p.screenshot({ path: S.out, omitBackground: S.mode === 'chip' });
    await b.close();
    return;
  }
  const prof = S.out + '.profile';
  fs.rmSync(prof, { recursive: true, force: true });
  const ctx = await chromium.launchPersistentContext(prof, {
    headless: false, viewport: null,
    args: ['--kiosk', '--window-position=0,0', '--window-size=1920,1010', '--hide-scrollbars', '--no-first-run',
      '--disable-features=Translate', '--force-device-scale-factor=1'],
    ignoreDefaultArgs: ['--enable-automation'], env: { ...process.env, DISPLAY: S.display } });
  const page = ctx.pages()[0] || await ctx.newPage();
  await page.goto(S.url);
  if (S.inject) await page.addScriptTag({ path: S.inject });
  await page.waitForTimeout(500);
  if (S.pre) await page.evaluate(S.pre);
  await page.mouse.move(1910, 5);
  await page.waitForTimeout(1600);

  const ff = spawn('ffmpeg', ['-y', '-loglevel', 'info', '-f', 'x11grab', '-draw_mouse', '0', '-framerate', '30',
    '-video_size', '1920x1010', '-i', S.display, '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '10',
    '-pix_fmt', 'yuv420p', S.out], { stdio: ['pipe', 'ignore', 'pipe'] });
  let start = null, err = '';
  ff.stderr.on('data', d => { err += d; const m = /start: ([0-9.]+)/.exec(err); if (m && start === null) start = parseFloat(m[1]); });
  while (start === null) await sleep(10);
  const t0 = Date.now() / 1000;
  for (const c of S.cues) {
    const wait = (t0 + c.t) * 1000 - Date.now();
    if (wait > 0) await sleep(wait);
    page.evaluate(`void (async () => { ${c.js} })()`).catch(e => console.error('cue error', e.message));
  }
  const end = (t0 + S.dur + 0.5) * 1000 - Date.now();
  if (end > 0) await sleep(end);
  ff.stdin.write('q');
  await new Promise(r => ff.on('close', r));
  fs.writeFileSync(S.out + '.json', JSON.stringify({ start, t0 }));
  await ctx.close();
  fs.rmSync(prof, { recursive: true, force: true });
})();
