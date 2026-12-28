/* Exercise the static Pages demo without a display or network. */
"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const path = require("node:path");
const site = path.resolve(__dirname, "../docs");
const html = fs.readFileSync(path.join(site, "index.html"), "utf8");

class Element {
  events = {};
  children = [];
  attrs = {};
  addEventListener(name, fn) {
    this.events[name] = fn;
  }
  setAttribute(name, value) {
    this.attrs[name] = value;
  }
  appendChild(child) {
    child.parent = this;
    this.children.push(child);
  }
  get childElementCount() {
    return this.children.length;
  }
  get firstElementChild() {
    return this.children[0];
  }
  get lastElementChild() {
    return this.children.at(-1);
  }
  remove() {
    this.parent.children = this.parent.children.filter((x) => x !== this);
  }
  replaceChildren() {
    this.children = [];
  }
  click() {
    this.events.click();
  }
  setPointerCapture() {}
  createSVGPoint() {
    return {
      matrixTransform() {
        return this;
      },
    };
  }
  getScreenCTM() {
    return { inverse() {} };
  }
}
const fields = Object.fromEntries(
  [...html.matchAll(/\bid="([^"]+)"/g)].map((m) => [m[1], new Element()]),
);
const pens = [...html.matchAll(/data-ink="([^"]+)"/g)].map((m) =>
  Object.assign(new Element(), { dataset: { ink: m[1] } }),
);
assert.deepEqual(
  pens.map((p) => p.dataset.ink),
  ["blue", "green", "yellow"],
);
for (const [, name] of html.matchAll(/(?:src|href)="([^"]+)"/g)) {
  if (name.startsWith("#")) assert.ok(fields[name.slice(1)], name);
  else if (name.startsWith("https:"))
    assert.ok(name.startsWith("https://github.com/jgoroz/Kopendraw"), name);
  else assert.ok(fs.existsSync(path.join(site, name)), name);
}
const document = {
  querySelectorAll(selector) {
    assert.equal(selector, "[data-ink]");
    return pens;
  },
  getElementById(id) {
    assert.ok(fields[id], id);
    return fields[id];
  },
  createElementNS(ns, type) {
    assert.equal(type, "path");
    return new Element();
  },
};
vm.runInNewContext(fs.readFileSync(path.join(site, "sketch.js"), "utf8"), { document });
const { sketch, marks, clear, reset, undo, sample } = fields;
const point = { pointerId: 1, isPrimary: true, button: 0, clientX: 21, clientY: 45 };
const stroke = () => {
  sketch.events.pointerdown(point);
  sketch.events.pointermove({ ...point, clientX: 72 });
  sketch.events.pointerup(point);
};
stroke();
assert.match(marks.lastElementChild.attrs.d, /72\.0 45\.0/);
pens[2].click();
stroke();
assert.equal(marks.lastElementChild.attrs.opacity, ".48");
undo.click();
assert.equal(marks.childElementCount, 1);
clear.click();
assert.equal(sample.attrs.visibility, "hidden");
assert.equal(marks.childElementCount, 0);
for (let i = 0; i < 251; i++) stroke();
assert.equal(marks.childElementCount, 250);
reset.click();
assert.equal(sample.attrs.visibility, "visible");
assert.ok(undo.disabled);
assert.equal(pens[0].attrs["aria-pressed"], "true");
console.log("Site OK · links, pen input, highlighter, undo, clear, reset and stroke limit");
