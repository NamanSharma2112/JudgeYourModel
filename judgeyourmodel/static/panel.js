/* The scan panel: one lane per model, one square per example, the same example in the
   same place in every lane. Used by the report, by `jym ui` and by the homepage.

   data: {examples: [id], models: [{name, latency, cells: [{v, note}|null]}]}
   v is the score from 0 to 1; null means not answered yet. */
function scanPanel(root, data, options = {}) {
  const COLORS = ['#3d98ff', '#ff7a33', '#12cfa8', '#f7b718', '#ff6fa8', '#38c94c', '#a795ff', '#ff6464'];
  const still = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const n = data.examples.length;
  const color = i => COLORS[i] || '#b9bcc1';
  const esc = s => String(s).replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`);
  const cube = c => `<svg width="22" height="22" viewBox="0 0 22 22" aria-hidden="true"><path fill="${c}" d="M11 2l8 4.5-8 4.5-8-4.5z"/><path fill="${c}" opacity=".7" d="M3 6.5l8 4.5v9l-8-4.5z"/><path fill="${c}" opacity=".42" d="M19 6.5L11 11v9l8-4.5z"/></svg>`;
  const pace = s => s == null ? '' : s >= 1 ? s.toFixed(1) + ' s' : Math.round(s * 1000) + ' ms';

  root.classList.add('scan');
  root.innerHTML = `<div class="top"><div><div class="count"></div><p class="status"></p></div><div class="act"></div></div>
    <div class="board"><canvas role="img"></canvas><div class="tip" hidden></div></div>
    <div class="key"><span><i></i>Right</span><span><i style="opacity:.42"></i>Partly right</span><span><i style="opacity:.13"></i>Wrong</span><span>Same position, same example</span></div>
    <ul class="models">${data.models.map((m, i) => `<li data-i="${i}">${cube(color(i))}<span>${esc(m.name)}</span><span></span><span></span></li>`).join('')}</ul>
    <div class="foot" hidden><p></p><div></div></div>`;
  const $ = s => root.querySelector(s);
  const canvas = $('canvas'), ctx = canvas.getContext('2d'), tip = $('.tip'), list = $('.models');
  const rows = [...list.children];
  const born = data.models.map(m => m.cells.map(c => c ? -1e9 : Infinity));
  let focus = -1, width = 0, cell = 0, perRow = 1, laneH = 0, gap = 8, frame = 0, visible = true, playing = false, status = '';

  const passed = i => data.models[i].cells.filter((c, k) => c && c.v >= 1 && born[i][k] <= performance.now()).length;

  function text() {
    const counts = data.models.map((_, i) => passed(i));
    const answered = born.map(b => b.filter(t => t <= performance.now()).length);
    const best = counts.indexOf(Math.max(...counts));
    const any = answered.some(Boolean);
    $('.count').innerHTML = any ? `${counts[best]} of ${n} <small>right, by ${esc(data.models[best].name)}</small>` : `${n} <small>examples, ${data.models.length} model${data.models.length === 1 ? '' : 's'}</small>`;
    rows.forEach((li, i) => {
      li.children[2].textContent = answered[i] ? `${counts[i]} right` : '';
      li.children[3].textContent = answered[i] === n ? pace(data.models[i].latency) : '';
    });
    if (focus >= 0) {
      const missed = data.models[focus].cells.filter(c => c && c.v < 1).length;
      $('.status').innerHTML = `<b>${esc(data.models[focus].name)}</b> missed ${missed} of ${n}${data.models[focus].weak ? `, most often on ${esc(data.models[focus].weak)}` : ''}`;
    } else $('.status').innerHTML = status;
    canvas.setAttribute('aria-label', data.models.map((m, i) => `${m.name}: ${counts[i]} of ${n} right`).join('; '));
  }

  function layout() {
    width = canvas.clientWidth;
    if (!width) return;
    laneH = data.models.length > 5 ? 28 : 40;
    cell = laneH;                                  // the largest square that fits every example
    while (cell > 2 && Math.floor(width / cell) * Math.floor(laneH / cell) < n) cell -= .5;
    perRow = Math.min(Math.floor(width / cell), Math.max(n, Math.floor(width / 56)));
    const lines = Math.ceil(n / perRow);
    cell = width / perRow;                         // stretch to fill the width exactly
    laneH = Math.max(lines * cell, 20);
    const h = data.models.length * (laneH + gap) - gap, dpr = devicePixelRatio || 1;
    canvas.width = width * dpr; canvas.height = h * dpr; canvas.style.height = h + 'px';
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    draw();
  }

  function draw() {
    const now = performance.now();
    ctx.clearRect(0, 0, width, canvas.height);
    const dots = Math.max(1, Math.round(cell / 6)), step = (cell - 2) / dots, size = Math.max(1, step - 1.6);
    data.models.forEach((m, i) => {
      const off = focus >= 0 && focus !== i ? .3 : 1, top = i * (laneH + gap);
      for (let k = 0; k < n; k++) {
        const x = (k % perRow) * cell, y = top + Math.floor(k / perRow) * cell, c = m.cells[k];
        const age = now - born[i][k], on = c && age >= 0, full = on && c.v >= 1;
        ctx.fillStyle = on ? color(i) : '#fff';
        ctx.globalAlpha = off * (full ? .3 : on ? .1 : .035);
        ctx.fillRect(x + .5, y + .5, cell - 1.5, cell - 1.5);
        for (let d = 0; d < dots * dots; d++) {
          const px = d % dots, py = (d / dots) | 0, noise = ((k * 73 + d * 151 + i * 37) % 97) / 97;
          // Partly right answers light that share of their dots.
          const lit = full || (on && noise < c.v * .8);
          const shimmer = still ? .85 : .68 + .32 * Math.sin(now / 900 + noise * 40);
          ctx.globalAlpha = off * (full ? shimmer : lit ? .34 : on ? .13 : .07);
          ctx.fillRect(x + 1.2 + px * step, y + 1.2 + py * step, size, size);
        }
        if (on && age < 420) {                     // a new answer arrives white-hot
          ctx.fillStyle = '#fff'; ctx.globalAlpha = off * (1 - age / 420) * .9;
          ctx.fillRect(x + .5, y + .5, cell - 1.5, cell - 1.5);
        }
      }
    });
    ctx.globalAlpha = 1;
  }

  let last = 0;
  function tick(t) {
    frame = 0;
    if (t - last > 33) { last = t; draw(); if (playing) text(); }
    schedule();
  }
  function schedule() { if (!frame && visible && !document.hidden && (!still || playing)) frame = requestAnimationFrame(tick); }

  /* Replay the run. Lanes move at each model's real relative speed. */
  function replay() {
    if (still) { text(); draw(); return; }
    const slowest = Math.max(...data.models.map(m => m.latency || 0)) || 1, start = performance.now() + 150;
    let end = start;
    data.models.forEach((m, i) => m.cells.forEach((c, k) => {
      if (!c) return;
      born[i][k] = start + 4200 * (m.latency || slowest) / slowest * (k + 1) / n;
      end = Math.max(end, born[i][k]);
    }));
    playing = true; const keep = status; status = 'Replaying the run at relative speed';
    text(); schedule();
    clearTimeout(replay.timer);
    replay.timer = setTimeout(() => { playing = false; status = keep === status ? '' : keep; text(); }, end - performance.now() + 450);
  }

  function setFocus(i) {
    if (i === focus) return;
    focus = i; list.classList.toggle('focus', i >= 0);
    rows.forEach((li, k) => li.classList.toggle('on', k === i));
    text(); draw();
  }
  function hit(e) {
    const r = canvas.getBoundingClientRect(), x = e.clientX - r.left, y = e.clientY - r.top;
    const i = Math.floor(y / (laneH + gap)), k = Math.floor(x / cell) + perRow * Math.floor((y - i * (laneH + gap)) / cell);
    return i >= 0 && i < data.models.length && k >= 0 && k < n && x >= 0 && x < width ? [i, k] : null;
  }
  const point = e => {
    const at = hit(e); tip.hidden = !at; setFocus(at ? at[0] : -1);
    if (!at) return;
    const c = data.models[at[0]].cells[at[1]], x = (at[1] % perRow + .5) * cell;
    tip.textContent = `${data.examples[at[1]]}: ${!c ? 'no answer yet' : c.v >= 1 ? 'right' : c.note || 'wrong'}`;
    const half = tip.offsetWidth / 2;
    tip.style.left = Math.min(Math.max(x, half), width - half) + 'px';
    tip.style.top = at[0] * (laneH + gap) - 6 + 'px';
  };
  canvas.addEventListener('pointermove', point);
  canvas.addEventListener('pointerdown', point);
  canvas.addEventListener('pointerleave', e => {
    if (e.pointerType === 'touch') return;        // keep the tip up after a tap
    tip.hidden = true; setFocus(-1); });
  canvas.addEventListener('click', e => { const at = hit(e); if (at && options.onPick) options.onPick(at[1], at[0]); });
  rows.forEach((li, i) => { li.onpointerenter = () => setFocus(i); li.onpointerleave = () => setFocus(-1); });

  new ResizeObserver(layout).observe(canvas);
  new IntersectionObserver(([e]) => { visible = e.isIntersecting; schedule(); }).observe(root);
  document.addEventListener('visibilitychange', schedule);

  const button = (label, fn) => { const b = document.createElement('button'); b.type = 'button'; b.textContent = label; b.onclick = fn; return b; };
  const api = {
    replay, button,
    status(html) { status = html; text(); },
    action(...buttons) { $('.act').replaceChildren(...buttons); },
    foot(message, ...buttons) { $('.foot').hidden = !message; $('.foot p').textContent = message; $('.foot div').replaceChildren(...buttons); },
    clear() { data.models.forEach((m, i) => { m.cells = m.cells.map(() => null); born[i].fill(Infinity); }); text(); draw(); },
    /* Live runs: take newly arrived answers. */
    update(models) {
      models.forEach((m, i) => m.cells.forEach((c, k) => {
        if (c && !data.models[i].cells[k]) { data.models[i].cells[k] = c; born[i][k] = performance.now(); }
      }));
      text(); schedule();
      if (still) draw();
    },
  };
  text(); layout(); schedule();
  return api;
}
