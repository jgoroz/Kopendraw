/* node tests/test_panel.js. Simulate DOM and events without a display. */
const fs = require("node:fs"),
  vm = require("node:vm"),
  path = require("node:path");
const assert = require("node:assert/strict");
const directory = path.join(__dirname, "..", "plugin");
const read = (f) => fs.readFileSync(path.join(directory, f), "utf8");
const delay = (n) => new Promise((r) => setTimeout(r, n));

function mockEditor() {
  const drawings = new Map();
  const doc = {
    GetDrawingsByName(ids) {
      return ids.map((id) => drawings.get(id)).filter(Boolean);
    },
    GetCurrentParagraph() {
      return {
        AddDrawing(s) {
          drawings.set(s.id, s);
          return {};
        },
      };
    },
  };
  return {
    GetDocument: () => doc,
    CreateNoFill: () => null,
    RGB: (...c) => c,
    CreateSolidFill: (c) => c,
    CreateStroke: (w, c) => ({ w, c }),
    CreateCustomGeometry() {
      return {
        paths: [],
        GetPathCount() {
          return this.paths.length;
        },
        AddPath() {
          const p = {
            points: [],
            SetWidth(w) {
              this.w = w;
            },
            SetHeight(h) {
              this.h = h;
            },
            SetFill(v) {
              assert.equal(v, "none");
            },
            SetStroke(v) {
              assert.equal(v, true);
            },
            MoveTo(x, y) {
              assert.equal(this.points.length, 0);
              this.points.push([x, y]);
            },
            LineTo(x, y) {
              assert.ok(this.points.length);
              this.points.push([x, y]);
            },
          };
          this.paths.push(p);
          return p;
        },
      };
    },
    CreateShape() {
      return {
        SetName(id) {
          this.id = id;
        },
        GetName() {
          return this.id;
        },
        SetSize(w, h) {
          this.size = [w, h];
        },
        SetWrappingStyle(v) {
          this.wrap = v;
          return true;
        },
        SetHorPosition(k, x) {
          this.x = x;
        },
        SetVerPosition(k, y) {
          this.y = y;
        },
        SetGeometry(g) {
          this.g = g;
        },
        GetGeometry() {
          return this.g;
        },
        SetLine(c) {
          this.line = c;
        },
        Delete() {
          drawings.delete(this.id);
        },
      };
    },
  };
}

