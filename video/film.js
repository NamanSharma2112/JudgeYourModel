/* The whole film is a function of time: seek(seconds) draws one frame.
   Open film.html?layout=wide (or tall) in a browser to play it. */
const tall = new URLSearchParams(location.search).get('layout') === 'tall';
const W = tall ? 1080 : 1920, H = tall ? 1350 : 1080, LENGTH = 44;
const canvas = document.getElementById('c'), g = canvas.getContext('2d');
canvas.width = W; canvas.height = H;

const INK = '#17181a', WHITE = '#ffffff', GREY = '#d5d8de', RED = '#e5484d', GREEN = '#0b8f74';
const LILAC = '#d8d0ff', SKY = '#cfe3ff', PINK = '#ffd6e4', MINT = '#c9f2e4', LEMON = '#ffeaa6';
const MODEL = ['#2f80ed', '#ff7436', '#0fbf9c', '#ffb91f'], LIT = ['#3d98ff', '#ff7a33', '#12cfa8', '#f7b718'];
const RUN = RUNS.invoices, N = RUN.examples.length;
const RIGHT = RUN.models.map(m => m.cells.filter(c => c.v >= 1).length);

/* Copy sits left (wide) or on top (tall). Pictures are drawn in a 1000 x 880 box around this point. */
const STAGE = tall ? { x: 540, y: 850, s: 1 } : { x: 1322, y: 540, s: 1.06 };
const COPY = tall ? { x: 70, y: 118, size: 82 } : { x: 100, y: 540, size: 80 };

const clamp = (v, a = 0, b = 1) => Math.min(b, Math.max(a, v));
const seg = (t, a, b) => clamp((t - a) / (b - a));
const smooth = u => u * u * (3 - 2 * u), out = u => 1 - (1 - u) ** 4, into = u => u * u * u;
const over = u => 1 + 2.32 * (u - 1) ** 3 + 1.32 * (u - 1) ** 2;
const mix = (a, b, u) => a + (b - a) * u;
const noise = i => { const x = Math.sin(i * 127.1) * 43758.5453; return x - Math.floor(x); };
function shade(hex, k) { return '#' + [1, 3, 5].map(i => Math.round(parseInt(hex.slice(i, i + 2), 16) * k).toString(16).padStart(2, '0')).join(''); }

/* ---------- drawing ---------- */
function at(x, y, z, u) { return [(x - y) * .866 * u, ((x + y) * .5 - z) * u]; }
function poly(points, fill) { g.fillStyle = fill; g.beginPath(); points.forEach((p, i) => i ? g.lineTo(...p) : g.moveTo(...p)); g.closePath(); g.fill(); }
function box(x, y, z, w, d, h, c, u, flat = 0) {
  const X = x + w, Y = y + d, Z = z + h, p = (a, b, e) => at(a, b, e, u);
  poly([p(x, Y, z), p(X, Y, z), p(X, Y, Z), p(x, Y, Z)], shade(c, mix(.82, 1, flat)));
  poly([p(X, y, z), p(X, Y, z), p(X, Y, Z), p(X, y, Z)], shade(c, mix(.64, 1, flat)));
  poly([p(x, y, Z), p(X, y, Z), p(X, Y, Z), p(x, Y, Z)], c);
}
function floor(x, y, w, d, u, c = '#17181a14') { poly([at(x, y, 0, u), at(x + w, y, 0, u), at(x + w, y + d, 0, u), at(x, y + d, 0, u)], c); }
function rr(x, y, w, h, r, fill, stroke, width = 2) {
  g.beginPath(); g.roundRect(x, y, w, h, r);
  if (fill) { g.fillStyle = fill; g.fill(); }
  if (stroke) { g.strokeStyle = stroke; g.lineWidth = width; g.stroke(); }
}
function text(s, x, y, size, c = INK, weight = 500, align = 'left', family = 'Onest') {
  g.font = `${weight} ${size}px ${family}`; g.textAlign = align; g.textBaseline = 'alphabetic'; g.fillStyle = c; g.fillText(s, x, y);
}
function line(points, c, width) { g.strokeStyle = c; g.lineWidth = width; g.lineCap = g.lineJoin = 'round'; g.beginPath(); points.forEach((p, i) => i ? g.lineTo(...p) : g.moveTo(...p)); g.stroke(); }
function saved(fn) { g.save(); fn(); g.restore(); }
function stage(fn, dx = 0, dy = 0, scale = 1, alpha = 1) {
  if (alpha <= 0 || scale <= 0) return;
  saved(() => { g.globalAlpha *= alpha; g.translate(STAGE.x + dx * STAGE.s, STAGE.y + dy * STAGE.s); g.scale(STAGE.s * scale, STAGE.s * scale); fn(); });
}
function card(x, y, w, h, fill = WHITE, r = 26) {
  saved(() => { g.shadowColor = '#17181a38'; g.shadowBlur = 50; g.shadowOffsetY = 22; rr(x, y, w, h, r, fill); });
}
function pointer(x, y, press = 0) {
  saved(() => {
    g.translate(x, y); g.scale(1.9 - press * .3, 1.9 - press * .3); g.shadowColor = '#0006'; g.shadowBlur = 9; g.shadowOffsetY = 4;
    g.beginPath(); [[0, 0], [0, 21], [5, 16.4], [8.6, 24.6], [12.4, 23], [8.9, 15], [15.6, 14.6]].forEach((p, i) => i ? g.lineTo(...p) : g.moveTo(...p)); g.closePath();
    g.fillStyle = INK; g.fill(); g.shadowColor = 'transparent'; g.strokeStyle = WHITE; g.lineWidth = 1.8; g.stroke();
  });
}
/* Headline: each line rises from behind its own mask, then leaves upward. */
function headline(t, a, b, lines, color = INK, sub = '') {
  if (t < a || t > b) return;
  const size = COPY.size, lead = size * 1.1, block = lines.length * lead + (sub ? 64 : 0);
  const top = tall ? COPY.y : COPY.y - block / 2 + size * .78;
  lines.forEach((s, i) => saved(() => {
    const y = top + i * lead, u = out(seg(t, a + i * .09, a + .55 + i * .09)), v = into(seg(t, b - .32 + i * .03, b));
    g.beginPath(); g.rect(0, y - size * .92, W, size * 1.2); g.clip();
    text(s, COPY.x, y + (1 - u) * size * 1.25 - v * size * 1.25, size, color, 700);
  }));
  if (sub) saved(() => { g.globalAlpha = seg(t, a + .4, a + .8) * (1 - seg(t, b - .3, b)); text(sub, COPY.x + 2, top + lines.length * lead + 6, tall ? 35 : 34, color, 500); });
}
/* New ground arrives with an isometric edge. The scene on it is only visible where the ground is. */
function wipe(t, a, color, scene) {
  const u = smooth(seg(t, a, a + .62)); if (!u) return;
  const slope = W * .2887, y = mix(H + 10, -slope - 10, u);
  const ground = [[0, y + slope], [W / 2, y], [W, y + slope], [W, H + 4], [0, H + 4]];
  poly(ground, color);
  if (scene) saved(() => { if (u < 1) { g.beginPath(); ground.forEach(p => g.lineTo(...p)); g.closePath(); g.clip(); } scene(); });
}

