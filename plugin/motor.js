/* Panel coordinates are ten-thousandths. Measure distances on a
 * 3:4 canvas to preserve circles. */
const InkEngine = (() => {
  "use strict";
  const palette = ["16,68,122", "16,24,32", "195,45,43", "0,111,85"];
  const widths = [12600, 21600, 36000];
  const controller = (n, a, b) => Math.max(a, Math.min(b, n));
  function smooth(p, nivel) {
    if (!nivel || p.length < 6) return p.slice();
    let a = p.slice();
    for (let k = 0; k < nivel; k++) {
      const b = a.slice();
      for (let i = 2; i < a.length - 2; i++) {
        b[i] = (a[i - 2] + 2 * a[i] + a[i + 2]) / 4;
      }
      a = b;
    }
    return a.map(Math.round);
  }
  function recognize(p, w, h) {
    if (p.length < 4) return null;
    const pts = [];
    for (let i = 0; i < p.length; i += 2) pts.push([(p[i] * w) / 10000, (p[i + 1] * h) / 10000]);
    const dist = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1]);
    const first = pts[0],
      finishStroke = pts[pts.length - 1];
    const result = (nombre, list) => ({
      nombre,
      puntos: list.flatMap(([x, y]) => [
        controller(Math.round((10000 * x) / w), 0, 10000),
        controller(Math.round((10000 * y) / h), 0, 10000),
      ]),
    });
    let x0 = w,
      x1 = 0,
      y0 = h,
      y1 = 0,
      total = 0,
      k = 0;
    for (let i = 0; i < pts.length; i++) {
      const [x, y] = pts[i];
      x0 = Math.min(x, x0);
      x1 = Math.max(x, x1);
      y0 = Math.min(y, y0);
      y1 = Math.max(y, y1);
      if (i) total += dist(pts[i - 1], pts[i]);
      if (dist(pts[i], first) > dist(pts[k], first)) k = i;
    }
    const width = x1 - x0,
      height = y1 - y0,
      diag = Math.hypot(width, height),
      l = dist(first, finishStroke);
    if (diag < 32) return null;
    function straight(idx) {
      const [x, y] = first,
        [u, v] = pts[idx],
        lengthPx = dist(first, pts[idx]);
      if (lengthPx < 30) return false;
      for (let i = 1; i < idx; i++) {
        const [a, b] = pts[i];
        if (Math.abs((a - x) * (v - y) - (b - y) * (u - x)) / lengthPx > Math.max(3, lengthPx * 0.045))
          return false;
      }
      return true;
    }
    if (l > diag * 0.88 && total < 1.17 * l && straight(pts.length - 1)) {
      const endPoint = finishStroke.slice();
      for (let j = 0; j < 2; j++)
        if (Math.abs(first[j] - finishStroke[j]) < 0.055 * l) endPoint[j] = first[j];
      return result("Line", [first, endPoint]);
    }
    // For a single-stroke arrow, follow the shaft, draw one wing,
    // return to the tip, then draw the other wing.
    if (k > 0 && k + 2 < pts.length && straight(k)) {
      const v = pts[k],
        lengthPx = dist(first, v);
      const dx = (v[0] - first[0]) / lengthPx,
        dy = (v[1] - first[1]) / lengthPx;
      let pos = 0,
        neg = 0,
        backtrack = 0;
      for (let i = k + 1; i < pts.length; i++) {
        const x = pts[i][0] - v[0],
          y = pts[i][1] - v[1],
          lat = y * dx - x * dy;
        pos = Math.max(pos, lat);
        neg = Math.min(neg, lat);
        backtrack = Math.max(backtrack, -x * dx - y * dy);
      }
      if (
        pos > 3 &&
        neg < -3 &&
        backtrack > 6 &&
        backtrack < lengthPx * 0.48 &&
        Math.max(pos, -neg) < backtrack * 1.3
      ) {
        const size = controller(backtrack, 8, Math.min(40, lengthPx * 0.34));
        const wing = (sign) => [
          v[0] - size * (dx + sign * 0.5 * dy),
          v[1] - size * (dy - sign * 0.5 * dx),
        ];
        return result("Arrow", [first, v, wing(1), v, wing(-1)]);
      }
    }
    if (width < 19 || height < 19 || l > diag * 0.21 || total < diag * 1.55 || total > diag * 3.6)
      return null;
    const X = (x0 + x1) / 2,
      Y = (y0 + y1) / 2;
    const corners = [
      [x0, y0],
      [x1, y0],
      [x1, y1],
      [x0, y1],
    ];
    const shortSide = Math.min(width, height);
    if (
      corners.every((c) => pts.some((a) => dist(a, c) < shortSide * 0.145)) &&
      pts.every(([x, y]) => Math.min(x - x0, y - y0, x1 - x, y1 - y) < shortSide * 0.14)
    )
      return result("Rectangle", [...corners, corners[0]]);
    if (pts.length < 9) return null;
    let error = 0;
    for (const [x, y] of pts)
      error += Math.abs(Math.hypot((2 * (x - X)) / width, (2 * (y - Y)) / height) - 1);
    if (error / pts.length > 0.13) return null;
    const circular = Math.abs(width - height) < shortSide * 0.14;
    const rx = circular ? Math.min((width + height) / 4, X, w - X, Y, h - Y) : width / 2,
      ry = circular ? rx : height / 2;
    return result(
      circular ? "Circle" : "Ellipse",
      Array.from({ length: 65 }, (_, j) => [
        X + rx * Math.cos((j * Math.PI) / 32),
        Y + ry * Math.sin((j * Math.PI) / 32),
      ]),
    );
  }
  // Represent variable widths as a closed outline.
  // DrawingML applies one width per stroke.
  function outlinePath(a, p, width, w, h) {
    const leftEdge = [],
      de = [];
    for (let i = 0; i < a.length; i += 2) {
      const j = Math.max(0, i - 2),
        k = Math.min(a.length - 2, i + 2);
      let dx = (a[k] - a[j]) * w,
        dy = (a[k + 1] - a[j + 1]) * h;
      const len = Math.hypot(dx, dy) || 1;
      const q = p[i / 2],
        pres = (2 * q + (p[i / 2 - 1] ?? q) + (p[i / 2 + 1] ?? q)) / 4;
      const radius = (width / 21600) * (0.4 + 1.4 * pres);
      const side = (s) => [
        Math.round(a[i] - (((s * dy) / len) * radius * 10000) / w),
        Math.round(a[i + 1] + (((s * dx) / len) * radius * 10000) / h),
      ];
      leftEdge.push(side(1));
      de.push(side(-1));
    }
    return leftEdge.concat(de.reverse()).flat();
  }
  function model(lines, w, h) {
    const paths = [],
      styles = [];
    let width = 0;
    for (const a of lines) {
      const s = a.tinta;
      const pts = s.figura ? s.figura.puntos.slice() : smooth(a, s.suave);
      const e = {
        rgb: s.marca ? [255, 201, 14] : s.color.split(",").map(Number),
        ancho: s.marca ? 145000 : s.ancho,
        marca: s.marca,
      };
      if (s.fuerza && !s.marca && !s.figura && pts.length >= 4 && s.p.length === pts.length / 2)
        e.contorno = outlinePath(pts, s.p, e.ancho, w, h);
      width = Math.max(width, e.ancho * (e.contorno ? 2.2 : 1));
      paths.push(pts);
      styles.push(e);
    }
    return { trazos: paths, estilos: styles, ancho: Math.ceil(width), horizontal: w > h };
  }
  function stroke(strokes, style) {
    const a = strokes.slice();
    a.tinta = {
      color: style.color,
      ancho: style.ancho,
      marca: !!style.marca,
      suave: style.suave || 0,
      fuerza: !!style.fuerza,
      p: [],
      figura: null,
    };
    return a;
  }
  function serialize(lines, turns, mode) {
    return {
      v: 2,
      giros: turns,
      modo: mode,
      fecha: Date.now(),
      lineas: lines.map((a) => ({ xy: a.slice(), tinta: a.tinta })),
    };
  }
  function restore(obj) {
    const invalid = () => {
      throw new Error("Incomplete or incompatible draft.");
    };
    if (
      !obj ||
      obj.v !== 2 ||
      ![0, 1, 2, 3].includes(obj.giros) ||
      !["auto", "pagina"].includes(obj.modo) ||
      !Array.isArray(obj.lineas) ||
      obj.lineas.length > 250 ||
      !obj.lineas.length
    )
      invalid();
    let n = 0;
    const valid = (a) =>
      Array.isArray(a) &&
      a.length >= 2 &&
      a.length % 2 === 0 &&
      a.every((x) => Number.isFinite(x) && x >= 0 && x <= 10000);
    return obj.lineas.map(({ xy, tinta: s }) => {
      if (
        !valid(xy) ||
        (n += xy.length) > 20000 ||
        !s ||
        !palette.includes(s.color) ||
        !widths.includes(s.ancho) ||
        ![0, 1, 2, 3].includes(s.suave) ||
        !Array.isArray(s.p) ||
        s.p.length > xy.length / 2 ||
        !s.p.every((x) => Number.isFinite(x) && x >= 0 && x <= 1)
      )
        invalid();
      const a = stroke(xy, s);
      a.tinta.p = s.p.slice();
      if (s.figura) {
        if (!valid(s.figura.puntos) || s.figura.puntos.length > 130) invalid();
        a.tinta.figura = { puntos: s.figura.puntos.slice() };
      }
      return a;
    });
  }
  return {
    paleta: palette,
    anchos: widths,
    suave: smooth,
    reconocer: recognize,
    modelo: model,
    trazo: stroke,
    serializar: serialize,
    restaurar: restore,
  };
})();
if (typeof module !== "undefined") module.exports = InkEngine;
