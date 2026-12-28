const assert = require("node:assert/strict");
const M = require("../plugin/motor.js");
const { cargar: loadSettings } = require("./test_panel.js");
const delay = (t) => new Promise((r) => setTimeout(r, t));
function engine() {
  const nom = (p) => M.reconocer(p, 600, 800)?.nombre;
  assert.equal(nom([2000, 3100, 5000, 3120, 8000, 3130]), "Line");
  assert.equal(nom([2000, 3100, 8000, 3100, 7000, 2600, 8000, 3100, 7000, 3600]), "Arrow");
  assert.equal(nom([1000, 1000, 6000, 1000, 6000, 7000, 1000, 7000, 1000, 1000]), "Rectangle");
  assert.equal(nom([2000, 2000, 2010, 2005]), undefined);
  assert.equal(nom([500, 3000, 3500, 1000, 5500, 7000, 9000, 3000]), undefined);
  const circle = Array.from({ length: 25 }, (_, i) => [
    5000 + 4000 * Math.cos((Math.PI * i) / 12),
    5000 + 3000 * Math.sin((Math.PI * i) / 12),
  ]).flat();
  assert.equal(nom(circle), "Circle");
  assert.equal(M.reconocer(circle, 800, 600).nombre, "Ellipse");
  const a = [0, 0, 500, 700, 1000, 0],
    s = M.suave(a, 3);
  assert.ok(s[3] > 0 && s[3] < a[3]);
  assert.equal(s[0], 0);
  assert.equal(s.at(-2), 1000);
  const tr = M.trazo([1000, 2000, 4000, 2000, 9000, 2000], {
    color: M.paleta[0],
    ancho: 21600,
    fuerza: true,
  });
  tr.tinta.p = [0, 0.5, 1];
  const outline = M.modelo([tr], 600, 800).estilos[0].contorno;
  assert.ok(Math.abs(outline[1] - 2000) < Math.abs(outline[5] - 2000));
  const obj = JSON.parse(JSON.stringify(M.serializar([tr], 1, "pagina")));
  assert.deepEqual(M.restaurar(obj), [tr]);
  obj.lineas[0].xy[0] = 10001;
  assert.throws(() => M.restaurar(obj), /draft/);
}
function createStorage() {
  const storage = new Map();
  return {
    get length() {
      return storage.size;
    },
    key: (i) => Array.from(storage.keys())[i],
    getItem: (k) => storage.get(k) || null,
    setItem: (k, v) => storage.set(k, String(v)),
    removeItem: (k) => storage.delete(k),
  };
}
async function panel(Api) {
  const localStorage = createStorage(),
    requests = [];
  const extra = {
    localStorage,
    AbortController,
    fetch: async (url, req) => {
      requests.push({ url, datos: JSON.parse(req.body) });
      return { ok: true, json: async () => ({ ruta: "sample.svg", texto: "Handwriting sample" }) };
    },
  };
  if (!Api)
    extra.Editor = {
      RunMacro: async (fn, data) => {
        v.llamadas.push(data);
        return data.accion ? "listo" : "ok";
      },
    };
  let v = loadSettings(Api, true, extra),
    c = v.campos;
  c.suave.value = "2";
  c.suave.oninput();
  c.compacto.onclick();
  c.giro.onclick();
  c.color3.onclick();
  c.ancho0.onclick();
  v = loadSettings(Api, true, extra);
  c = v.campos;
  assert(c.papel.hidden);
  assert.equal(c.color.value, "0,111,85");
  assert.equal(c.ancho.value, "12600");
  assert.equal(c.papel.width, 800);
  assert.equal(c.suave.value, "2");
  c.compacto.onclick();
  for (let j = 0; j < 3; j++) c.giro.onclick();
  c.conectar.onclick();
  v.canal().onopen();
  const send = (o) => v.canal().onmessage({ data: JSON.stringify(o) });
  const draw = async (list, highlight = false) => {
    list.forEach((p, i) => send({ p, marcar: highlight, presion: i / (list.length - 1) }));
    send({ up: 1 });
    await delay(45);
    assert.equal(c.estado.className, "", c.estado.textContent);
  };
  await draw([
    [0.08, 0.22],
    [0.2, 0.12],
    [0.4, 0.32],
    [0.55, 0.16],
    [0.73, 0.27],
    [0.91, 0.16],
  ]);
  c.color2.onclick();
  c.ancho2.onclick();
  await draw([
    [0.1, 0.37],
    [0.83, 0.34],
  ]);
  await draw(
    [
      [0.21, 0.38],
      [0.76, 0.33],
    ],
    true,
  );
  c.color0.onclick();
  c.presion.onclick();
  await draw(Array.from({ length: 45 }, (_, i) => [0.12 + i / 60, 0.5 + 0.05 * Math.sin(i / 4)]));
  c.presion.onclick();
  const drawing = v.llamadas.at(-1);
  assert.equal(drawing.estilos.length, 4);
  assert.equal(drawing.estilos[0].ancho, 12600);
  assert.equal(drawing.estilos[1].rgb.join(","), "195,45,43");
  assert.equal(drawing.estilos[2].marca, true);
  assert(drawing.estilos[3].contorno.length > 20);
  c.modo1.onclick();
  await delay(45);
  assert.equal(c.estado.className, "", c.estado.textContent);
  c.modo0.onclick();
  await delay(45);
  assert.equal(c.estado.className, "", c.estado.textContent);
  send({ goma: [0.5, 0.42] });
  send({ goma: [0.5, 0.57] });
  send({ up: 1 });
  await delay(45);
  assert.equal(v.llamadas.at(-1).estilos.length, 3);
  c.quitar.onclick();
  await delay(45);
  assert.equal(JSON.stringify(v.llamadas.at(-1).estilos), JSON.stringify(drawing.estilos));
  await c.svg.onclick();
  assert.equal(requests[0].datos.trazos.length, 4);
  await c.texto.onclick();
  assert.equal(c.resultado.value, "Handwriting sample");
  if (!Api) {
    await c.insertarTexto.onclick();
    assert.equal(v.llamadas.at(-1).tipo, "texto");
    c.resultado.value = "x^2+2";
    await c.insertarFormula.onclick();
    assert.equal(v.llamadas.at(-1).tipo, "formula");
  }
  await c.seguir.onclick();
  assert.equal(c.estado.className, "", c.estado.textContent);
  assert.equal(c.conectar.textContent, "Pause");
  assert(!v.canal().cerrado);
  send({ p: [0.1, 0.4] });
  send({ p: [0.45, 0.403] });
  send({ p: [0.9, 0.406] });
  await delay(610);
  send({ up: 1 });
  await delay(45);
  const nextParagraph = v.llamadas.at(-1);
  assert.equal(nextParagraph.trazos[0].length, 4);
  assert.equal(nextParagraph.trazos[0][1], nextParagraph.trazos[0][3]);
  assert.notEqual(nextParagraph.id, drawing.id);
  if (Api) {
    const doc = Api.GetDocument();
    const a = doc.GetDrawingsByName([drawing.id])[0],
      b = doc.GetDrawingsByName([nextParagraph.id])[0];
    assert.equal(a.GetClassType(), "group");
    assert.equal(a.GetParentParagraph().GetPosInParent(), 0);
    assert.equal(b.GetParentParagraph().GetPosInParent(), 1);
  } else {
    v = loadSettings(Api, true, extra);
    c = v.campos;
    assert(!c.avisoBorrador.hidden);
    c.recuperar.onclick();
    await delay(40);
    assert.deepEqual(
      JSON.parse(JSON.stringify(v.llamadas.at(-1).trazos)),
      JSON.parse(JSON.stringify(nextParagraph.trazos)),
    );
    c.nuevo.onclick();
    assert.equal(c.avisoBorrador.hidden, true);
    c.conectar.onclick();
    v.canal().onopen();
    send({ p: [0.05, 0.2], marcar: true });
    send({ p: [0.2, 0.2], marcar: true });
    send({ p: [0.2, 0.2], marcar: false });
    send({ up: 1 });
    await delay(40);
    assert.equal(v.llamadas.at(-1).estilos.length, 1, "Releasing the button must not add another dot");
    c.compacto.onclick();
    for (let i = 0; i < 10004; i++) send({ p: [i % 2, 0.6] });
    send({ up: 1 });
    await delay(45);
    const saved = M.restaurar(
      JSON.parse(localStorage.getItem("tintakobo.v2.dibujo." + v.llamadas.at(-1).id)),
    );
    assert.equal(
      saved.reduce((n, a) => n + a.length / 2, 0),
      10000,
    );
    c.nuevo.onclick();
  }
  console.log(
    "OK · preferences, four styles, mock export, next drawing without disconnecting and straight line on hold",
  );
  return drawing;
}
module.exports = panel;
if (require.main === module) {
  engine();
  panel().catch((e) => {
    console.error(e);
    process.exitCode = 1;
  });
}