/* ---------- timeline ---------- */
const T = { ask: 2.35, name: 4.6, bring: 8.1, prompt: 13.1, run: 17.35, win: 24.1, compare: 27.6, fail: 31.0, privacy: 35.9, end: 40.0 };
const EVENTS = [];
const event = (t, kind, pan = 0, note = 0) => EVENTS.push({ t: +t.toFixed(4), kind, pan, note });

/* The mark: three blocks, the same shapes as the logo. */
const MARK = [[-.6, 1.21, 0], [0, 2.43, 1], [.6, .87, 2]];
function mark(t, times, u, flat = 0, from = 7) {
  MARK.forEach(([o, h, c], i) => {
    const v = seg(t, times[i] - .42, times[i]); if (!v) return;
    const s = seg(t, times[i], times[i] + .22), squash = 1 - .08 * Math.sin(Math.PI * s) * (1 - s);
    box(o, -o, (1 - into(v)) * from, 1, 1, h * squash, MODEL[c], u, flat);
  });
}

/* 1. Someone else's test */
const GREYS = [[1, 1, 13], [9.5, 1, 10.5], [1, 9.5, 8.5], [9.5, 9.5, 5]];
function opening(t) {
  const zoom = mix(2.7, 1, smooth(seg(t, 0, 1.15))), sink = into(seg(t, T.ask - .25, T.ask + .22)), u = 24;
  stage(() => {
    g.translate(0, mix(480, 0, smooth(seg(t, 0, 1.15))) / zoom * 1);
    box(-1, -1, -1, 17, 17, 1, WHITE, u);
    if (sink < 1) GREYS.forEach(([x, y, h], i) => {
      const rise = out(seg(t, -.2 + i * .13, .75 + i * .13)), top = h * rise * (1 - sink);
      if (top > .02) box(x, y, 0, 5, 5, top, ['#9aa0ad', '#adb2bd', '#bfc3cc', '#ced1d8'][i], u);
      const a = seg(t, .95 + i * .12, 1.2 + i * .12) * (1 - seg(t, T.ask - .35, T.ask - .15));
      if (a) { const [px, py] = at(x + 2.5, y + 2.5, h, u); saved(() => { g.globalAlpha *= a; text('#' + (i + 1), px, py + 14, 42, INK, 700, 'center'); }); }
    });
    const f = seg(t, T.ask + .2, T.ask + .62);                       // the orange block lands
    if (f) { const s = seg(t, T.ask + .62, T.ask + .9), q = 1 - .16 * Math.sin(Math.PI * s) * (1 - s);
      const near = into(f); floor(5, 5, 5, 5, u, `rgba(23,24,26,${.2 * near})`);
      box(5, 5, (1 - near) * 30, 5, 5, 5 * q, MODEL[1], u); }
  }, 0, 60, zoom);
}

