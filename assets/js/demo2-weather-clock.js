/* Display-only projection. The source clock and scientific calculations are not certified here. */
(function (root, factory) {
  "use strict";
  const api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  else { root.Demo2WeatherClock = api; api.install(root); }
}(typeof window === "object" ? window : globalThis, function () {
  "use strict";
  const VERSION = "source-offset-to-paris-v1";
  const TARGETS = new Set([
    "weather-legacy-temperature-review", "weather-legacy-minmax-review",
    "weather-legacy-humidity-review", "weather-legacy-light-uv-review",
    "weather-legacy-precipitation-review", "weather-legacy-wind-speed-review"
  ]);
  const WEEKLY = new Set(["weather-legacy-precipitation-review", "weather-legacy-wind-speed-review"]);
  const SOURCE_DATE = /^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,3})?\+08:?00$/;
  const NAIVE_DATE = /^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,3})?$/;
  const CIVIL_DATE = /^\d{4}-\d\d-\d\d$/;
  const cache = new Map();
  const formatter = new Intl.DateTimeFormat("fr-FR", {
    timeZone: "Europe/Paris", year: "numeric", month: "2-digit", day: "2-digit",
    hour: "2-digit", minute: "2-digit", second: "2-digit", hourCycle: "h23", timeZoneName: "shortOffset"
  });
  const dayFormatter = new Intl.DateTimeFormat("fr-FR", {
    timeZone: "Europe/Paris", year: "numeric", month: "2-digit", day: "2-digit"
  });
  const monthFormatter = new Intl.DateTimeFormat("fr-FR", {
    timeZone: "Europe/Paris", year: "numeric", month: "short"
  });
  function parisParts(epoch) {
    return Object.fromEntries(formatter.formatToParts(epoch).map(part => [part.type, part.value]));
  }
  function parisLabel(epoch) {
    const p = parisParts(epoch);
    return `${p.day}/${p.month}/${p.year} ${p.hour}:${p.minute}:${p.second} (${p.timeZoneName})`;
  }
  function sourcePoint(value, allowWeeklyNaive) {
    if (typeof value !== "string" ||
        !(SOURCE_DATE.test(value) || (allowWeeklyNaive && NAIVE_DATE.test(value)))) {
      throw new Error("Horodatage météo non reconnu : conversion d’affichage refusée.");
    }
    if (!cache.has(value)) {
      const epoch = Date.parse(NAIVE_DATE.test(value) ? value + "+08:00" : value);
      if (!Number.isFinite(epoch) || new Date(epoch + 8 * 3600000).toISOString().slice(0, 19) !== value.slice(0, 19)) {
        throw new Error("Horodatage météo invalide.");
      }
      cache.set(value, { epoch, label: parisLabel(epoch) });
    }
    return cache.get(value);
  }
  // Calendar annotations have only a date, not a measured time. Anchor to Paris midnight.
  function parisMidnight(value) {
    if (!CIVIL_DATE.test(value)) throw new Error("Repère calendaire non reconnu.");
    const [year, month, day] = value.split("-").map(Number);
    const nominal = Date.UTC(year, month - 1, day);
    if (new Date(nominal).toISOString().slice(0, 10) !== value) throw new Error("Repère calendaire invalide.");
    let epoch = nominal;
    for (let i = 0; i < 3; i += 1) {
      const p = parisParts(epoch);
      const offset = Date.UTC(+p.year, +p.month - 1, +p.day, +p.hour, +p.minute, +p.second) - epoch;
      epoch = nominal - offset;
    }
    return epoch;
  }
  function isProjected(value) {
    return value && value.meta && value.meta.demo2WeatherClock === VERSION;
  }
  function projectTrace(trace, weekly) {
    if (!Array.isArray(trace.x)) return trace;
    if (isProjected(trace)) return trace;
    if (trace.customdata !== undefined) throw new Error("Métadonnées météo existantes : conversion refusée.");
    const points = trace.x.map(value => value === null ? null : sourcePoint(value, weekly));
    const weeklyReference = weekly && trace.x.some(value => typeof value === "string" && NAIVE_DATE.test(value)) &&
      trace.x.every(value => value === null || NAIVE_DATE.test(value));
    const originLabel = weeklyReference ? "Repère hebdomadaire (calendrier UTC+8 de l’export)" : "Horodatage export";
    return Object.assign({}, trace, {
      x: points.map(point => point === null ? null : point.epoch),
      customdata: points.map((point, i) => [trace.x[i], point === null ? "" : point.label]),
      meta: Object.assign({}, trace.meta, { demo2WeatherClock: VERSION }),
      hovertemplate: "%{customdata[1]} — Europe/Paris<br>Valeur : %{y}<br>" + originLabel + " : %{customdata[0]}<extra>%{fullData.name}</extra>"
    });
  }
  function bounds(data) {
    let low = Infinity, high = -Infinity;
    for (const trace of data) for (const x of trace.x || []) {
      if (typeof x === "number" && Number.isFinite(x)) { low = Math.min(low, x); high = Math.max(high, x); }
    }
    return Number.isFinite(low) ? [low, high === low ? high + 1000 : high] : null;
  }
  function ticks(range, width) {
    if (!range || !range.every(Number.isFinite)) return { tickvals: [], ticktext: [] };
    const low = Math.min(...range), high = Math.max(...range), span = high - low;
    const count = width && width < 600 ? 4 : 7;
    const values = [];
    if (span >= 90 * 86400000) {
      const p = parisParts(low);
      const months = Math.max(1, Math.ceil(span / (30.4375 * 86400000 * count)));
      const step = [1, 2, 3, 6, 12, 24, 60, 120].find(n => n >= months) || months;
      let index = Math.floor((+p.year * 12 + +p.month - 1) / step) * step;
      for (let i = 0; i < count + 3; i += 1, index += step) {
        const year = Math.floor(index / 12), month = index % 12 + 1;
        const epoch = parisMidnight(`${year}-${String(month).padStart(2, "0")}-01`);
        if (epoch > high) break;
        if (epoch >= low) values.push(epoch);
      }
    } else {
      const steps = [1, 10, 100, 1000, 5000, 15000, 30000, 60000, 300000, 900000,
        1800000, 3600000, 7200000, 10800000, 21600000, 43200000, 86400000,
        172800000, 604800000, 1209600000, 2592000000];
      const step = steps.find(n => n >= span / count) || 2592000000;
      const first = Math.ceil(low / step) * step;
      for (let i = 0; i <= count + 1; i += 1) {
        const epoch = first + i * step;
        if (epoch > high) break;
        values.push(epoch);
      }
    }
    return { tickvals: values, ticktext: values.map(epoch => {
      if (span >= 90 * 86400000) return monthFormatter.format(epoch);
      if (span >= 3 * 86400000) return dayFormatter.format(epoch);
      const p = parisParts(epoch);
      return `${p.day}/${p.month}<br>${p.hour}:${p.minute}${span < 60000 ? ":" + p.second : ""} ${p.timeZoneName}`;
    }) };
  }
  function projectLayout(layout, data, width) {
    const result = JSON.parse(JSON.stringify(layout || {}));
    const already = isProjected(layout);
    const extent = bounds(data);
    const axes = new Set(Object.keys(result).filter(key => /^xaxis\d*$/.test(key)));
    for (const trace of data) if (Array.isArray(trace.x)) axes.add((trace.xaxis || "x").replace(/^x/, "xaxis"));
    for (const key of axes) {
      const axis = result[key] || (result[key] = {});
      if (axis.range && !already) axis.range = axis.range.map(value => sourcePoint(value, false).epoch);
      axis.type = "linear";
      for (const property of ["dtick", "tick0", "tickformat", "tickformatstops", "hoverformat", "calendar", "rangebreaks", "rangeselector", "rangeslider"]) delete axis[property];
      axis.tickmode = "array";
      Object.assign(axis, ticks(axis.range || extent, width));
      // The array labels are Paris civil time; numeric coordinates remain continuous UTC.
      if (axis.title && typeof axis.title === "object") axis.title.text = "Date — Europe/Paris";
      else if (axis.title) axis.title = { text: "Date — Europe/Paris" };
    }
    if (!already) {
      for (const shape of result.shapes || []) {
        if (shape.xref === "paper" || / domain$/.test(shape.xref || "")) continue;
        for (const key of ["x0", "x1"]) if (typeof shape[key] === "string") shape[key] = sourcePoint(shape[key], false).epoch;
      }
      for (const annotation of result.annotations || []) {
        if (annotation.xref === "paper" || / domain$/.test(annotation.xref || "")) continue;
        if (typeof annotation.x === "string") {
          if (CIVIL_DATE.test(annotation.x)) {
            annotation.x = parisMidnight(annotation.x);
            annotation.hovertext = (annotation.hovertext ? annotation.hovertext + "<br>" : "") +
              "Repère calendaire : début du jour Europe/Paris (heure de l’événement non renseignée).";
          } else annotation.x = sourcePoint(annotation.x, false).epoch;
        }
      }
    }
    result.meta = Object.assign({}, result.meta, { demo2WeatherClock: VERSION });
    return result;
  }
  function project(id, data, layout, width) {
    if (!TARGETS.has(id)) return { data, layout };
    const projected = data.map(trace => projectTrace(trace, WEEKLY.has(id)));
    return { data: projected, layout: projectLayout(layout, projected, width) };
  }
  function showNote(document, plot) {
    if (!document || !plot.insertAdjacentElement) return;
    const id = plot.id + "-paris-clock-note";
    let note = document.getElementById(id);
    if (!note) {
      note = document.createElement("p"); note.id = id;
      note.className = "weather-clock-note"; note.setAttribute("role", "note");
      note.style.cssText = "margin:8px 12px 12px;max-width:none;font:13px/1.5 system-ui,sans-serif;color:#405c70;";
      plot.insertAdjacentElement("beforebegin", note);
    }
    // Weekly label positions can extend beyond the last observation: use only aware source rows.
    let latest = -Infinity;
    for (const trace of plot.data || []) for (const row of trace.customdata || []) {
      if (typeof row[0] === "string" && SOURCE_DATE.test(row[0])) latest = Math.max(latest, sourcePoint(row[0], false).epoch);
    }
    note.textContent = "Heures Europe/Paris calculées depuis le décalage UTC+8 de l’export. Valeurs et calculs inchangés." +
      (Number.isFinite(latest) ? ` Dernière mesure : ${parisLabel(latest)}.` : "") +
      (WEEKLY.has(plot.id) ? " Les moyennes hebdomadaires conservent le calendrier de l’export." : "");
  }
  function install(window) {
    const plotly = window.Plotly;
    if (!plotly || plotly.demo2WeatherClock === VERSION) return;
    const listeners = new WeakSet();
    function afterPlot(plot) {
      showNote(window.document, plot);
      if (!listeners.has(plot) && typeof plot.on === "function") {
        listeners.add(plot);
        plot.on("plotly_relayout", function (event) {
          // Our own tick-only relayout never re-enters this branch.
          if (!event || !Object.keys(event).some(key => /^xaxis\d*\.(range(?:\[\d\])?|autorange)$/.test(key))) return;
          const update = {};
          for (const key of Object.keys(plot._fullLayout || {})) {
            if (!/^xaxis\d*$/.test(key)) continue;
            const axis = plot._fullLayout[key];
            const value = ticks(axis.range, plot.clientWidth);
            update[key + ".tickvals"] = value.tickvals;
            update[key + ".ticktext"] = value.ticktext;
          }
          if (Object.keys(update).length) plotly.relayout(plot, update);
        });
      }
      return plot;
    }
    for (const method of ["newPlot", "react"]) {
      const original = plotly[method];
      plotly[method] = function (target, data, layout, config) {
        const node = typeof target === "string" ? window.document.getElementById(target) : target;
        const id = typeof target === "string" ? target : target.id;
        if (!TARGETS.has(id)) return original.apply(this, arguments);
        const value = project(id, data, layout, node && node.clientWidth);
        return original.call(this, target, value.data, value.layout, config).then(afterPlot);
      };
    }
    plotly.demo2WeatherClock = VERSION;
  }
  return { VERSION, TARGETS, sourcePoint, parisLabel, parisMidnight, ticks, project, install };
}));
