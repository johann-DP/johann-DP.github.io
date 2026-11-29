"use strict";
const {test} = require("node:test");
const assert = require("node:assert/strict");
const api = require("../assets/js/demo2-crack-analysis.js");

// Minimal DOM double: verifies interception/routing, not visual rendering.
function fixture() {
  const registry = new Map(), calls = [], listeners = [], errors = [];
  class Element {
    constructor(tag) {
      this.tagName = tag; this.style = {}; this.attributes = {}; this.dataset = {};
      this.children = []; this.parts = {}; this.controls = {}; this.hidden = false;
      this.classList = {add: value => {this.addedClass = value;}};
    }
    set id(value) { this._id = value; registry.set(value, this); }
    get id() { return this._id; }
    setAttribute(key, value) { this.attributes[key] = value; }
    removeAttribute(key) { delete this.attributes[key]; }
    appendChild(child) { this.children.push(child); }
    insertAdjacentElement(where, element) { this.sibling = element; }
    getBoundingClientRect() { return {width: 375}; }
    addEventListener(name, callback) { listeners.push({element: this, name, callback}); }
    set innerHTML(value) {
      this.html = value;
      if (!value.includes("data-control=\"model\"")) return;
      for (const part of ["plot", "stats", "method", "legend", "error", "palierdetails", "paliers"]) this.parts[part] = new Element("div");
      for (const [key, initial] of [["model", "robust_plateaus"], ["complexity", "medium"], ["period", "all"]]) {
        this.controls[key] = new Element("select"); this.controls[key].value = initial;
      }
    }
    get innerHTML() { return this.html; }
    querySelector(selector) {
      const part = /data-part="([a-z]+)"/.exec(selector);
      if (part) return this.parts[part[1]];
      const control = /data-control="([a-z]+)"/.exec(selector);
      if (control) return this.controls[control[1]];
      throw new Error("Unexpected selector " + selector);
    }
    querySelectorAll(selector) { assert.equal(selector, "select"); return Object.values(this.controls); }
  }
  const root = new Element("div"); root.id = "d2-recent-historical-format-v1";
  const target = new Element("div"); target.id = api.TARGET;
  target.setAttribute("aria-label", "Retired content must not remain accessible");
  target.setAttribute("role", "img");
  const document = {head: new Element("head"), createElement: tag => new Element(tag), getElementById: id => registry.get(id)};
  const window = {document, innerWidth: 375, addEventListener() {}, clearTimeout() {}, setTimeout(callback) { callback(); },
    console: {error: (...items) => errors.push(items)}};
  window.Plotly = Object.fromEntries(["newPlot", "react", "relayout"].map(name => [name, function (...args) {
    calls.push({name, args, receiver: this}); return Promise.resolve(args[0]);
  }]));
  const x = Array.from({length: 24}, (_, i) => new Date(Date.UTC(2026, 0, 1 + i * 7)).toISOString().slice(0, 19));
  const source = {name: "Mesures récentes", mode: "markers", x, y: x.map((_, i) => 30 + (i < 12 ? 0 : .2))};
  return {window, target, root, calls, listeners, errors, source};
}

test("only the named legacy target is intercepted and its accessible content disappears", async () => {
  const f = fixture();
  assert.equal(api.install(f.window), true);
  assert.equal(api.install(f.window), false);
  const retired = {name: "Retired line", x: ["bad"], y: [Infinity]};
  const original = JSON.stringify(f.source);
  await f.window.Plotly.newPlot(f.target, [retired, f.source], {}, {});
  assert.equal(f.target.hidden, true);
  assert.equal(f.target.attributes["aria-hidden"], "true");
  assert.equal(f.target.attributes["aria-label"], undefined);
  assert.equal(f.target.attributes.role, undefined);
  assert.equal(f.calls.length, 1);
  assert.equal(f.calls[0].name, "react");
  assert.equal(f.calls[0].args[0].id, "demo2-crack-analysis-plot");
  assert.equal(f.calls[0].args[1].length, 2);
  assert.equal(JSON.stringify(f.source), original);
  assert.equal(f.root.addedClass, "d2-crack-enhanced");
  await f.window.Plotly.relayout(f.target, {height: 9999});
  assert.equal(f.calls.length, 1);
  const other = {id: "unrelated"}, data = [{x: [1], y: [2]}];
  await f.window.Plotly.newPlot(other, data, {width: 500}, {responsive: false});
  assert.equal(f.calls.length, 2);
  assert.equal(f.calls[1].args[0], other);
  assert.equal(f.calls[1].args[1], data);
  assert.equal(f.calls[1].receiver, f.window.Plotly);
});

test("new source measurements recompute controls, partitions and visible points", async () => {
  const f = fixture(); api.install(f.window);
  await f.window.Plotly.newPlot(f.target, [f.source]);
  const panel = f.target.sibling;
  assert.equal(panel.dataset.sampleCount, "24");
  assert.equal(panel.parts.palierdetails.hidden, false);
  assert.ok(panel.parts.paliers.innerHTML.includes("+0,200 mm"));
  f.source.x.push("2026-06-18T00:00:00"); f.source.y.push(30.5);
  await f.window.Plotly.react(api.TARGET, [f.source]);
  assert.equal(panel.dataset.sampleCount, "25");
  assert.equal(panel.dataset.lastObservation, "2026-06-18T00:00:00");
  const last = f.calls.at(-1);
  assert.equal(last.args[1][1].x.length, 25);
  assert.equal(last.args[1][1].y.at(-1), 30.5);
  panel.controls.model.value = "segment_trends";
  f.listeners.find(listener => listener.element === panel.controls.model).callback();
  assert.equal(panel.dataset.model, "segment_trends");
  assert.equal(panel.parts.palierdetails.hidden, true);
  assert.equal(panel.parts.paliers.innerHTML, "");
});

test("invalid refresh fails closed instead of rendering a retired or stale curve", async () => {
  const f = fixture(); api.install(f.window);
  await f.window.Plotly.newPlot(f.target, [f.source]);
  const panel = f.target.sibling, priorCalls = f.calls.length;
  f.source.y[f.source.y.length - 1] = NaN;
  await f.window.Plotly.react(f.target, [f.source]);
  assert.equal(f.calls.length, priorCalls);
  assert.equal(panel.parts.error.hidden, false);
  assert.equal(panel.parts.plot.hidden, true);
  assert.equal(panel.parts.stats.hidden, true);
  assert.equal(panel.parts.method.hidden, true);
  assert.equal(panel.parts.palierdetails.hidden, true);
  assert.equal(panel.dataset.lastObservation, undefined);
  assert.equal(f.target.hidden, true);
  assert.equal(f.errors.length, 1);
  f.source.y[f.source.y.length - 1] = 30.3;
  await f.window.Plotly.react(f.target, [f.source]);
  assert.equal(panel.parts.error.hidden, true);
  assert.equal(panel.parts.plot.hidden, false);
  assert.equal(panel.parts.stats.hidden, false);
  assert.equal(panel.parts.method.hidden, false);
  assert.equal(panel.parts.palierdetails.hidden, false);
});