/* 2. The name */
function naming(t) {
  const c = T.name;
  stage(() => {
    saved(() => { g.translate(0, 150); floor(-1.05, -1.05, 3.1, 3.1, 190); mark(t, [c + .75, c + .4, c + 1.05], 190); });
  }, 0, 20, mix(1, .96, seg(t, c, c + 3.5)));
}

/* 3. The form: bring examples */
const F = { grab: T.bring + .95, drop: T.bring + 1.7, pick: T.bring + 2.75 };
const COLS = [['text', 300], ['invoice_date', 210], ['total', 180], ['po_number', 210]];
const ROWS = [['Northwind Paper Co. …', '2026-06-19', '1717.80', ''], ['To Orchard School…', '2026-01-24', '2249.76', 'PO-21889'], ['From: accounts@…', '2026-02-05', '264.38', 'PO-82963'], ['Kestrel Freight…', '2026-03-19', '1483.57', '']];
function fileChip(x, y, a = 1) { saved(() => { g.globalAlpha *= a; g.translate(x, y); g.rotate(-.05); card(0, 0, 230, 74, WHITE, 14); box(1.1, 0, -1.7, 1, .18, 1.35, MODEL[2], 26); text('invoices.csv', 66, 46, 25, INK, 600); }); }
function form(t) {
  const u = out(seg(t, T.bring + .25, T.bring + .95)), leave = into(seg(t, T.prompt - .1, T.prompt + .3)), dropped = t >= F.drop;
  stage(() => {
    card(-480, -390, 960, 780);
    text('New benchmark', -430, -318, 42, INK, 700);
    const over_ = seg(t, F.drop - .35, F.drop - .15) * (dropped ? 0 : 1), open = smooth(seg(t, F.drop, F.drop + .3));
    rr(-430, -280, 860, mix(330, 116, open), 20, over_ ? '#e7f1ff' : '#f3f4f6');
    saved(() => { g.setLineDash([12, 10]); rr(-430, -280, 860, mix(330, 116, open), 20, null, over_ ? MODEL[0] : '#8b8f96', 3); });
    if (!dropped) { text('Choose a CSV, or drop it here', 0, -118, 32, INK, 600, 'center'); text('It stays on this machine', 0, -76, 25, '#5b5e63', 500, 'center'); }
    else saved(() => { g.globalAlpha *= open; text('invoices.csv', 0, -226, 31, INK, 700, 'center'); text(`${N} examples`, 0, -188, 25, '#5b5e63', 500, 'center'); });
    if (dropped) {
      let x = -430;
      COLS.forEach(([name, w], i) => {
        const k = out(seg(t, F.drop + .12 + i * .07, F.drop + .55 + i * .07)); if (!k) { x += w; return; }
        const when = F.pick + (i - 1) * .3 + (i ? 0 : 99), on = i && t >= when, pop = on ? 1 + .05 * Math.sin(Math.PI * seg(t, when, when + .22)) : 1;
        saved(() => {
          g.globalAlpha *= k; g.translate(x, (1 - k) * 40);
          if (on) rr(0, -140, w - 10, 500, 14, '#e2eeff');
          text(name, 14, -98, 24, INK, 700);
          saved(() => { g.translate(14 + (w - 38) / 2, -52); g.scale(pop, pop); rr(-(w - 38) / 2, -27, w - 38, 54, 10, on ? MODEL[0] : WHITE, on ? MODEL[0] : '#8b8f96'); text(on ? 'Answer' : 'Input', 0, 9, 24, on ? WHITE : INK, 600, 'center'); });
          ROWS.forEach((r, n) => { line([[14, 2 + n * 84], [w - 24, 2 + n * 84]], '#dfe1e5', 1.5); saved(() => { g.beginPath(); g.rect(14, 0, w - 26, 400); g.clip(); text(r[i] || '(none)', 14, 54 + n * 84, 22, r[i] ? '#45484d' : '#9b9ea4', 500); }); });
        });
        x += w;
      });
    }
    // Pointer: carries the file in, then marks the first answer column.
    const p0 = [470, 470], p1 = [30, -110], p2 = [-20, -44];
    if (!dropped) { const m = smooth(seg(t, F.grab - .4, F.drop - .1)), x = mix(p0[0], p1[0], m), y = mix(p0[1], p1[1], m) - 90 * Math.sin(Math.PI * m); fileChip(x - 120, y - 30); pointer(x, y); }
    else { const m = smooth(seg(t, F.drop + .35, F.pick - .1)), n = smooth(seg(t, F.pick + .1, F.pick + .62)); const press = Math.sin(Math.PI * seg(t, F.pick - .07, F.pick + .06)); pointer(mix(mix(p1[0], p2[0], m), 385, n), mix(p1[1], p2[1], m), press); }
  }, mix(820, 0, u), 0, 1, 1 - leave);
}