function loadSettings(Api, useV10, extra = {}) {
  const fields = {},
    calls = [],
    key = useV10 ? "a".repeat(64) : "";
  let stream;
  for (const [, id] of read("index.html").matchAll(/\bid="([^"]+)"/g))
    fields[id] = {
      style: {},
      setAttribute(k, v) {
        this[k] = v;
      },
    };
  const noop = () => {};
  fields.papel.width = 600;
  fields.papel.height = 800;
  fields.papel.getContext = () => new Proxy({}, { get: () => noop });
  fields.papel.setPointerCapture = noop;
  fields.papel.getBoundingClientRect = () => ({ left: 0, top: 0, width: 300, height: 400 });
  fields.color.value = "16,68,122";
  fields.ancho.value = "21600";
  const ctx = {
    document: { getElementById: (id) => fields[id] },
    setTimeout,
    clearTimeout,
    addEventListener: noop,
    Asc: { scope: {}, plugin: {} },
    EventSource: class {
      constructor(url) {
        assert.equal(url, "http://127.0.0.1:38471/lapiz/" + (key || "12345678"));
        stream = this;
      }
      close() {
        this.cerrado = true;
      }
    },
  };
  const send = async (fn, data) => {
    calls.push(data);
    const script = "(" + fn.toString() + ")(" + (useV10 ? JSON.stringify(data) : "") + ")";
    return vm.runInNewContext(script, { Api, Asc: { scope: { tinta: data } } });
  };
  if (useV10) ctx.Editor = { RunMacro: send };
  else ctx.Asc.plugin.callCommand = (fn, close, calc, cb) => send(fn, ctx.Asc.scope.tinta).then(cb);
  Object.assign(ctx, extra);
  ctx.window = ctx;
  vm.createContext(ctx);
  for (const f of ["motor.js", "dibujo.js", "panel.js"])
    vm.runInContext(read(f).replace('const claveLocal="";', 'const claveLocal="' + key + '";'), ctx, {
      filename: f,
    });
  ctx.Asc.plugin.init();
  return { campos: fields, llamadas: calls, ctx, canal: () => stream };
}
async function testPanel(Api = mockEditor(), useV10 = true, events = null) {
  const { campos: fields, llamadas: calls, canal: readChannel } = loadSettings(Api, useV10);
  const key = useV10;
  let stream;
  function verify(n) {
    const id = calls.at(-1).id,
      ds = Api.GetDocument().GetDrawingsByName([id]);
    assert.equal(ds.length, n ? 1 : 0, fields.estado.textContent);
    if (n) assert.equal(ds[0].GetGeometry().GetPathCount(), n, fields.estado.textContent);
    assert.equal(fields.estado.className, "", fields.estado.textContent);
  }
  fields.color2.onclick();
  assert.equal(fields.color.value, "195,45,43");
  fields.color0.onclick();
  fields.ancho2.onclick();
  assert.equal(fields.ancho.value, "36000");
  fields.ancho1.onclick();
  fields.demo.onclick();
  await delay(30);
  verify(2);
  assert.deepEqual(
    Array.from(calls[0].trazos, (a) => a.length),
    [242, 4],
  );
  const drawingId = Api.GetDocument().GetDrawingsByName([calls[0].id])[0];
  fields.modo1.onclick();
  assert.equal(fields.modo1["aria-pressed"], "true");
  await delay(30);
  verify(2);
  if (drawingId.size) {
    assert.deepEqual(drawingId.size, [7560000, 10080000]);
    assert.equal(drawingId.wrap, "inFront");
    assert.equal(drawingId.x, 0);
    assert.equal(drawingId.y, 306000);
  }
  fields.modo0.onclick();
  assert.equal(fields.modo1["aria-pressed"], "false");
  await delay(30);
  verify(2);
  const height = drawingId.size?.[1];
  if (drawingId.size) {
    assert.equal(drawingId.wrap, "inline");
    assert.ok(height < 5000000);
  }
  fields.quitar.onclick();
  await delay(30);
  verify(1);
  if (drawingId.size) assert.ok(drawingId.size[1] < height);
  fields.quitar.onclick();
  await delay(30);
  verify(0);
  fields.nuevo.onclick();
  if (key) assert.equal(fields.pin.hidden, true);
  fields.pin.value = key ? "" : "12345678";
  fields.conectar.onclick();
  stream = readChannel();
  stream.onopen();
  const receive = (o) => stream.onmessage({ data: JSON.stringify(o) });
  const strokes = events || [
    { p: [0.2, 0.1] },
    { p: [0.3, 0.7] },
    { up: 1 },
    { p: [0.3, 0.6] },
    { p: [0.8, 0.7] },
    { up: 1 },
  ];
  let count = 0;
  for (const event of strokes) {
    receive(event);
    if (event.up) {
      count++;
      await delay(35);
      verify(count);
    }
    if (events && event.p) await delay(2);
  }
  assert.equal(count, 2);
  const original = JSON.stringify(calls.at(-1).trazos);
  const erasePath = async (a, b) => {
    receive({ goma: a });
    receive({ goma: b });
    receive({ up: 1 });
    await delay(35);
  };
  await erasePath([0.98, 0.1], [0.98, 0.9]);
  verify(2);
  await erasePath([0.15, 0.41], [0.36, 0.41]);
  verify(1);
  fields.quitar.onclick();
  await delay(35);
  verify(2);
  assert.equal(JSON.stringify(calls.at(-1).trazos), original);
  await erasePath([0.4, 0], [0.4, 1]);
  if (!events) verify(1);
  else verify(0);
  fields.quitar.onclick();
  await delay(35);
  verify(2);
  assert.equal(JSON.stringify(calls.at(-1).trazos), original);
  receive({ fin: "ok" });
  assert.ok(stream.cerrado);
  assert.equal(fields.pin.disabled, false);
  const last = calls.at(-1);
  assert.notEqual(last.id, calls[0].id);
  assert.ok(calls.some((d) => d.id === last.id && d.existe));
  assert.equal(last.trazos.length, 2);
  assert.ok(last.trazos.every((a) => a.length > 2));
  fields.nuevo.onclick();
  assert.equal(fields.demo.disabled, false);
  console.log(
    "Panel OK ·",
    useV10 ? "RunMacro" : "callCommand",
    "· last drawing",
    last.trazos.map((a) => a.length / 2).join(" + "),
    "points",
  );
  return last;
}
module.exports = testPanel;
module.exports.cargar = loadSettings;
if (require.main === module)
  testPanel()
    .then(() => testPanel(undefined, false))
    .catch((e) => {
      console.error(e);
      process.exitCode = 1;
    });
