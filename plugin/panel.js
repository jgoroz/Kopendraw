(function () {
  "use strict";
  // prettier-ignore
  const claveLocal="";
  const $ = (id) => document.getElementById(id);
  const M = InkEngine,
    canvas = $("papel"),
    ctx = canvas.getContext("2d");
  let eraser = null,
    history = [],
    strokes = [],
    currentStroke = null,
    drawingId = "",
    exists = false;
  let ready = false,
    saving = false,
    pendingChanges = false,
    timer = null,
    failed = false,
    source = null,
    turns = 0,
    mouse = false;
  let busy = false,
    reading = false,
    shapeTimer = null,
    last = null,
    draftTimer = null;
  let remaining = 0,
    toolSwitch = null;
  const options = { compacto: false, formas: true, presion: false, marcador: false };
  const menus = { modo: ["auto", "pagina"], color: M.paleta, ancho: M.anchos.map(String) };
  const settingsKey = "tintakobo.v2.ajustes",
    draftPrefix = "tintakobo.v2.dibujo.";
  const setStatus = (msg, error = false) => {
    $("estado").textContent = msg;
    $("estado").className = error ? "error" : "";
  };
  function showMessage(msg, error = false) {
    $("accion").textContent = msg;
    $("accion").className = error ? "error" : "";
  }
  function updateControls() {
    const busyDrawing = !!currentStroke || !!eraser || saving || busy;
    const pending = busyDrawing || pendingChanges;
    $("quitar").disabled = !history.length || busyDrawing || failed;
    $("nuevo").disabled = (!strokes.length && !history.length && !failed) || pending;
    $("seguir").disabled = pending || !exists || !strokes.length || failed;
    $("demo").disabled = !ready || pending || !!strokes.length || failed;
    $("giro").disabled = !!strokes.length || !!history.length || busyDrawing;
    $("recuperar").disabled = !!strokes.length || pending || !ready;
    for (const name of ["svg", "png", "texto", "formula"])
      $(name).disabled = !strokes.length || !!currentStroke || !!eraser || reading || busy;
    for (const name of ["insertarTexto", "insertarFormula"])
      $(name).disabled = $("seguir").disabled || reading || !$("resultado").value?.trim();
  }
  function withStorage(fn, value) {
    try {
      return fn(window.localStorage);
    } catch (_) {
      $("memoria").hidden = false;
      $("memoria").textContent = "Could not save the local draft or preferences. Save your DOCX.";
      return value;
    }
  }
  function previousDrafts() {
    return withStorage((db) => {
      const list = [];
      for (let i = 0; i < db.length; i++) {
        const k = db.key(i);
        if (!k || !k.startsWith(draftPrefix) || k === draftPrefix + drawingId) continue;
        try {
          const obj = JSON.parse(db.getItem(k));
          if (obj && obj.v === 2 && Number.isFinite(obj.fecha)) list.push({ k, obj });
        } catch (_) {}
      }
      return list.sort((a, b) => b.obj.fecha - a.obj.fecha);
    }, []);
  }
  let candidate = null;
  function listDrafts() {
    const list = previousDrafts();
    candidate = list[0] || null;
    $("avisoBorrador").hidden = !candidate;
    if (candidate)
      $("fecha").textContent =
        "Draft · " +
        new Date(candidate.obj.fecha).toLocaleString("en-US") +
        " · A copy will be inserted in the selected paragraph.";
  }
  function saveDraft() {
    clearTimeout(draftTimer);
    draftTimer = null;
    if (!ready) return;
    withStorage((db) => {
      if (!strokes.length) {
        db.removeItem(draftPrefix + drawingId);
        return;
      }
      db.setItem(
        draftPrefix + drawingId,
        JSON.stringify(M.serializar(strokes, turns, $("modo").value)),
      );
    });
  }
  function savePreferences() {
    const obj = {
      ...options,
      giros: turns,
      modo: $("modo").value,
      color: $("color").value,
      ancho: $("ancho").value,
      suave: $("suave").value,
    };
    withStorage((db) => db.setItem(settingsKey, JSON.stringify(obj)));
  }
  function renderButtons() {
    for (const [id, values] of Object.entries(menus)) {
      values.forEach((v, i) => $(id + i).setAttribute("aria-pressed", String($(id).value === v)));
    }
    for (const id of Object.keys(options)) $(id).setAttribute("aria-pressed", String(options[id]));
    $("nivel").textContent = ["Off", "Light", "Medium", "Strong"][+$("suave").value];
    $("info").textContent =
      $("modo").value === "pagina" ? "Ink floats over the entire page." : "Fit the frame to the ink.";
    $("info").hidden = canvas.hidden = options.compacto;
    $("compacto").textContent = options.compacto ? "Show canvas" : "Compact";
    $("giro").textContent = "Rotation " + turns * 90 + "°";
  }
  function orient() {
    canvas.width = turns % 2 ? 800 : 600;
    canvas.height = turns % 2 ? 600 : 800;
    canvas.style.aspectRatio = turns % 2 ? "4/3" : "3/4";
    renderButtons();
  }
  function loadSettings() {
    const obj = withStorage((db) => JSON.parse(db.getItem(settingsKey) || "{}"), {}) || {};
    for (const [id, values] of Object.entries(menus))
      $(id).value = values.includes(obj[id]) ? obj[id] : id === "ancho" ? "21600" : values[0];
    for (const id of Object.keys(options)) if (typeof obj[id] === "boolean") options[id] = obj[id];
    turns = [0, 1, 2, 3].includes(obj.giros) ? obj.giros : 0;
    $("suave").value = ["0", "1", "2", "3"].includes(obj.suave) ? obj.suave : "0";
    $("ajustes").open = !options.compacto;
    orient();
  }
  function resetDrawing(complete = false) {
    clearTimeout(draftTimer);
    draftTimer = null;
    clearTimeout(shapeTimer);
    if (complete && !failed) withStorage((db) => db.removeItem(draftPrefix + drawingId));
    drawingId = "Kopendraw_" + Date.now().toString(36) + "_" + Math.random().toString(36).slice(2, 10);
    history = [];
    eraser = null;
    strokes = [];
    exists = false;
    currentStroke = null;
    failed = false;
    pendingChanges = false;
    toolSwitch = null;
    $("resultado").value = "";
    showMessage("");
    listDrafts();
    render();
    updateControls();
  }
  function model() {
    return { modo: $("modo").value, ...M.modelo(strokes, canvas.width, canvas.height) };
  }
  function render() {
    if (canvas.hidden) return;
    const w = canvas.width,
      h = canvas.height;
    ctx.clearRect(0, 0, w, h);
    ctx.fillStyle = "#cfdce1";
    for (let i = 25; i < w; i += 25) for (let j = 25; j < h; j += 25) ctx.fillRect(i, j, 2, 2);
    ctx.lineCap = "round";
    ctx.lineJoin = "round";
    const m = model();
    m.trazos.forEach((a, i) => {
      const s = m.estilos[i],
        r = s.contorno || a;
      ctx.globalAlpha = s.marca ? 0.45 : 1;
      ctx.strokeStyle = ctx.fillStyle = "rgb(" + s.rgb.join(",") + ")";
      ctx.lineWidth = s.ancho / 10800;
      ctx.beginPath();
      ctx.moveTo((r[0] * w) / 10000, (r[1] * h) / 10000);
      if (r.length === 2) ctx.lineTo((r[0] * w) / 10000 + 0.1, (r[1] * h) / 10000);
      for (let k = 2; k < r.length; k += 2) ctx.lineTo((r[k] * w) / 10000, (r[k + 1] * h) / 10000);
      if (s.contorno) {
        ctx.closePath();
        ctx.fill();
      } else ctx.stroke();
    });
    ctx.globalAlpha = 1;
  }
  function sendCommand(d) {
    if (window.Editor && typeof window.Editor.RunMacro === "function")
      return window.Editor.RunMacro(updateDocument, d);
    return new Promise((ok, no) => {
      if (!window.Asc || !Asc.plugin || typeof Asc.plugin.callCommand !== "function") {
        no(new Error("The editor API is missing."));
        return;
      }
      Asc.scope.tinta = d;
      Asc.plugin.callCommand(updateDocument, false, true, ok);
    });
  }
  async function runCommand(d) {
    let timeoutId;
    try {
      return await Promise.race([
        sendCommand(d),
        new Promise((_, no) => {
          timeoutId = setTimeout(
            () => no(new Error("The editor did not respond. Save your DOCX before restarting.")),
            12000,
          );
        }),
      ]);
    } finally {
      clearTimeout(timeoutId);
    }
  }
  async function pushChanges() {
    timer = null;
    if (!ready || !pendingChanges || saving || failed || busy) return;
    saving = true;
    pendingChanges = false;
    updateControls();
    const d = { id: drawingId, existe: exists, borrar: strokes.length === 0 && exists, ...model() };
    try {
      const r = await runCommand(d);
      if (r !== "ok" && r !== "vacio")
        throw new Error(typeof r === "string" ? r : "The editor did not confirm the change.");
      exists = r === "ok";
      setStatus(
        exists
          ? d.trazos.length + (d.trazos.length === 1 ? " stroke" : " strokes") + " in the document"
          : "Drawing removed.",
      );
    } catch (e) {
      saveDraft();
      failed = true;
      pendingChanges = false;
      currentStroke = null;
      eraser = null;
      clearTimeout(shapeTimer);
      setStatus(e.message || String(e), true);
    } finally {
      saving = false;
      updateControls();
      if (pendingChanges && !failed) schedule(45);
    }
  }
  let frameId = null;
  function schedule(ms = 115) {
    if (failed) return;
    pendingChanges = true;
    if (!canvas.hidden && frameId === null) {
      const frame = window.requestAnimationFrame?.bind(window) || ((f) => setTimeout(f, 12));
      frameId = frame(() => {
        frameId = null;
        render();
      });
    }
    updateControls();
    if (!timer && !saving) timer = setTimeout(pushChanges, ms);
    if (!draftTimer) draftTimer = setTimeout(saveDraft, 400);
  }
  function remember() {
    // Finished strokes are immutable. A shallow copy is enough.
    history.push(strokes.slice());
    if (history.length > 250) history.shift();
  }
  function nearSegment(x, y, a, b, c, d, r) {
    const dx = c - a,
      dy = d - b,
      l = dx * dx + dy * dy;
    const t = l ? Math.min(1, Math.max(0, ((x - a) * dx + (y - b) * dy) / l)) : 0;
    return (a + t * dx - x) ** 2 + (b + t * dy - y) ** 2 <= r * r;
  }
  // Check each segment against the eraser path, including
  // isolated dots and intersections between sparse samples.
  function intersects(line, a, b, c, d, sx, sy, r) {
    let x = line[0] * sx,
      y = line[1] * sy;
    if (nearSegment(x, y, a, b, c, d, r)) return true;
    for (let i = 2; i < line.length; i += 2) {
      const u = line[i] * sx,
        v = line[i + 1] * sy;
      if (
        Math.max(x, u) + r >= Math.min(a, c) &&
        Math.min(x, u) - r <= Math.max(a, c) &&
        Math.max(y, v) + r >= Math.min(b, d) &&
        Math.min(y, v) - r <= Math.max(b, d)
      ) {
        if (
          nearSegment(u, v, a, b, c, d, r) ||
          nearSegment(a, b, x, y, u, v, r) ||
          nearSegment(c, d, x, y, u, v, r)
        )
          return true;
        const det = (c - a) * (v - y) - (d - b) * (u - x);
        if (det) {
          const t = ((x - a) * (v - y) - (y - b) * (u - x)) / det;
          const h = ((x - a) * (d - b) - (y - b) * (c - a)) / det;
          if (t >= 0 && t <= 1 && h >= 0 && h <= 1) return true;
        }
      }
      x = u;
      y = v;
    }
    return false;
  }
  function erase(x, y) {
    if (currentStroke) finishStroke();
    const sx = canvas.width / 10000,
      sy = canvas.height / 10000;
    const c = x * sx,
      d = y * sy,
      r = 8 + Number($("ancho").value) / 10800;
    if (!eraser) {
      eraser = { x: c, y: d, cambio: false };
      updateControls();
    }
    const remainingStrokes = strokes.filter(
      (l) =>
        !intersects(
          l.tinta.figura?.puntos || M.suave(l, l.tinta.suave),
          eraser.x,
          eraser.y,
          c,
          d,
          sx,
          sy,
          l.tinta.marca ? 15 : r,
        ),
    );
    eraser.x = c;
    eraser.y = d;
    if (remainingStrokes.length !== strokes.length) {
      if (!eraser.cambio) remember();
      eraser.cambio = true;
      strokes = remainingStrokes;
      schedule();
    }
    $("enlace").textContent = "Eraser active · removes entire strokes";
  }
  function finishStroke() {
    clearTimeout(shapeTimer);
    shapeTimer = null;
    last = null;
    toolSwitch = null;
    if (eraser) {
      const edited = eraser.cambio;
      eraser = null;
      updateControls();
      $("enlace").textContent = "USB ready. Write in a basic notebook.";
      if (!edited) return;
    } else if (!currentStroke) return;
    currentStroke = null;
    clearTimeout(timer);
    timer = null;
    saveDraft();
    schedule(5);
  }
  function style(highlight) {
    return {
      ancho: +$("ancho").value,
      color: $("color").value,
      suave: +$("suave").value,
      marca: options.marcador || highlight,
      fuerza: options.presion,
    };
  }
  function scheduleShape(x, y) {
    if (!options.formas || currentStroke.tinta.marca) return;
    if (last && Math.hypot((x - last.x) * canvas.width, (y - last.y) * canvas.height) < 35000) return;
    last = { x, y };
    clearTimeout(shapeTimer);
    currentStroke.tinta.figura = null;
    const line = currentStroke;
    shapeTimer = setTimeout(() => {
      if (currentStroke !== line || !options.formas) return;
      const f = M.reconocer(line, canvas.width, canvas.height);
      if (f) {
        line.tinta.figura = f;
        setStatus(f.nombre + " · lift the pen to confirm");
        schedule(10);
      }
    }, 550);
  }
  function addPoint(x, y, fromUSB, isEraser = false, pressure = 0.5, highlight = false) {
    if (!ready || failed || busy || !Number.isFinite(x) || !Number.isFinite(y)) return;
    if (fromUSB) for (let i = 0; i < turns; i++) [x, y] = [1 - y, x];
    const normalize = (u) => Math.round(65 + 9870 * Math.max(0, Math.min(1, u)));
    x = normalize(x);
    y = normalize(y);
    pressure = Number.isFinite(pressure) ? Math.min(1, Math.max(0, pressure)) : 0.5;
    if (isEraser) {
      toolSwitch = null;
      return erase(x, y);
    }
    if (eraser) finishStroke();
    if (currentStroke && currentStroke.lateral !== highlight) {
      // Changing tools while stationary must not create a stray dot.
      const previous = currentStroke;
      finishStroke();
      toolSwitch = [previous[previous.length - 2], previous[previous.length - 1]];
    }
    if (toolSwitch && Math.hypot(x - toolSwitch[0], y - toolSwitch[1]) < 10) return;
    if (!currentStroke) {
      remaining = 20000 - strokes.reduce((n, a) => n + a.length, 0);
      if (strokes.length >= 250 || remaining < 2) {
        setStatus("Finish this drawing to start the next one.", true);
        return;
      }
      remember();
      currentStroke = M.trazo([], style(highlight));
      currentStroke.lateral = highlight;
      strokes.push(currentStroke);
      if (toolSwitch && remaining >= 4) {
        currentStroke.push(...toolSwitch);
        currentStroke.tinta.p.push(pressure);
      }
      toolSwitch = null;
      if (highlight) $("enlace").textContent = "Side button · highlighter on";
      else if (fromUSB) $("enlace").textContent = "USB ready · writing";
    }
    const n = currentStroke.length;
    if (n && Math.hypot(x - currentStroke[n - 2], y - currentStroke[n - 1]) < 10) return;
    if (n >= remaining) {
      finishStroke();
      setStatus("10,000 points reached. Click Finish and continue.", true);
      return;
    }
    currentStroke.push(x, y);
    currentStroke.tinta.p.push(pressure);
    scheduleShape(x, y);
    schedule();
  }
  function local(e) {
    const r = canvas.getBoundingClientRect();
    addPoint(
      (e.clientX - r.left) / r.width,
      (e.clientY - r.top) / r.height,
      false,
      false,
      e.pressure || 0.5,
    );
  }
  canvas.onpointerdown = (e) => {
    if (e.button !== 0 || !ready || source || mouse || failed || busy) return;
    e.preventDefault();
    canvas.setPointerCapture(e.pointerId);
    mouse = true;
    local(e);
  };
  canvas.onpointermove = (e) => {
    if (mouse) local(e);
  };
  canvas.onpointerup =
    canvas.onpointercancel =
    canvas.onlostpointercapture =
      () => {
        if (mouse) {
          mouse = false;
          finishStroke();
        }
      };
  $("demo").onclick = () => {
    for (const a of sampleInk()) {
      remember();
      strokes.push(M.trazo(a, style(false)));
    }
    setStatus("Inserting test drawing…");
    saveDraft();
    schedule(1);
  };
  $("quitar").onclick = () => {
    if (!currentStroke && !eraser && !saving && history.length) {
      strokes = history.pop();
      saveDraft();
      schedule(1);
    }
  };
  $("nuevo").onclick = () => {
    disconnect();
    resetDrawing(true);
    setStatus("Select another paragraph for your next drawing.");
  };
  async function continueDrawing(kind) {
    if (busy || saving || currentStroke || eraser || !exists || pendingChanges || failed) return;
    let texto = $("resultado").value.trim();
    if (kind && !texto) return;
    if (kind === "formula") texto = texto.replace(/^\$+|\$+$/g, "").trim();
    busy = true;
    updateControls();
    try {
      const r = await runCommand({
        accion: kind ? "insertar" : "seguir",
        id: drawingId,
        modo: $("modo").value,
        tipo: kind,
        texto,
      });
      if (r !== "listo") throw new Error(typeof r === "string" ? r : "Could not switch paragraphs.");
      if (!kind) {
        resetDrawing(true);
        setStatus("Ready for the next drawing.");
      } else showMessage("Inserted below the drawing. The original ink remains.");
    } catch (e) {
      setStatus(e.message || "The editor did not confirm the insertion.", true);
    } finally {
      busy = false;
      updateControls();
    }
  }
  $("seguir").onclick = () => continueDrawing("");
  $("insertarTexto").onclick = () => continueDrawing("texto");
  $("insertarFormula").onclick = () => continueDrawing("formula");
  $("resultado").oninput = updateControls;
  $("giro").onclick = () => {
    if (strokes.length || history.length) return;
    turns = (turns + 1) % 4;
    orient();
    savePreferences();
    render();
  };
  for (const [id, values] of Object.entries(menus)) {
    values.forEach(
      (v, i) =>
        ($(id + i).onclick = () => {
          if ($(id).value === v && !(id === "color" && options.marcador)) return;
          $(id).value = v;
          if (id === "color") options.marcador = false;
          renderButtons();
          savePreferences();
          if (id === "modo" && strokes.length) {
            saveDraft();
            schedule(5);
          }
        }),
    );
  }
  for (const id of Object.keys(options)) {
    $(id).onclick = () => {
      options[id] = !options[id];
      if (id === "compacto") $("ajustes").open = !options.compacto;
      renderButtons();
      savePreferences();
      render();
    };
  }
  $("suave").oninput = () => {
    renderButtons();
    savePreferences();
  };
  $("descartar").onclick = () => {
    if (!candidate) return;
    withStorage((db) => db.removeItem(candidate.k));
    listDrafts();
  };
  $("recuperar").onclick = () => {
    if (!candidate || strokes.length || busy || saving || currentStroke || eraser) return;
    try {
      const { obj, k } = candidate;
      const lines = M.restaurar(obj);
      turns = obj.giros;
      $("modo").value = obj.modo;
      orient();
      history = [];
      for (const line of lines) {
        remember();
        strokes.push(line);
      }
      withStorage((db) => {
        db.setItem(draftPrefix + drawingId, JSON.stringify(M.serializar(strokes, turns, obj.modo)));
        db.removeItem(k);
      });
      listDrafts();
      schedule(1);
    } catch (e) {
      setStatus(e.message, true);
    }
  };
  async function exportOrRead(kind) {
    if (!strokes.length || reading || currentStroke || eraser) return;
    if (!claveLocal) {
      showMessage("Use the Fedora installer for export and recognition.", true);
      return;
    }
    const isRecognition = kind === "texto" || kind === "formula",
      id = drawingId;
    const controller = new AbortController();
    const timeoutHandle = setTimeout(() => controller.abort(), isRecognition ? 120000 : 16000);
    reading = true;
    updateControls();
    showMessage(isRecognition ? "Reading with the local model…" : "Saving on this computer…");
    try {
      const response = await fetch("http://127.0.0.1:38471/" + kind, {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-TintaKobo": claveLocal },
        body: JSON.stringify(model()),
        signal: controller.signal,
        credentials: "omit",
        redirect: "error",
        cache: "no-store",
      });
      const r = await response.json();
      if (!response.ok || r.error) throw new Error(r.error || "The receiver rejected the drawing.");
      if (isRecognition) {
        if (drawingId !== id) return;
        $("resultado").value = r.texto;
        showMessage("Review the result before inserting it. The drawing will be kept.");
      } else showMessage("Saved to " + r.ruta);
    } catch (e) {
      if (id === drawingId)
        showMessage(
          e.name === "TypeError"
            ? "Cannot reach the local receiver. Check the Kopendraw service."
            : e.message,
          true,
        );
    } finally {
      clearTimeout(timeoutHandle);
      reading = false;
      updateControls();
    }
  }
  for (const id of ["png", "svg", "texto", "formula"]) $(id).onclick = () => exportOrRead(id);
  function disconnect(msg = "Disconnected.") {
    if (source) {
      source.close();
      source = null;
      finishStroke();
    }
    $("conectar").textContent = "Connect";
    $("pin").disabled = false;
    $("enlace").className = "";
    $("enlace").textContent = msg;
  }
  $("conectar").onclick = () => {
    if (source) {
      disconnect();
      return;
    }
    const pin = claveLocal || $("pin").value.trim();
    if (!claveLocal && !/^\d{8}$/.test(pin)) {
      $("enlace").textContent = "Enter the eight-digit code.";
      return;
    }
    if (!ready || failed || mouse || busy) return;
    $("pin").disabled = true;
    $("conectar").textContent = "Pause";
    $("enlace").textContent = "Connecting to the local receiver…";
    const stream = (source = new EventSource("http://127.0.0.1:38471/lapiz/" + pin));
    stream.onopen = () => {
      if (stream === source) {
        $("enlace").className = "ok";
        $("enlace").textContent = "Receiver connected.";
      }
    };
    stream.onmessage = (e) => {
      if (stream !== source) return;
      try {
        const d = JSON.parse(e.data);
        if (d.estado) {
          $("enlace").textContent = d.estado;
          return;
        }
        if (d.fin) {
          disconnect(d.fin);
          return;
        }
        if (d.up) {
          finishStroke();
          return;
        }
        if (d.goma) {
          addPoint(d.goma[0], d.goma[1], true, true);
          return;
        }
        if (d.p) addPoint(d.p[0], d.p[1], true, false, d.presion, d.marcar === true);
      } catch (_) {
        disconnect("Invalid pen data.");
      }
    };
    stream.onerror = () => {
      if (stream !== source) return;
      finishStroke();
      if (claveLocal && stream.readyState !== 2) {
        $("enlace").textContent = "Waiting for the receiver. Check the Kopendraw service.";
        $("enlace").className = "";
      } else disconnect("Cannot connect. Check the receiver and close other connected panels.");
    };
  };
  function closePanel() {
    disconnect();
    if (strokes.length) saveDraft();
  }
  window.addEventListener("pagehide", closePanel);
  if (!window.Asc || !window.Asc.plugin) {
    setStatus("Open Kopendraw from the Plugins tab in ONLYOFFICE.", true);
    return;
  }
  window.Asc.plugin.init = function () {
    if (ready) return;
    if (claveLocal) {
      $("pin").hidden = true;
      $("enlace").textContent = "Click Connect in the selected document.";
    }
    ready = true;
    loadSettings();
    resetDrawing();
    setStatus("Ready to draw.");
  };
  window.Asc.plugin.button = () => {
    closePanel();
    window.Asc.plugin.executeCommand("close", "");
  };
})();