/* 4. The form: prompt and models */
const P = { type: T.prompt + .65, models: T.prompt + 2.0, click: T.run };
const PROMPT = ['Extract these fields from the', 'invoice as one JSON object:', '{{text}}'];
const runButton = [-430, 300, 860, 78];
function promptForm(t) {
  const u = out(seg(t, T.prompt + .05, T.prompt + .6));
  stage(() => {
    card(-480, -410, 960, 820);
    text('The prompt', -430, -342, 34, INK, 700);
    rr(-430, -316, 860, 226, 16, WHITE, '#8b8f96', 2.5);
    let left = Math.floor(seg(t, P.type, P.type + 1.15) * PROMPT.join('').length);
    PROMPT.forEach((s, i) => {
      const part = s.slice(0, clamp(left, 0, s.length)); left -= s.length;
      const y = -256 + i * 58;
      if (i === 2 && part.length) rr(-412, y - 34, part.length * 18.7 + 12, 46, 8, '#cfe3ff');
      text(part, -406, y, 31, INK, 500, 'left', 'Mono');
    });
    text('Models', -430, -26, 34, INK, 700);
    RUN.models.forEach((m, i) => {
      const a = P.models + i * .17, k = over(seg(t, a, a + .36)); if (t < a) return;
      saved(() => {
        g.translate(-430 + (i % 2) * 440 + 210, 58 + Math.floor(i / 2) * 118); g.scale(mix(.7, 1, k), mix(.7, 1, k)); g.globalAlpha *= seg(t, a, a + .12);
        rr(-210, -48, 420, 98, 18, '#f3f4f6'); saved(() => { g.translate(-158, -8); box(-.5, -.5, -.5, 1, 1, 1, MODEL[i], 30); }); text(m.name, -112, 11, 30, INK, 600);
      });
    });
    const press = Math.sin(Math.PI * seg(t, P.click - .07, P.click + .05)), b = runButton;
    saved(() => { g.translate(0, b[1] + b[3] / 2); g.scale(1 - .03 * press, 1 - .05 * press); rr(b[0], -b[3] / 2, b[2], b[3], 18, INK); text('Run benchmark', 0, 11, 32, WHITE, 700, 'center'); });
    const m = smooth(seg(t, P.models + .8, P.click - .12)); pointer(mix(560, 190, m), mix(520, 342, m) - 50 * Math.sin(Math.PI * m), press);
  }, 0, mix(60, 0, u), 1, seg(t, T.prompt + .05, T.prompt + .35));
}

