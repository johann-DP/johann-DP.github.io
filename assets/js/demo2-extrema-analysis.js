/* Delivery view over the governed daily-extrema payload; raw detections are unchanged. */
(function (root, factory) {
  "use strict";
  const api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  else { root.Demo2ExtremaAnalysis = api; api.install(root); }
}(typeof window === "object" ? window : globalThis, function () {
  "use strict";
  const VERSION = "circular-extrema-v1";
  const DEFAULT_BANDWIDTH = 30;
  const TARGET = "extrema-hours";
  const COLORS = { minimum: "#2676b9", maximum: "#00867a" };
  const mountedSchedulers = new WeakMap();
  const mod24 = value => { const remainder = value % 24; return remainder < 0 ? remainder + 24 : remainder; };
  function checkedHours(hours) {
    if (!Array.isArray(hours) || !hours.length || hours.some(h => typeof h !== "number" || !Number.isFinite(h) || h < 0 || h >= 24)) {
      throw new Error("Les heures doivent appartenir à [0, 24[ sans valeur manquante.");
    }
    return hours.slice().sort((a, b) => a - b);
  }
  function circularDensity(hours, bandwidthMinutes) {
    const values = checkedHours(hours);
    if (!Number.isFinite(bandwidthMinutes) || bandwidthMinutes <= 0 || bandwidthMinutes > 360) throw new Error("Bande de lissage invalide.");
    const sigma = bandwidthMinutes / 60, images = Math.ceil(8 * sigma / 24) + 1;
    const x = [], y = [], normalization = values.length * sigma * Math.sqrt(2 * Math.PI);
    let modeIndex = 0;
    for (let i = 0; i < 1440; i += 1) {
      const hour = i * (24 / 1440);
      let density = 0;
      for (let image = -images; image <= images; image += 1) {
        let sum = 0;
        for (const value of values) {
          const delta = mod24(hour - value + 12) - 12;
          sum += Math.exp(-0.5 * ((delta + 24 * image) / sigma) ** 2);
        }
        density += sum;
      }
      x.push(hour); y.push(density / normalization);
      if (y[i] > y[modeIndex]) modeIndex = i;
    }
    x.push(24); y.push(y[0]);
    return {x_hours: x, y_density_per_hour: y, y_expected_days_per_bin: y.map(value => value * values.length * 0.5), mode_hours: x[modeIndex]};
  }
  function shortestModeArc(hours, mode, fraction = 0.5) {
    const values = checkedHours(hours);
    if (!Number.isFinite(mode) || mode < 0 || mode >= 24 || !Number.isFinite(fraction) || fraction <= 0 || fraction > 1) throw new Error("Mode ou proportion invalide.");
    const target = Math.ceil(values.length * fraction);
    let best = null;
    for (const start of Array.from(new Set(values.concat(mode))).sort((a, b) => a - b)) {
      const offsets = values.map(value => mod24(value - start)).sort((a, b) => a - b);
      const modeOffset = mod24(mode - start), width = Math.max(offsets[target - 1], modeOffset);
      const candidate = [width, Math.abs(modeOffset - width / 2), start];
      if (!best || candidate[0] < best[0] || (candidate[0] === best[0] && (candidate[1] < best[1] || (candidate[1] === best[1] && candidate[2] < best[2])))) best = candidate;
    }
    const [width, , start] = best, end = mod24(start + width), wraps = width > 0 && end < start;
    const contained = values.filter(value => mod24(value - start) <= width + 1e-10).length;
    return {start_hours: start, end_hours: end, width_hours: width, wraps_midnight: wraps,
      target_fraction: fraction, target_day_count: target, contained_day_count: contained,
      total_day_count: values.length, actual_fraction: contained / values.length,
      contains_mode: mod24(mode - start) <= width + 1e-10, is_confidence_interval: false,
      segments: wraps ? [{start_hours: start, end_hours: 24}, {start_hours: 0, end_hours: end}] : [{start_hours: start, end_hours: end}]};
  }
  function histogram(hours) {
    const values = checkedHours(hours), counts = Array(48).fill(0);
    for (const value of values) counts[Math.floor(value * 2)] += 1;
    return {centers_hours: counts.map((_, i) => i * 0.5 + 0.25), counts,
      edges_hours: Array.from({length: 49}, (_, i) => i * 0.5), included_day_count: values.length};
  }
  function metadataFromSource(source) {
    const prefix = /const\s+PATTERN_METADATA\s*=\s*/.exec(source);
    if (!prefix) throw new Error("Métadonnées des journées absentes.");
    const start = prefix.index + prefix[0].length;
    let depth = 0, quoted = false, escaped = false;
    for (let index = start; index < source.length; index += 1) {
      const character = source[index];
      if (quoted) {
        if (escaped) escaped = false;
        else if (character === "\\") escaped = true;
        else if (character === '"') quoted = false;
      } else if (character === '"') quoted = true;
      else if (character === "{") depth += 1;
      else if (character === "}" && --depth === 0) return JSON.parse(source.slice(start, index + 1));
    }
    throw new Error("Métadonnées des journées illisibles.");
  }
  function payloadDates(item, metadata) {
    // The governed producer emits hours in daily_extrema order and week blocks chronologically.
    const dates = Array.isArray(item.dates) ? item.dates.slice() :
      (metadata.bootstrap && metadata.bootstrap.blocks || []).flatMap(block => block.source_naive_dates || []);
    if (dates.length !== item.hours.length || new Set(dates).size !== dates.length ||
        dates.some((value, i) => typeof value !== "string" || !/^\d{4}-\d\d-\d\d$/.test(value) || (i > 0 && value <= dates[i - 1]))) {
      throw new Error("Les journées et leurs heures ne correspondent pas.");
    }
    return dates;
  }
  function prepare(payload, metadata) {
    const distributions = {};
    for (const kind of ["minimum", "maximum"]) {
      const item = payload[kind]; checkedHours(item.hours);
      const dates = payloadDates(item, metadata);
      distributions[kind] = {hours: item.hours.slice(), dates, histogram: histogram(item.hours), curves: new Map()};
    }
    if (JSON.stringify(distributions.minimum.dates) !== JSON.stringify(distributions.maximum.dates)) throw new Error("Les deux séries ne couvrent pas les mêmes journées.");
    const dates = distributions.minimum.dates;
    return {distributions, day_count: dates.length, date_start: dates[0], date_end: dates[dates.length - 1],
      excluded_day_count: metadata.counts && metadata.counts.daily_extrema_excluded_day_count};
  }
  function curveFor(item, bandwidth) {
    if (!item.curves.has(bandwidth)) {
      const curve = circularDensity(item.hours, bandwidth);
      curve.arc50 = shortestModeArc(item.hours, curve.mode_hours);
      item.curves.set(bandwidth, curve);
    }
    return item.curves.get(bandwidth);
  }
  function hour(value) {
    if (value === 24) return "24 h 00";
    const minutes = Math.round(value * 60) % 1440;
    return `${String(Math.floor(minutes / 60)).padStart(2, "0")} h ${String(minutes % 60).padStart(2, "0")}`;
  }
  function day(value) { return value.split("-").reverse().join("/"); }
  function chartHeight(viewportHeight, viewportWidth) {
    const height = Number.isFinite(viewportHeight) && viewportHeight > 0 ? viewportHeight : 800;
    const mobile = viewportWidth <= 540, tablet = viewportWidth <= 850;
    const lower = mobile ? 360 : tablet ? 420 : 480, upper = mobile ? 520 : tablet ? 650 : 760;
    return Math.round(Math.max(lower, Math.min(upper, height * (tablet ? .62 : .66))));
  }
  function methodText(model, bandwidth) {
    const excluded = Number.isInteger(model.excluded_day_count) ? ` ${model.excluded_day_count} journées ne permettent pas de retenir une paire d’extrema avec la méthode de détection appliquée.` : "";
    return [
      `${model.day_count} journées du ${day(model.date_start)} au ${day(model.date_end)}.${excluded} Aucune journée supplémentaire n’est retirée de cette distribution.`,
      `Les heures de minimum et de maximum sont extraites après lissage local du signal. Les barres comptent les journées par demi-heure. Chaque journée a le même poids.`,
      `La courbe utilise des noyaux gaussiens enroulés sur 24 heures : minuit n’est pas une coupure. Le réglage de ${bandwidth} minutes correspond à leur écart-type ; le pic est recherché à la minute. La courbe est ramenée à l’échelle des barres pour faciliter la comparaison.`,
      `La plage de concentration est le plus court intervalle circulaire contenant le pic et au moins ${Math.ceil(model.day_count / 2)} des ${model.day_count} journées. Elle décrit leur dispersion ; ce n’est pas un intervalle de confiance ni une prévision. Les horaires secondaires restent dans le calcul.`,
      `Les heures de l’horloge du capteur sont conservées sans conversion de fuseau. Cette analyse descriptive ne corrige pas la température et n’attribue pas de cause aux mouvements.`
    ];
  }
  function figure(item, kind, bandwidth, view, points, narrow) {
    const curve = curveFor(item, bandwidth), color = COLORS[kind], arc = curve.arc50;
    const traces = [{type: "bar", x: item.histogram.centers_hours, y: item.histogram.counts, width: 0.44,
      marker: {color: kind === "minimum" ? "rgba(38,118,185,.36)" : "rgba(0,134,122,.36)", line: {width: 0}},
      name: "Journées observées", customdata: item.histogram.centers_hours.map(h => `${hour(h - 0.25)}–${hour(h + 0.25)}`),
      hovertemplate: "%{customdata}<br><b>%{y} journées</b><extra></extra>"},
    {type: "scatter", mode: "lines", x: curve.x_hours, y: curve.y_expected_days_per_bin,
      line: {color, width: 2.5}, name: "Concentration lissée", customdata: curve.x_hours.map(hour),
      hovertemplate: "%{customdata}<br>Densité lissée : %{y:.1f}<br>Échelle équivalente en journées par demi-heure<extra></extra>"}];
    if (points) traces.push({type: "scatter", mode: "markers", x: item.hours, y: item.hours.map(() => 0),
      marker: {symbol: "line-ns", size: 9, color, opacity: 0.5, line: {width: 1, color}}, name: "Une marque par journée",
      customdata: item.hours.map((value, i) => [day(item.dates[i]), hour(value)]),
      hovertemplate: "Journée du %{customdata[0]}<br>Extremum à %{customdata[1]}<extra></extra>"});
    const shapes = view === "none" ? [] : arc.segments.map(segment => ({type: "rect", xref: "x", yref: "paper",
      x0: segment.start_hours, x1: segment.end_hours, y0: 0, y1: 1, fillcolor: color, opacity: 0.1, line: {width: 0}, layer: "below"}));
    shapes.push({type: "line", xref: "x", yref: "paper", x0: curve.mode_hours, x1: curve.mode_hours, y0: 0, y1: 1, line: {color, width: 1.5, dash: "dot"}});
    return {traces, curve, layout: {autosize: true, margin: {l: narrow ? 48 : 55, r: 14, t: 20, b: 72},
      paper_bgcolor: "#fff", plot_bgcolor: "#f5f9fc", hovermode: "closest", showlegend: false,
      font: {family: "Inter,ui-sans-serif,system-ui,sans-serif", size: narrow ? 11 : 12, color: "#415a77"},
      xaxis: {range: [0, 24], tickmode: "array", tickvals: [0, 4, 8, 12, 16, 20, 24],
        ticktext: ["00 h", "04 h", "08 h", "12 h", "16 h", "20 h", "24 h"], title: {text: "Heure enregistrée par le capteur", standoff: 12}, zeroline: false, gridcolor: "#e1eaf2"},
      yaxis: {title: {text: "Nombre de journées", standoff: 8}, rangemode: "tozero", tickformat: "d", gridcolor: "#e1eaf2", zeroline: false}, shapes}};
  }
  const STYLES = `
#demo2-extrema-analysis{color:#415a77;font:15px/1.6 Inter,ui-sans-serif,system-ui,sans-serif;min-width:0}
#demo2-extrema-analysis *{box-sizing:border-box}#demo2-extrema-analysis p{max-width:none}
#demo2-extrema-analysis h1{font-size:clamp(23px,2.6vw,31px);line-height:1.25;color:#213b64;font-weight:650;letter-spacing:-.5px;margin:0}
#demo2-extrema-analysis .d2e-heading{display:flex;align-items:center;justify-content:space-between;gap:14px;flex-wrap:wrap}
#demo2-extrema-analysis .d2e-eyebrow{margin:0 0 6px;color:#3671a5;font-size:11px;font-weight:750;text-transform:uppercase;letter-spacing:.1em}
#demo2-extrema-analysis .d2e-pill{background:#edf6f7;color:#25665f;border-radius:30px;font-size:12px;padding:7px 11px;white-space:nowrap}
#demo2-extrema-analysis .d2e-lead{margin:14px 0 20px}
#demo2-extrema-analysis .d2e-toolbar{display:flex;flex-wrap:wrap;gap:12px;margin:10px 0}
#demo2-extrema-analysis .d2e-toolbar label{flex:1;min-width:240px;display:flex;flex-direction:column;gap:6px;font-size:12px;font-weight:650;color:#213b64}
#demo2-extrema-analysis select{width:100%;min-height:44px;padding:10px 32px 10px 11px;border:1px solid #a9c1d4;border-radius:7px;background:#fff;color:#213b64;font-family:inherit;font-size:13px;line-height:1.4}
#demo2-extrema-analysis .d2e-points{display:flex;gap:7px;align-items:center;margin:12px 0 16px;font-size:13px}#demo2-extrema-analysis input{accent-color:#2676b9;width:16px;height:16px}
#demo2-extrema-analysis :is(input,select,summary):focus-visible{outline:3px solid #84badf;outline-offset:3px}
#demo2-extrema-analysis .d2e-notice{padding:11px 14px;border-left:3px solid #4182b4;background:#edf5fc;border-radius:0 5px 5px 0;font-size:13px;margin:16px 0}
#demo2-extrema-analysis .d2e-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:14px}
#demo2-extrema-analysis .d2e-card{border:1px solid #d7e3ed;border-radius:9px;min-width:0;background:#fff;overflow:hidden}
#demo2-extrema-analysis h2{font-size:16px;color:#213b64;font-weight:650;margin:0;padding:17px 18px 0}
#demo2-extrema-analysis .d2e-stats{padding:8px 18px 0;font-size:12px;line-height:1.6;min-height:56px}#demo2-extrema-analysis .d2e-stats strong{display:block;font-size:15px;color:#213b64}
#demo2-extrema-analysis .d2e-plot{width:100%;height:clamp(480px,66vh,760px);min-width:0}
#demo2-extrema-analysis .d2e-key{display:flex;gap:10px 22px;flex-wrap:wrap;margin:13px 0;font-size:12px}#demo2-extrema-analysis .d2e-key span{display:flex;align-items:center;gap:7px}
#demo2-extrema-analysis .d2e-key i{width:21px;display:inline-block}#demo2-extrema-analysis .d2e-bars{height:11px;background:#89afcb}#demo2-extrema-analysis .d2e-line{border-top:2px solid #2676b9}#demo2-extrema-analysis .d2e-mode{border-top:2px dotted #415a77}
#demo2-extrema-analysis .d2e-reading{display:grid;grid-template-columns:1fr 1fr;gap:26px;margin:20px 0}#demo2-extrema-analysis h3{font-size:15px;color:#213b64;margin:0 0 6px}#demo2-extrema-analysis .d2e-reading p{font-size:13px;margin:0}
#demo2-extrema-analysis details{margin-top:18px;border-top:1px solid #d7e3ed;padding-top:14px;font-size:13px}#demo2-extrema-analysis summary{cursor:pointer;font-weight:600;color:#213b64;padding:4px 0}
#demo2-extrema-analysis .d2e-method p{margin:10px 0}#demo2-extrema-analysis [hidden]{display:none!important}
#demo2-extrema-analysis #d2e-error{padding:12px 14px;border:1px solid #dca6a6;border-radius:6px;background:#fff1f1;color:#8b2929}
@media(max-width:850px){#demo2-extrema-analysis .d2e-grid{grid-template-columns:1fr}#demo2-extrema-analysis .d2e-plot{height:clamp(420px,62vh,650px)}}
@media(max-width:540px){#demo2-extrema-analysis{font-size:13px}#demo2-extrema-analysis .d2e-toolbar label{min-width:100%}#demo2-extrema-analysis .d2e-reading{grid-template-columns:1fr;gap:18px}#demo2-extrema-analysis .d2e-plot{height:clamp(360px,62vh,520px)}#demo2-extrema-analysis .d2e-pill{font-size:11px}}
`;
  const MARKUP = `<div class="d2e-heading"><div><p class="d2e-eyebrow">Capteur du mur côté route</p><h1>À quelles heures surviennent les extrema ?</h1></div><span class="d2e-pill" id="d2e-count"></span></div>
<p class="d2e-lead">Les barres regroupent les heures des minima et des maxima par demi-heure. La courbe fait ressortir leur concentration principale sans supprimer les horaires secondaires.</p>
<div class="d2e-toolbar"><label>Lecture de la distribution<select id="d2e-view"><option value="concentration">Concentration de 50 % des journées</option><option value="none">Distribution seule, sans intervalle</option></select></label><label>Lissage circulaire<select id="d2e-bandwidth"><option value="${DEFAULT_BANDWIDTH}" selected>${DEFAULT_BANDWIDTH} minutes</option><option value="45">45 minutes</option><option value="60">60 minutes</option></select></label></div>
<label class="d2e-points"><input type="checkbox" id="d2e-points"> Montrer chaque journée au pied du graphique</label><p id="d2e-error" role="alert" hidden></p><p class="d2e-notice" id="d2e-explanation"></p>
<div class="d2e-grid"><article class="d2e-card"><h2>Minimum quotidien</h2><div class="d2e-stats" id="d2e-minimum-stats"></div><div class="d2e-plot" id="d2e-minimum-plot" role="img" aria-label="Distribution des heures des minima quotidiens"></div></article><article class="d2e-card"><h2>Maximum quotidien</h2><div class="d2e-stats" id="d2e-maximum-stats"></div><div class="d2e-plot" id="d2e-maximum-plot" role="img" aria-label="Distribution des heures des maxima quotidiens"></div></article></div>
<div class="d2e-key"><span><i class="d2e-bars"></i>Journées observées</span><span><i class="d2e-line"></i>Distribution lissée</span><span><i class="d2e-mode"></i>Pic de concentration</span></div>
<div class="d2e-reading"><article><h3>Une plage descriptive</h3><p>La bande colorée rassemble au moins la moitié des journées autour du pic. Elle décrit leur répartition, pas l’incertitude sur une prévision.</p></article><article><h3>Toutes les heures restent visibles</h3><p>Les horaires éloignés du pic restent dans les barres, les marques individuelles et le calcul. Le passage de 24 h à 0 h est continu dans le lissage.</p></article></div>
<details><summary>Méthode et journées analysées</summary><div class="d2e-method" id="d2e-method"></div></details>`;
  function createRenderScheduler(draw, alert, reportError) {
    let pending = Promise.resolve();
    return function schedule() {
      // Keep the queue fulfilled after an error so a later control event can retry.
      pending = pending.then(draw).then(value => {
        alert.hidden = true; alert.textContent = "";
        return {ok: true, value};
      }, error => {
        alert.hidden = false; alert.textContent = "La figure n’a pas pu être actualisée.";
        reportError(error);
        return {ok: false};
      });
      return pending;
    };
  }
  function mount(window, legacyNode, originalNewPlot, plotly) {
    const document = window.document, main = legacyNode.closest("main");
    if (!main) throw new Error("Conteneur de la figure absent.");
    let root = document.getElementById("demo2-extrema-analysis");
    if (root && mountedSchedulers.has(root)) return mountedSchedulers.get(root)();
    for (const child of Array.from(main.children)) if (child.tagName !== "SCRIPT") {child.hidden = true; child.style.display = "none";}
    const style = document.createElement("style"); style.textContent = STYLES; document.head.appendChild(style);
    root = document.createElement("section"); root.id = "demo2-extrema-analysis"; root.innerHTML = MARKUP; main.insertBefore(root, main.firstChild);
    const $ = id => document.getElementById(id);
    let initialized = false, model = null;
    function draw() {
      // Reading and validating belong to the recoverable rendering queue too.
      // Until a model succeeds, each retry reads the current payload again.
      if (!model) {
        const payloadNode = $("pattern-payload");
        if (!payloadNode) throw new Error("Données des journées absentes.");
        const payload = JSON.parse(payloadNode.textContent);
        const metadataScript = Array.from(document.scripts).find(script => /const\s+PATTERN_METADATA\s*=/.test(script.textContent));
        model = prepare(payload, metadataFromSource(metadataScript ? metadataScript.textContent : ""));
        $("d2e-count").textContent = `${model.day_count} journées analysées`;
      }
      const bandwidth = Number($("d2e-bandwidth").value), view = $("d2e-view").value, points = $("d2e-points").checked;
      $("d2e-explanation").textContent = view === "none" ?
        "Distribution complète, sans bande d’intervalle. La courbe est un résumé lissé ; son pic dépend du réglage de lissage affiché." :
        "La bande colorée est la plus courte plage contenant le pic lissé et au moins la moitié des journées. Elle décrit leur dispersion : ce n’est pas un intervalle de confiance.";
      const jobs = [];
      for (const kind of ["minimum", "maximum"]) {
        const node = $(`d2e-${kind}-plot`), value = figure(model.distributions[kind], kind, bandwidth, view, points, node.clientWidth < 540);
        const height = chartHeight(window.innerHeight, window.innerWidth);
        node.style.height = `${height}px`;
        value.layout.height = height;
        const arc = value.curve.arc50, stats = $(`d2e-${kind}-stats`);
        stats.replaceChildren();
        const strong = document.createElement("strong"); strong.textContent = `Pic de concentration : ${hour(value.curve.mode_hours)}`; stats.appendChild(strong);
        stats.appendChild(document.createTextNode(view === "none" ? `${model.day_count} journées · lissage ${bandwidth} min` :
          `Au moins 50 % des journées : ${hour(arc.start_hours)}–${hour(arc.end_hours)}${arc.wraps_midnight ? " (via minuit)" : ""} · ${arc.contained_day_count}/${model.day_count}`));
        const render = initialized ? plotly.react.bind(plotly) : originalNewPlot.bind(plotly);
        jobs.push(render(node, value.traces, value.layout, {responsive: true, displaylogo: false, scrollZoom: false}));
      }
      $("d2e-method").replaceChildren(...methodText(model, bandwidth).map(text => {const p = document.createElement("p"); p.textContent = text; return p;}));
      return Promise.all(jobs).then(() => {initialized = true; return legacyNode;});
    }
    const queueRender = createRenderScheduler(draw, $("d2e-error"), error => {
      if (!model) $("d2e-error").textContent = "Les données nécessaires à cette figure sont absentes ou incohérentes. Réessayez après leur mise à jour.";
      window.console.error(error);
    });
    function schedule() {
      return queueRender().then(() => legacyNode);
    }
    for (const id of ["d2e-view", "d2e-bandwidth", "d2e-points"]) $(id).addEventListener("change", schedule);
    let timer;
    window.addEventListener("resize", () => {window.clearTimeout(timer); timer = window.setTimeout(schedule, 120);}, {passive: true});
    mountedSchedulers.set(root, schedule);
    return schedule();
  }
  function install(window) {
    const plotly = window.Plotly;
    if (!plotly || plotly.demo2ExtremaAnalysis === VERSION) return;
    const originalNewPlot = plotly.newPlot, originalRelayout = plotly.relayout, originalResize = plotly.Plots.resize;
    const isTarget = target => (typeof target === "string" ? target : target && target.id) === TARGET;
    const legacyNode = () => window.document.getElementById(TARGET);
    plotly.newPlot = function (target) {
      if (!isTarget(target)) return originalNewPlot.apply(this, arguments);
      return mount(window, legacyNode(), originalNewPlot, plotly);
    };
    // Legacy resize observers retain their target, but no obsolete chart or interval is rendered.
    plotly.relayout = function (target) {return isTarget(target) ? Promise.resolve(legacyNode()) : originalRelayout.apply(this, arguments);};
    plotly.Plots.resize = function (target) {return isTarget(target) ? Promise.resolve(legacyNode()) : originalResize.apply(this, arguments);};
    plotly.demo2ExtremaAnalysis = VERSION;
  }
  return {VERSION, DEFAULT_BANDWIDTH, checkedHours, circularDensity, shortestModeArc, histogram, metadataFromSource, prepare, curveFor, hour, chartHeight, methodText, figure, createRenderScheduler, install, MARKUP, STYLES};
}));
