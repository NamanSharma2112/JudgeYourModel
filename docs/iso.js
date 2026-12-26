/* A small isometric drawing kit. x runs down-right, y runs down-left, z runs up. */
const INK = '#17181a', BLUE = '#2f80ed', ORANGE = '#ff7436', AQUA = '#0fbf9c', YELLOW = '#ffb91f', PINK = '#ff7fae', RED = '#e5484d', WHITE = '#ffffff', GREY = '#d5d8de';

function shade(hex, k) {
  return '#' + [1, 3, 5].map(i => Math.round(parseInt(hex.slice(i, i + 2), 16) * k).toString(16).padStart(2, '0')).join('');
}

class Iso {
  constructor(unit = 10) { this.u = unit; this.min = [1e9, 1e9]; this.max = [-1e9, -1e9]; }
  at(x, y, z = 0) {
    const p = [(x - y) * .866 * this.u, ((x + y) * .5 - z) * this.u];
    for (const i of [0, 1]) { this.min[i] = Math.min(this.min[i], p[i]); this.max[i] = Math.max(this.max[i], p[i]); }
    return p;
  }
  face(points, fill, extra = '') {
    return `<path fill="${fill}" ${extra} d="M${points.map(p => this.at(...p).map(v => v.toFixed(1)).join(' ')).join('L')}z"/>`;
  }
  box(x, y, z, w, d, h, c) {
    const X = x + w, Y = y + d, Z = z + h;
    return this.face([[x, Y, z], [X, Y, z], [X, Y, Z], [x, Y, Z]], shade(c, .82))
      + this.face([[X, y, z], [X, Y, z], [X, Y, Z], [X, y, Z]], shade(c, .64))
      + this.face([[x, y, Z], [X, y, Z], [X, Y, Z], [x, Y, Z]], c);
  }
  floor(x, y, w, d, c) { return this.face([[x, y, 0], [x + w, y, 0], [x + w, y + d, 0], [x, y + d, 0]], c); }
  line(points, c, width = 2, extra = '') {
    return `<path fill="none" stroke="${c}" stroke-width="${width}" stroke-linecap="round" stroke-linejoin="round" ${extra} d="M${points.map(p => this.at(...p).map(v => v.toFixed(1)).join(' ')).join('L')}"/>`;
  }
  /* Marks lying on a face: "top", "left" (faces y) or "right" (faces x). Units match x, y and z. */
  tick(face, x, y, z, s, c, width = 4) { return this.mark(face, x, y, z, [[0, .5], [.35, .15], [1, .9]], s, c, width); }
  cross(face, x, y, z, s, c, width = 4) {
    return this.mark(face, x, y, z, [[0, 0], [1, 1]], s, c, width) + this.mark(face, x, y, z, [[0, 1], [1, 0]], s, c, width);
  }
  mark(face, x, y, z, points, s, c, width) {
    const place = { top: ([a, b]) => [x + s / 2 + (a - b) * s * .75, y + s / 2 + (1 - a - b) * s * .75, z], left: ([a, b]) => [x + a * s, y, z + b * s], right: ([a, b]) => [x, y + (1 - a) * s, z + b * s] }[face];
    return this.line(points.map(place), c, width);
  }
  svg(body, label, pad = 14) {
    const [x, y] = this.min, w = this.max[0] - x, h = this.max[1] - y;
    return `<svg viewBox="${(x - pad).toFixed(0)} ${(y - pad).toFixed(0)} ${(w + 2 * pad).toFixed(0)} ${(h + 2 * pad).toFixed(0)}" role="img" aria-label="${label}">${body}</svg>`;
  }
}
const group = (cls, body, style = '') => `<g class="${cls}" style="${style}">${body}</g>`;