/* 5. The scan panel, filling in at each model's real relative speed */
const S0 = T.run + .75, FILL = 4.0, slow = Math.max(...RUN.models.map(m => m.latency));
const born = (i, k) => S0 + FILL * RUN.models[i].latency / slow * (k + 1) / N;
const CELL = 58, COLUMNS = 15, LANE = CELL * 2 + 22;
const cellAt = (i, k) => [-435 + (k % COLUMNS) * CELL, -262 + i * LANE + Math.floor(k / COLUMNS) * CELL];
const TIP = { at: S0 + FILL + .45, i: 2, k: RUN.examples.indexOf('inv-12') };
function panel(t) {
  const gone = seg(t, T.win - .1, T.win + .25);
  stage(() => {
    saved(() => {
      g.globalAlpha *= 1 - gone;
      card(-480, -420, 960, 840, '#202225', 30);
      const now = RUN.models.map((m, i) => m.cells.filter((c, k) => c.v >= 1 && born(i, k) <= t).length), best = Math.max(...now);
      text(`${best} of ${N}`, -435, -338, 58, WHITE, 700); g.font = '700 58px Onest'; const w = g.measureText(`${best} of ${N}`).width;
      text(best === 0 ? 'right so far' : 'right, by ' + RUN.models[now.indexOf(best)].name, -435 + w + 18, -338, 29, '#a0a3a8');
      RUN.models.forEach((m, i) => { const x = -435 + (i % 2) * 450, y = 336 + Math.floor(i / 2) * 50; saved(() => { g.translate(x + 14, y - 10); box(-.5, -.5, -.5, 1, 1, 1, LIT[i], 14); }); text(m.name, x + 40, y, 27, WHITE, 600); text(`${now[i]} right`, x + 410, y, 27, '#a0a3a8', 500, 'right'); });
    });
    RUN.models.forEach((m, i) => m.cells.forEach((c, k) => {
      const [x, y] = cellAt(i, k), age = t - born(i, k), on = age >= 0, full = c.v >= 1;
      if (gone && full && t > flight(i, rank(i, k)).a) return;        // it has left for its tower
      saved(() => {
        g.globalAlpha *= full ? 1 : 1 - gone;
        const base = g.globalAlpha; g.fillStyle = on ? LIT[i] : WHITE;
        g.globalAlpha = base * (on ? (full ? .32 : .1) : .04); g.fillRect(x + 2, y + 2, CELL - 4, CELL - 4);
        for (let d = 0; d < 36; d++) {
          const n = noise(k * 73 + d * 7 + i * 911), lit = full || n < c.v * .8;
          g.globalAlpha = base * (!on ? .08 : full ? .72 + .28 * Math.sin(t * 2.4 + n * 40) : lit ? .36 : .12);
          g.fillRect(x + 4 + (d % 6) * 8.6, y + 4 + Math.floor(d / 6) * 8.6, 6.6, 6.6);
        }
        if (on && age < .4) { g.fillStyle = WHITE; g.globalAlpha = base * (1 - age / .4); g.fillRect(x + 2, y + 2, CELL - 4, CELL - 4); }
      });
    }));
    const a = seg(t, TIP.at, TIP.at + .15) * (1 - seg(t, T.win - .35, T.win - .2));
    if (a) saved(() => {
      g.globalAlpha *= a; const [x, y] = cellAt(TIP.i, TIP.k);
      rr(x, y, CELL, CELL, 4, null, WHITE, 4);
      const s = 'inv-12, ' + RUN.models[TIP.i].cells[TIP.k].note; g.font = '600 26px Onest'; const w = g.measureText(s).width + 48, left = Math.min(x - 40, 440 - w); rr(left, y - 82, w, 64, 12, WHITE); text(s, left + 24, y - 40, 26, INK, 600);
    });
    const m = smooth(seg(t, S0 + FILL - .5, TIP.at)), q = seg(t, T.win - .4, T.win - .2), [tx, ty] = cellAt(TIP.i, TIP.k);
    if (m && q < 1) saved(() => { g.globalAlpha *= 1 - q; pointer(mix(560, tx + 34, m), mix(480, ty + 36, m)); });
  }, 0, 0, mix(.94, 1, out(seg(t, T.run + .1, T.run + .8))));
}

/* 6. Right answers become floors */
const TU = 23.5, SPOT = [[9.5, 9.5], [1, 1], [1, 9.5], [9.5, 1]], ORDER = [1, 3, 2, 0], FL = .5;
const rank = (i, k) => RUN.models[i].cells.slice(0, k).filter(c => c.v >= 1).length;
const flight = (i, r) => { const a = T.win + .02 + r * .052 + ORDER.indexOf(i) * .06; return { a, b: a + .62 }; };
const TY = 80;
function towers(t) {
  const solid = smooth(seg(t, T.compare, T.compare + .35)), cost = smooth(seg(t, T.compare + 1.65, T.compare + 2.05));
  const plate = out(seg(t, T.win + .1, T.win + .75)), leave = into(seg(t, T.fail - .2, T.fail + .25));
  stage(() => {
    saved(() => { g.translate(0, TY); g.globalAlpha *= plate; g.translate(0, (1 - plate) * 160); box(-1, -1, -1, 17, 17, 1, WHITE, TU); });
    const flying = [];
    for (const i of ORDER) {
      const [x, y] = SPOT[i], speedH = RUN.models[i].latency / slow * 13;
      saved(() => {
        g.translate(0, TY);
        if (solid) { const h = mix(mix(RIGHT[i] * FL, speedH, solid), .3, cost); box(x, y, 0, 5, 5, h, MODEL[i], TU); }
        else RUN.models[i].cells.forEach((c, k) => {
          if (c.v < 1) return;
          const r = rank(i, k), f = flight(i, r);
          if (t >= f.b) box(x, y, r * FL, 5, 5, FL - .08, MODEL[i], TU); else if (t > f.a) flying.push([i, k, r, f]);
        });
      });
    }
    for (const [i, k, r, f] of flying) {
      const u = smooth(seg(t, f.a, f.b)), [cx, cy] = cellAt(i, k), [x, y] = SPOT[i], [ex, ey] = at(x + 2.5, y + 2.5, r * FL + FL, TU);
      const px = mix(cx + CELL / 2, ex, u), py = mix(cy + CELL / 2, ey + TY, u) - 150 * Math.sin(Math.PI * u), s = mix(CELL / 1.732 / 5, TU, u) / TU;
      saved(() => { g.translate(px, py); g.scale(s, s); box(-2.5, -2.5, -FL, 5, 5, FL - .08, MODEL[i], TU); });
    }
    for (const i of ORDER) {
      const a = seg(t, flight(i, RIGHT[i] - 1).b + .05, flight(i, RIGHT[i] - 1).b + .25); if (!a) continue;
      const [x, y] = SPOT[i], h = mix(mix(RIGHT[i] * FL, RUN.models[i].latency / slow * 13, solid), .3, cost), [px, py] = at(x, y, h, TU);
      const value = cost > .5 ? '$0' : solid > .5 ? RUN.models[i].latency.toFixed(1) + ' s' : `${RIGHT[i]} right`, label = `${RUN.models[i].name}`;
      saved(() => {
        g.globalAlpha *= a; g.translate(px, py + TY - 40 + (1 - out(a)) * 16); g.font = '700 27px Onest'; const w1 = g.measureText(value).width; g.font = '500 25px Onest'; const w2 = g.measureText(label).width, w = w1 + w2 + 48;
        saved(() => { g.shadowColor = '#17181a30'; g.shadowBlur = 16; g.shadowOffsetY = 5; rr(-w / 2, -28, w, 52, 13, WHITE); }); text(value, -w / 2 + 18, 8, 27, INK, 700); text(label, -w / 2 + 30 + w1, 8, 25, '#45484d');
      });
    }
  }, 0, -150 * cost, 1, 1 - leave);
}

