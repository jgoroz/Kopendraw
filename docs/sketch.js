// Standalone sketch pad. This page never connects to the desktop receiver.
"use strict";
(() => {
  const pad = document.getElementById("sketch");
  const sample = document.getElementById("sample");
  const marks = document.getElementById("marks");
  const undo = document.getElementById("undo");
  const pens = [...document.querySelectorAll("[data-ink]")];
  const colors = { blue: "#10447a", green: "#006f55", yellow: "#fcdc4b" };
  let ink = "blue";
  let active = null;
  let points = 0;
  let trace = "";
  for (const pen of pens) {
    pen.addEventListener("click", () => {
      ink = pen.dataset.ink;
      for (const item of pens) item.setAttribute("aria-pressed", String(item === pen));
    });
  }
  function position(event) {
    const point = pad.createSVGPoint();
    point.x = event.clientX;
    point.y = event.clientY;
    const { x, y } = point.matrixTransform(pad.getScreenCTM().inverse());
    return x.toFixed(1) + " " + y.toFixed(1);
  }
  function stop(event) {
    if (active && active.id === event.pointerId) active = null;
  }
  pad.addEventListener("pointerdown", (event) => {
    if (event.button !== 0 || !event.isPrimary || active) return;
    pad.setPointerCapture(event.pointerId);
    const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
    path.setAttribute("stroke", colors[ink]);
    path.setAttribute("stroke-width", ink === "yellow" ? "21" : "4");
    if (ink === "yellow") path.setAttribute("opacity", ".48");
    trace = "M" + position(event) + "l.02 0";
    path.setAttribute("d", trace);
    marks.appendChild(path);
    if (marks.childElementCount > 250) marks.firstElementChild.remove();
    active = { id: event.pointerId, path };
    points = 1;
    undo.disabled = false;
  });
  pad.addEventListener("pointermove", (event) => {
    if (!active || active.id !== event.pointerId || points >= 3500) return;
    trace += "L" + position(event);
    points++;
    active.path.setAttribute("d", trace);
  });
  for (const type of ["pointerup", "pointercancel", "lostpointercapture"])
    pad.addEventListener(type, stop);
  undo.addEventListener("click", () => {
    active = null;
    marks.lastElementChild?.remove();
    undo.disabled = !marks.childElementCount;
  });
  function reset(showSample) {
    active = null;
    marks.replaceChildren();
    sample.setAttribute("visibility", showSample ? "visible" : "hidden");
    undo.disabled = true;
    if (showSample) pens[0].click();
  }
  document.getElementById("clear").addEventListener("click", () => reset(false));
  document.getElementById("reset").addEventListener("click", () => reset(true));
})();
