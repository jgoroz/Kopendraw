/* The editor runs this macro in isolation. Only target this session’s drawing. */
function updateDocument(data) {
  var d = data || Asc.scope.tinta;
  var doc = Api.GetDocument();
  if (!doc || !Api.CreateCustomGeometry || !doc.GetDrawingsByName)
    return "This feature requires ONLYOFFICE 9.3 or later.";
  var found = doc.GetDrawingsByName([d.id]);
  var shape = null;
  if (found && found.length) {
    if (found.length !== 1 || found[0].GetName() !== d.id)
      return "Multiple drawings share this identifier.";
    shape = found[0];
  }
  if (d.accion === "seguir" || d.accion === "insertar") {
    if (!shape) return "Could not find the active drawing.";
    var anchor = shape.GetParentParagraph();
    if (!anchor || !anchor.InsertParagraph) return "Select a regular paragraph to continue.";
    var nextParagraph = Api.CreateParagraph();
    if (d.accion === "insertar" && d.tipo === "texto") nextParagraph.AddText(d.texto);
    if (d.modo === "pagina") nextParagraph.SetPageBreakBefore(true);
    var finishDrawing = anchor.InsertParagraph(nextParagraph, "after", true);
    if (!finishDrawing) return "Could not create the next paragraph.";
    if (!finishDrawing.GetRange().MoveCursorToPos(0))
      return "Paragraph created. Place the cursor there.";
    if (d.accion === "insertar" && d.tipo === "formula") {
      if (!doc.AddMathEquation || doc.AddMathEquation(d.texto, "latex") === false)
        return "Could not insert the equation. Check your LaTeX.";
    }
    return "listo";
  }
  if (!shape && d.existe) return "The drawing was removed. Finish this drawing to start another.";
  if (!d.trazos.length) {
    if (shape && d.borrar && shape.Delete() === false) return "Could not remove the drawing.";
    return "vacio";
  }
  // ONLYOFFICE measures section dimensions in twips
  // and shape dimensions and offsets in EMUs.
  var paragraph =
    shape && shape.GetParentParagraph ? shape.GetParentParagraph() : doc.GetCurrentParagraph();
  if (!paragraph) return "Place the cursor in a regular paragraph.";
  var sec = paragraph.GetSection && paragraph.GetSection();
  if (!sec && doc.GetFinalSection) sec = doc.GetFinalSection();
  var fullPage = d.modo === "pagina";
  var pw = sec ? sec.GetPageWidth() * 635 : 7560000;
  var ph = sec ? sec.GetPageHeight() * 635 : 10692000;
  var aw = pw,
    ah = ph;
  if (!fullPage) {
    aw -= sec ? (sec.GetPageMarginLeft() + sec.GetPageMarginRight()) * 635 : 1800000;
    ah -= sec ? (sec.GetPageMarginTop() + sec.GetPageMarginBottom()) * 635 : 1440000;
    ah -= 360000; // reserve a line for the paragraph
  }
  if (!(aw > 0 && ah > 0)) return "Check the section margins.";
  var ux = d.horizontal ? 4 : 3,
    uy = d.horizontal ? 3 : 4;
  var scale = Math.floor(Math.min(aw / ux, ah / uy));
  var baseX = ux * scale,
    baseY = uy * scale;
  var width = baseX,
    height = baseY,
    leftEdge = 0,
    topEdge = 0;
  function px(x) {
    return Math.round((x * baseX) / 10000);
  }
  function py(y) {
    return Math.round((y * baseY) / 10000);
  }
  if (!fullPage) {
    // Preserve scale as the ink bounds change.
    var rightEdge = 0,
      ab = 0,
      pad = 36000 + Math.ceil(d.ancho / 2);
    leftEdge = baseX;
    topEdge = baseY;
    for (var t = 0; t < d.trazos.length; t++) {
      var pts = d.trazos[t];
      for (var k2 = 0; k2 < pts.length; k2 += 2) {
        var xx = px(pts[k2]),
          yy = py(pts[k2 + 1]);
        leftEdge = Math.min(leftEdge, xx);
        topEdge = Math.min(topEdge, yy);
        rightEdge = Math.max(rightEdge, xx);
        ab = Math.max(ab, yy);
      }
    }
    leftEdge -= pad;
    topEdge -= pad;
    width = rightEdge + pad - leftEdge;
    height = ab + pad - topEdge;
  }
  // Combine consecutive strokes with the same style in a single layer.
  // Each OOXML geometry has a single outline and fill.
  var layers = [],
    layer = null;
  function makeFill(e) {
    var f = Api.CreateSolidFill(Api.RGB(e.rgb[0], e.rgb[1], e.rgb[2]));
    if (e.marca) f.SetTransparent(0.55);
    return f;
  }
  for (var i = 0; i < d.trazos.length; i++) {
    var style = d.estilos ? d.estilos[i] : d;
    var filled = !!style.contorno;
    var strokes = filled ? style.contorno : d.trazos[i];
    if (strokes.length < 2) continue;
    var key =
      style.rgb.join(",") + "/" + style.ancho + "/" + (style.marca ? 1 : 0) + "/" + (filled ? 1 : 0);
    if (!layer || layer.clave !== key) {
      var tinta = makeFill(style);
      layer = {
        clave: key,
        geo: Api.CreateCustomGeometry(),
        borde: filled ? Api.CreateStroke(0, Api.CreateNoFill()) : Api.CreateStroke(style.ancho, tinta),
        relleno: filled ? tinta : Api.CreateNoFill(),
        poligono: filled,
      };
      layers.push(layer);
    }
    var path = layer.geo.AddPath();
    path.SetWidth(width);
    path.SetHeight(height);
    path.SetStroke(!filled);
    path.SetFill(filled ? "norm" : "none");
    var x = px(strokes[0]) - leftEdge;
    var y = py(strokes[1]) - topEdge;
    path.MoveTo(x, y);
    if (strokes.length === 2) path.LineTo(x + (x < width - 4000 ? 4000 : -4000), y + 2000);
    for (var j = 2; j < strokes.length; j += 2) {
      path.LineTo(px(strokes[j]) - leftEdge, py(strokes[j + 1]) - topEdge);
    }
    if (filled) path.Close();
  }
  if (!layers.length) return "vacio";
  // For a single layer, update the geometry in place to preserve the anchor.
  if (shape && shape.SetGeometry && layers.length === 1) {
    if (shape.SetGeometry(layers[0].geo) === false) return "Could not update the drawing.";
    shape.SetLine(layers[0].borde);
    if (shape.SetFill) shape.SetFill(layers[0].relleno);
    if (shape.SetSize) shape.SetSize(width, height);
  } else {
    var parts = [];
    for (var c = 0; c < layers.length; c++) {
      var nivel = layers[c];
      var item = Api.CreateShape("rect", width, height, nivel.relleno, nivel.borde);
      if (item.SetGeometry(nivel.geo) === false) return "The editor could not apply the geometry.";
      if (layers.length > 1) {
        item.SetWrappingStyle("inFront");
        item.SetHorPosition("page", 0);
        item.SetVerPosition("page", 0);
      }
      parts.push(item);
    }
    var group = parts.length === 1 ? parts[0] : Api.CreateGroup(parts);
    if (!group) return "The editor could not group the strokes.";
    if (!shape) group.SetName(d.id);
    if (!paragraph.AddDrawing(group)) return "Could not insert the drawing.";
    if (shape && shape.Delete() === false) {
      group.Delete();
      return "The previous drawing is protected.";
    }
    shape = group;
    shape.SetName(d.id);
  }
  if (fullPage) {
    if (!shape.SetWrappingStyle("inFront")) return "Could not anchor the drawing to the page.";
    shape.SetHorPosition("page", Math.round((pw - width) / 2));
    shape.SetVerPosition("page", Math.round((ph - height) / 2));
  } else if (shape.SetWrappingStyle) shape.SetWrappingStyle("inline");
  return "ok";
}

function sampleInk() {
  var wave = [];
  for (var i = 0; i <= 120; i++) {
    var t = i / 120;
    wave.push(Math.round(1000 + 8000 * t), Math.round(4380 - 1300 * Math.sin(4 * Math.PI * t)));
  }
  return [wave, [1000, 7330, 9000, 6380]];
}
if (typeof module !== "undefined")
  module.exports = { tintaDocumento: updateDocument, ejemploTinta: sampleInk };