/* 7. Failures side by side: example inv-12, as the report shows it */
const TABLE = [['invoice_number', 'VE66429', 'VE66429', 'VE66429', '!INV0ICE', 'VE66429'], ['total', '969.60', '!{"USD":…}', '€969.60', '969.60', '969.60'], ['currency', 'EUR', '!USD', 'EUR', 'EUR', 'EUR'], ['po_number', 'PO-46493', '!(none)', '!(none)', '!(none)', '!(none)']];
const X0 = T.fail + 1.35, WRONG = [];
TABLE.forEach((r, n) => r.forEach((v, c) => { if (v[0] === '!') WRONG.push([n, c]); }));
const stampAt = j => X0 + (j < 3 ? j * .3 : .95 + (j - 3) * .14);
function failures(t) {
  const u = out(seg(t, T.fail + .25, T.fail + .95)), leave = into(seg(t, T.privacy - .15, T.privacy + .25));
  const hit = WRONG.reduce((s, _, j) => { const a = t - stampAt(j); return a > 0 && a < .16 ? Math.max(s, 1 - a / .16) : s; }, 0);
  stage(() => {
    card(-490, -330, 980, 660);
    text('Example inv-12', -450, -264, 38, INK, 700); text('missed by every model', -158, -264, 30, '#5b5e63');
    const xs = [-450, -262, -122, 34, 180, 328], names = ['', 'Expected', 'Qwen 0.5B', 'Qwen 1.5B', 'Llama 1B', 'Gemma 1B'];
    names.forEach((s, c) => { if (c > 1) saved(() => { g.translate(xs[c] + 10, -206); box(-.5, -.5, -.5, 1, 1, 1, MODEL[c - 2], 12); }); text(s, xs[c] + (c > 1 ? 28 : 0), -196, 21, '#5b5e63', 600); });
    TABLE.forEach((r, n) => {
      const y = -164 + n * 114; line([[-450, y], [450, y]], '#dfe1e5', 2);
      r.forEach((v, c) => {
        const bad = v[0] === '!', s = bad ? v.slice(1) : v, j = WRONG.findIndex(w => w[0] === n && w[1] === c), a = bad ? t - stampAt(j) : -1;
        if (a >= 0) { const k = mix(1.3, 1, out(clamp(a / .18))); saved(() => { g.globalAlpha *= clamp(a / .05); g.translate(xs[c] + 62, y + 57); g.scale(k, k); rr(-70, -48, 138, 96, 12, '#fde0dd'); }); }
        text(s, xs[c], y + 66, c ? 23 : 22, a >= 0 ? '#a8201a' : INK, c && a < 0 ? 500 : 700);
        if (a >= 0) saved(() => { const k = mix(2, 1, out(clamp(a / .18))); g.translate(xs[c] + 112, y + 26); g.scale(k, k); line([[-8, -8], [8, 8]], RED, 5); line([[8, -8], [-8, 8]], RED, 5); });
      });
    });
  }, 0, mix(760, 0, u) + hit * 5, 1, 1 - leave);
}

/* 8. Where the data goes */
function privacy(t) {
  const c = T.privacy, u = 25, inn = out(seg(t, c + .25, c + .9)), leave = into(seg(t, T.end - .1, T.end + .25)), lid = over(seg(t, c + .5, c + 1.05));
  stage(() => {
    g.translate(-150, -30 + (1 - inn) * 200); floor(-2, -1.5, 29, 13, u);
    box(0, 0, 0, 13, 1, 9.8 * clamp(lid, .1, 1.06), INK, u);
    if (lid > .8) saved(() => { g.globalAlpha *= seg(t, c + .8, c + 1); poly([at(.8, 1, 1.4, u), at(12.2, 1, 1.4, u), at(12.2, 1, 9, u), at(.8, 1, 9, u)], '#202225');
      for (let i = 0; i < 4; i++) for (let k = 0; k < 9; k++) { const x = 1.5 + k * 1.15, z = 7.2 - i * 1.55, ok = RUN.models[i].cells[k].v >= 1; saved(() => { g.globalAlpha *= ok ? 1 : .3; poly([at(x, 1, z, u), at(x + .95, 1, z, u), at(x + .95, 1, z + 1.1, u), at(x, 1, z + 1.1, u)], LIT[i]); }); } });
    box(0, 1, 0, 13, 8, .9, WHITE, u);
    for (let r = 0; r < 4; r++) for (let k = 0; k < 7; k++) box(1 + k * 1.6, 1.9 + r * 1.6, .9, 1.25, 1.2, .22, GREY, u);
    // Blocks shuttle between the laptop and a local model; nothing leaves the floor.
    const m = into(seg(t, c + .85, c + 1.2));
    if (m) { box(18, 1, (1 - m) * 48, 7.5, 7.5, 7, MODEL[2], u);
      const land = seg(t, c + 1.2, c + 1.5), top = (1 - m) * 48 + 7; if (land) saved(() => { g.globalAlpha *= land; line((() => { const [cx, cy] = at(21.75, 4.75, top, u); return [[cx - 38, cy + 2], [cx - 10, cy + 24], [cx + 42, cy - 24]]; })(), WHITE, 12); }); }
    for (let k = 0; k < 3; k++) { const s = t - c - 1.5 - k * .45; if (s < 0) continue; const v = (s % 1.35) / 1.35; saved(() => { g.globalAlpha *= Math.min(1, v * 6, (1 - v) * 6); box(mix(13.4, 16.4, smooth(v)), 4, .2, 1.4, 1.4, 1.4, MODEL[1], u); }); }
  }, 0, 0, 1, 1 - leave);
}

/* 9. The mark, the name, where to get it */
function ending(t) {
  const c = T.end, cx = W / 2, flat = smooth(seg(t, c + 1.5, c + 1.9)), y = tall ? 560 : 420, u = tall ? 118 : 112;
  saved(() => { g.translate(cx, y); mark(t, [c + .95, c + .6, c + 1.2], u, flat, 9); });
  saved(() => {
    const size = tall ? 104 : 128, yy = y + (tall ? 270 : 270); g.beginPath(); g.rect(0, yy - size, W, size * 1.3); g.clip();
    text('JudgeYourModel', cx, yy + (1 - out(seg(t, c + 1.25, c + 1.8))) * size * 1.3, size, INK, 700, 'center');
  });
  const a = out(seg(t, c + 1.7, c + 2.15)), yy = y + (tall ? 350 : 345);
  saved(() => { g.globalAlpha *= a; text('Test AI models on your own data.', cx, yy, tall ? 42 : 42, INK, 500, 'center'); });
  const b = over(seg(t, c + 2.05, c + 2.45));
  if (t > c + 2.05) saved(() => { const s = 'github.com/NamanSharma2112/JudgeYourModel', size = tall ? 32 : 34; g.font = `600 ${size}px Onest`; const w = g.measureText(s).width + 76; g.translate(cx, yy + 92); g.scale(mix(.85, 1, b), mix(.85, 1, b)); g.globalAlpha *= seg(t, c + 2.05, c + 2.2); rr(-w / 2, -42, w, 84, 20, INK); text(s, 0, 12, size, WHITE, 600, 'center'); });
}

/* ---------- one frame ---------- */
function seek(t) {
  g.setTransform(1, 0, 0, 1, 0, 0); g.globalAlpha = 1;
  g.fillStyle = LILAC; g.fillRect(0, 0, W, H);
  if (t < T.name + .7) { opening(t); headline(t, -.7, T.ask, ['Leaderboards', 'rank AI models', 'on their data.']); headline(t, T.ask + .3, T.name + .1, ['Which one is', 'best on yours?']); }
  wipe(t, T.name, LEMON, () => { if (t >= T.name && t < T.bring + .7) naming(t); });
  if (t >= T.name && t < T.bring + .7) { headline(t, T.name + .75, T.bring + .1, ['JudgeYourModel', 'finds out.'], INK, 'Free. Runs on your computer.'); }
  wipe(t, T.bring, SKY, () => { if (t >= T.bring && t < T.prompt + .4) form(t); });
  if (t >= T.bring && t < T.prompt + .4) { headline(t, T.bring + .45, F.pick - .35, ['Drop in your', 'examples.']); headline(t, F.pick - .2, T.prompt, ['Mark the right', 'answers.']); }
  if (t >= T.prompt && t < T.run + .7) { promptForm(t); headline(t, T.prompt + .1, P.models - .1, ['Write one', 'prompt.']); headline(t, P.models + .05, T.run + .6, ['Pick the models', 'to compare.']); }
  // Run: a circle opens from the pointer's tip.
  const r = smooth(seg(t, T.run, T.run + .55));
  if (r) {
    const x = STAGE.x + 190 * STAGE.s, y = STAGE.y + 342 * STAGE.s, far = Math.max(...[[0, 0], [W, 0], [0, H], [W, H]].map(p => Math.hypot(p[0] - x, p[1] - y)));
    if (r < 1 || t < T.win + 1) saved(() => { g.beginPath(); g.arc(x, y, far * r + 2, 0, 7); g.clip(); g.fillStyle = INK; g.fillRect(0, 0, W, H);
      if (t < T.win) panel(t);
      headline(t, T.run + .35, TIP.at - .1, ['Every model', 'answers every', 'example.'], WHITE); headline(t, TIP.at + .05, T.win, ['Point at one', 'to see what', 'went wrong.'], WHITE); });
  }
  wipe(t, T.win - .05, LILAC);
  if (t >= T.win && t < T.fail + .6) { if (t < T.win + 2.4) panel(t); towers(t); headline(t, T.win + .4, T.compare, ['Each right', 'answer builds', 'a tower.']);
    headline(t, T.compare + .1, T.compare + 1.65, ['Compare', 'their speed.'], INK, 'Seconds per answer. Shorter is faster.'); headline(t, T.compare + 1.75, T.fail, ['And the cost.'], INK, 'Local models have no API fee.'); }
  wipe(t, T.fail, PINK, () => { if (t >= T.fail && t < T.privacy + .6) failures(t); });
  if (t >= T.fail && t < T.privacy + .6) { headline(t, T.fail + .45, T.privacy, ['See every', 'mistake, side', 'by side.']); }
  wipe(t, T.privacy, MINT, () => { if (t >= T.privacy && t < T.end + .6) privacy(t); });
  if (t >= T.privacy && t < T.end + .6) { headline(t, T.privacy + .45, T.end, ['Use local models', 'and your data', 'stays put.']); }
  wipe(t, T.end, LEMON, () => ending(t));
}

/* ---------- sound cues, read by sound.py ---------- */
GREYS.forEach((_, i) => event(.5 + i * .13, 'tap', -.3 + i * .2, i));
event(T.ask + .62, 'thud', .3);
[T.name + .4, T.name + .75, T.name + 1.05].forEach((x, i) => event(x, 'block', [.3, .15, .45][i], [2, 0, 4][i]));
event(F.grab - .3, 'tap', .6, 1); event(F.drop, 'paper', .3); event(F.pick, 'click', .2); event(F.pick + .3, 'tap', .35, 2); event(F.pick + .6, 'tap', .5, 4);
for (let i = 0; i < 14; i++) event(P.type + i * .082, 'key', .1, i);
RUN.models.forEach((_, i) => event(P.models + i * .17, 'block', i % 2 ? .4 : .1, i));
event(P.click, 'click', .3); event(P.click + .03, 'thud', .3);
for (let k = 0; k < N; k++) if (RUN.models[1].cells[k].v >= 1) event(born(1, k), 'tick', mix(-.1, .6, (k % COLUMNS) / COLUMNS), rank(1, k));
event(TIP.at, 'tap', .2, 3);
for (let r = 0; r < RIGHT[1]; r++) event(flight(1, r).b, 'floor', .3, r);
event(flight(1, RIGHT[1] - 1).b + .06, 'chord', .2);
event(T.compare + .1, 'block', .2, 1); event(T.compare + 1.75, 'block', .2, 0);
WRONG.forEach((w, j) => event(stampAt(j), 'stamp', -.1 + w[1] * .12, j));
event(T.privacy + 1.2, 'thud', .4);
[T.end + .6, T.end + .95, T.end + 1.2].forEach((x, i) => event(x, 'block', [0, -.15, .15][i], [2, 0, 4][i])); event(T.end + 1.28, 'chord', 0); event(T.end + 2.05, 'tap', 0, 5);

const ready = document.fonts.load('700 80px Onest').then(() => document.fonts.load('500 30px Mono')).then(() => { seek(0); });
if (!new URLSearchParams(location.search).has('render')) ready.then(() => { canvas.style.width = '100vw'; canvas.style.height = '100vh'; canvas.style.objectFit = 'contain'; const s = performance.now(); (function play() { seek(((performance.now() - s) / 1000) % LENGTH); requestAnimationFrame(play); })(); });
