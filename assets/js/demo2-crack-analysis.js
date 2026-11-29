/* Descriptive, input-bound comparisons. No excluded observation and no forecast. */
(function (root, factory) {
  "use strict";
  const api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  else { root.Demo2CrackAnalysis = api; api.install(root); }
}(typeof window === "object" ? window : globalThis, function () {
  "use strict";
  const VERSION = "descriptive-segments-v1";
  const TARGET = "d2-recent-historical-format-v1-plot";
  const ROOT = "d2-recent-historical-format-v1";
  const MIN_OBSERVATIONS = 6, MIN_DURATION_DAYS = 35, PRECISION_FLOOR_MM = 0.01;
  const VARIANTS = {
    low: {label: "Moins de segments", l1_factor: 6, l2_factor: 12},
    medium: {label: "Complexité intermédiaire", l1_factor: 3, l2_factor: 6},
    high: {label: "Plus de segments", l1_factor: 1.5, l2_factor: 3}
  };
  const DEFINITIONS = {
    robust_plateaus: {
      label: "Paliers calculés — ajustement robuste",
      description: "Niveaux constants estimés par la médiane dans chaque segment. Les frontières minimisent la somme des écarts absolus, avec une pénalité pour limiter le nombre de segments. Toutes les mesures participent au calcul.",
      cost_unit: "mm", penalty_formula: "facteur × échelle robuste × ln(nombre de mesures)"
    },
    segment_trends: {
      label: "Tendances linéaires par segments",
      description: "Droites locales ajustées sur les dates réelles, avec des pentes libres de monter ou descendre. Le calcul minimise les écarts au carré, avec une pénalité de complexité. Les raccords peuvent présenter des sauts : ce n’est pas un lissage continu.",
      cost_unit: "mm²", penalty_formula: "facteur × échelle robuste² × ln(nombre de mesures)"
    }
  };
  function sum(values) { return values.reduce((total, value) => total + value, 0); }
  function median(values) {
    if (!values.length) throw new Error("Une série non vide est nécessaire.");
    const sorted = values.slice().sort((a, b) => a - b), middle = Math.floor(sorted.length / 2);
    return sorted.length % 2 ? sorted[middle] : (sorted[middle - 1] + sorted[middle]) / 2;
  }
  function civilDay(value) {
    // UTC setters are a timezone-independent arithmetic surrogate for civil labels.
    // The labels are never converted to a timezone or replaced on the graph.
    if (typeof value !== "string") throw new Error("Date de mesure invalide.");
    const match = /^(\d{4})-(\d\d)-(\d\d)(?:T(\d\d):(\d\d):(\d\d)(?:\.(\d{1,6}))?)?$/.exec(value);
    if (!match) throw new Error("Date de mesure invalide.");
    const [, year, month, day, hour = "00", minute = "00", second = "00", fraction = "0"] = match;
    const stamp = new Date(0);
    stamp.setUTCFullYear(+year, +month - 1, +day);
    stamp.setUTCHours(+hour, +minute, +second, 0);
    if (stamp.getUTCFullYear() !== +year || stamp.getUTCMonth() !== +month - 1 ||
        stamp.getUTCDate() !== +day || stamp.getUTCHours() !== +hour ||
        stamp.getUTCMinutes() !== +minute || stamp.getUTCSeconds() !== +second) {
      throw new Error("Date de mesure invalide.");
    }
    return stamp.getTime() / 86400000 + Number("0." + fraction) / 86400;
  }
  function validate(measurements) {
    if (!measurements || !Array.isArray(measurements.x) || !Array.isArray(measurements.y) ||
        measurements.x.length !== measurements.y.length || measurements.x.length < 2 ||
        !measurements.y.every(value => typeof value === "number" && Number.isFinite(value))) {
      throw new Error("Série de mesures invalide.");
    }
    const dates = measurements.x.map(civilDay);
    if (dates.some((value, index) => index && value <= dates[index - 1])) {
      throw new Error("Les dates des mesures doivent être distinctes et ordonnées.");
    }
    return dates.map(value => value - dates[0]);
  }
  function sourceMeasurements(data) {
    if (!Array.isArray(data)) throw new Error("Données de mesure absentes.");
    const matches = data.filter(trace => trace && trace.name === "Mesures récentes");
    if (matches.length !== 1 || matches[0].mode !== "markers") {
      throw new Error("Série de mesures absente ou ambiguë.");
    }
    const result = {x: matches[0].x.slice(), y: matches[0].y.slice()};
    validate(result);
    return result;
  }
  function noiseScale(values) {
    const differences = values.slice(1).map((value, index) => value - values[index]);
    const center = median(differences);
    return Math.max(PRECISION_FLOOR_MM, 1.4826 * median(differences.map(value => Math.abs(value - center))) / Math.sqrt(2));
  }
  function candidateSegments(times, values, kind) {
    if (!Object.hasOwn(DEFINITIONS, kind)) throw new Error("Modèle inconnu.");
    const costs = Array.from({length: values.length}, () => new Map());
    for (let start = 0; start < values.length; start += 1) {
      for (let end = start + MIN_OBSERVATIONS; end <= values.length; end += 1) {
        if (times[end - 1] - times[start] < MIN_DURATION_DAYS) continue;
        const observed = values.slice(start, end);
        let cost, level, slope = 0;
        if (kind === "robust_plateaus") {
          level = median(observed);
          cost = sum(observed.map(value => Math.abs(value - level)));
        } else {
          const elapsed = times.slice(start, end).map(value => value - times[start]);
          const meanTime = sum(elapsed) / elapsed.length, meanValue = sum(observed) / observed.length;
          const centered = elapsed.map(value => value - meanTime);
          slope = sum(centered.map((value, index) => value * (observed[index] - meanValue))) / sum(centered.map(value => value * value));
          level = meanValue - slope * meanTime;
          cost = sum(observed.map((value, index) => (value - level - slope * elapsed[index]) ** 2));
        }
        costs[start].set(end, {cost, level, slope});
      }
    }
    return costs;
  }
  function partition(n, candidates, penalty) {
    if (!Number.isFinite(penalty) || penalty <= 0) throw new Error("Pénalité invalide.");
    const scores = Array(n + 1).fill(Infinity), counts = Array(n + 1).fill(n + 1);
    const previous = Array(n + 1).fill(-1);
    scores[0] = -penalty; counts[0] = 0;
    for (let end = 1; end <= n; end += 1) {
      for (let start = 0; start < end; start += 1) {
        const fit = candidates[start].get(end);
        if (!fit || !Number.isFinite(scores[start])) continue;
        const score = scores[start] + fit.cost + penalty, count = counts[start] + 1;
        if (score < scores[end] - 1e-12 || (Math.abs(score - scores[end]) <= 1e-12 && count < counts[end])) {
          scores[end] = score; counts[end] = count; previous[end] = start;
        }
      }
    }
    if (previous[n] < 0) throw new Error("Pas assez de mesures pour construire des segments de six mesures sur trente-cinq jours.");
    const spans = [];
    for (let end = n; end > 0;) { const start = previous[end]; spans.push([start, end]); end = start; }
    return {spans: spans.reverse(), score: scores[n]};
  }
  function describeVariant(measurements, times, candidates, penalty, label) {
    const values = measurements.y, result = partition(values.length, candidates, penalty);
    const fitted = Array(values.length), segments = [], boundaries = [];
    for (const [start, end] of result.spans) {
      const {level, slope} = candidates[start].get(end);
      for (let index = start; index < end; index += 1) fitted[index] = level + slope * (times[index] - times[start]);
      segments.push({
        x: [measurements.x[start], measurements.x[end - 1]], y: [fitted[start], fitted[end - 1]],
        start_index: start, end_index_exclusive: end, observations: end - start,
        duration_days: times[end - 1] - times[start], slope_mm_per_week: slope * 7
      });
      if (start) boundaries.push({after: measurements.x[start - 1], before_or_on: measurements.x[start]});
    }
    const errors = fitted.map((value, index) => value - values[index]);
    return {label, segments, boundary_brackets: boundaries, metrics: {
      segments: segments.length, retained_observations: values.length, excluded_observations: 0,
      mae_mm: sum(errors.map(Math.abs)) / values.length,
      rmse_mm: Math.sqrt(sum(errors.map(value => value ** 2)) / values.length),
      fit_cost: sum(result.spans.map(([start, end]) => candidates[start].get(end).cost)),
      penalized_cost: result.score, penalty_per_extra_segment: penalty,
      evaluation: "DESCRIPTIVE_IN_SAMPLE_ONLY"
    }};
  }
  function analyze(measurements) {
    const times = validate(measurements), values = measurements.y, sigma = noiseScale(values), models = {};
    for (const [kind, definition] of Object.entries(DEFINITIONS)) {
      const candidates = candidateSegments(times, values, kind), variants = {};
      for (const [key, settings] of Object.entries(VARIANTS)) {
        const penalty = kind === "robust_plateaus" ? settings.l1_factor * sigma * Math.log(values.length)
          : settings.l2_factor * sigma ** 2 * Math.log(values.length);
        variants[key] = describeVariant(measurements, times, candidates, penalty, settings.label);
      }
      models[kind] = Object.assign({}, definition, {variants});
    }
    return {version: VERSION, measurements: {x: measurements.x.slice(), y: values.slice()}, models,
      parameters: {min_observations_per_segment: MIN_OBSERVATIONS, min_observed_duration_days: MIN_DURATION_DAYS,
        robust_noise_scale_mm: sigma, noise_scale_formula: "max(0,01 mm ; 1,4826 × MAD(différences) / √2)"},
      source: {sample_count: values.length, first_observation: measurements.x[0], last_observation: measurements.x.at(-1)}};
  }
  const number = (value, digits = 3) => value.toLocaleString("fr-FR", {minimumFractionDigits: digits, maximumFractionDigits: digits});
  const frenchDate = value => value.slice(0, 10).split("-").reverse().join("/");
  function escape(text) { return String(text).replace(/[&<>"']/g, ch => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[ch])); }
  const durationLabel = days => `${number(days, Number.isInteger(days) ? 0 : 1)} jours`;
  const signedMM = value => `${Math.abs(value) < 0.0005 ? "" : value > 0 ? "+" : "−"}${number(Math.abs(value))} mm`;
  const middleDate = (first, last) => new Date((civilDay(first) + civilDay(last)) * 43200000).toISOString().slice(0, 19);
  function plateauReadings(variant) {
    return variant.segments.map((segment, index) => {
      const previous = variant.segments[index - 1], jump = previous ? segment.y[0] - previous.y[1] : null;
      const dates = `${frenchDate(segment.x[0])}–${frenchDate(segment.x[1])}`;
      return {id: `P${index + 1}`, dates, duration_days: segment.duration_days, jump_mm: jump,
        duration_text: durationLabel(segment.duration_days), jump_text: jump === null ? "Premier palier" : signedMM(jump),
        hover: `Palier P${index + 1} · ${segment.observations} mesures<br>${dates}<br>Durée observée : ${durationLabel(segment.duration_days)}<br>Entre la première et la dernière mesure du palier.<br>Niveau médian : ${number(segment.y[0])} mm` +
          (previous ? `<br>Saut depuis P${index} : ${signedMM(jump)}<br>Niveau suivant − niveau précédent.<br>Séparation entre le ${frenchDate(previous.x[1])} et le ${frenchDate(segment.x[0])} ; date physique inconnue.` : "")};
    });
  }
  function plateauAnnotations(variant, start, last, mobile) {
    const readings = plateauReadings(variant), annotations = [];
    const common = {xref: "x", yref: "y", bgcolor: "rgba(255,255,255,.94)", borderpad: 2,
      font: {size: mobile ? 10 : 11, color: "#006c63"}, captureevents: true};
    variant.segments.forEach((segment, index) => {
      if (start && segment.x[1] < start) return;
      const reading = readings[index], visibleStart = start && segment.x[0] < start ? start : segment.x[0];
      annotations.push({...common, name: `duration-${reading.id}`, x: middleDate(visibleStart, segment.x[1]), y: segment.y[0],
        text: `${number(segment.duration_days, Number.isInteger(segment.duration_days) ? 0 : 1)} j`,
        hovertext: reading.hover, showarrow: false, yshift: 15, yanchor: "bottom"});
      const previous = variant.segments[index - 1];
      if (!previous) return;
      const boundary = middleDate(previous.x[1], segment.x[0]);
      if ((start && boundary < start) || boundary > last) return;
      annotations.push({...common, name: `jump-P${index}-${reading.id}`, x: boundary, y: (previous.y[1] + segment.y[0]) / 2,
        text: reading.jump_text, hovertext: reading.hover, showarrow: true, arrowhead: 2, arrowsize: .7, arrowwidth: 1,
        arrowcolor: "#65798d", ax: 0, ay: 28, font: {size: mobile ? 9 : 11, color: "#6b4a19"}, yanchor: "top"});
    });
    return annotations;
  }
  function plateauTableHTML(variant) {
    return `<p>La durée va de la première à la dernière mesure de chaque palier ; ce n’est pas la durée physique certaine d’un état du mur. Le saut est la différence entre deux niveaux calculés : + indique une hausse, − un repli.</p><table><thead><tr><th scope="col">Palier et période observée</th><th scope="col">Durée</th><th scope="col">Saut depuis le précédent</th></tr></thead><tbody>${plateauReadings(variant).map((reading, index) =>
      `<tr><th scope="row">${reading.id} · ${number(variant.segments[index].y[0])} mm<span class="palier-dates">${reading.dates}</span></th><td>${reading.duration_text}</td><td>${reading.jump_text}</td></tr>`).join("")}</tbody></table>`;
  }
  function periodStart(last, period) {
    if (period === "all") return null;
    if (period === "year") return last.slice(0, 4) + "-01-01";
    if (period === "recent") {
      const index = Number(last.slice(0, 4)) * 12 + Number(last.slice(5, 7)) - 1 - 17;
      return `${Math.floor(index / 12)}-${String(index % 12 + 1).padStart(2, "0")}-01`;
    }
    throw new Error("Période inconnue.");
  }
  function figureSpec(analysis, options = {}) {
    const modelId = options.model || "robust_plateaus", complexity = options.complexity || "medium";
    const model = analysis.models[modelId], variant = model && model.variants[complexity];
    if (!variant) throw new Error("Comparaison inconnue.");
    const mobile = (options.width || 1000) < 600, x = [], y = [], customdata = [];
    const readings = modelId === "robust_plateaus" ? plateauReadings(variant) : null;
    for (const [index, segment] of variant.segments.entries()) {
      const label = readings ? readings[index].hover : `${segment.observations} mesures · ${frenchDate(segment.x[0])}–${frenchDate(segment.x[1])}<br>Durée observée : ${durationLabel(segment.duration_days)}`;
      x.push(...segment.x, null); y.push(...segment.y, null); customdata.push(label, label, null);
    }
    const data = [{x, y, customdata, type: "scatter", mode: "lines", connectgaps: false,
      line: {color: "#00867a", width: 3}, name: model.label,
      hovertemplate: "%{customdata}<br>Ajustement : %{y:.3f} mm<extra></extra>"},
    {x: analysis.measurements.x.slice(), y: analysis.measurements.y.slice(), type: "scatter", mode: "markers",
      marker: {color: "#213b64", size: mobile ? 5 : 6, opacity: 0.85, line: {color: "#fff", width: 0.6}},
      customdata: analysis.measurements.x.map(frenchDate), name: "Mesures",
      hovertemplate: "Mesure du %{customdata}<br><b>%{y:.3f} mm</b><extra></extra>"}];
    const last = analysis.source.last_observation, start = periodStart(last, options.period || "all");
    const layout = {autosize: true, showlegend: false, hovermode: "closest",
      margin: {l: mobile ? 57 : 74, r: mobile ? 12 : 25, t: 26, b: mobile ? 54 : 62},
      paper_bgcolor: "#fff", plot_bgcolor: "#f4f8fc", separators: ", ",
      font: {family: "Inter,system-ui,sans-serif", color: "#213b64", size: mobile ? 10 : 12},
      hoverlabel: {bgcolor: "#fff", font: {size: 12, color: "#213b64"}, namelength: -1},
      xaxis: {type: "date", tickformat: "%m/%Y", nticks: mobile ? 5 : 9, gridcolor: "#fff", title: {text: "Date de mesure", standoff: 14}},
      yaxis: {title: {text: "Ouverture (mm)", standoff: mobile ? 8 : 14}, gridcolor: "#fff", zerolinecolor: "#bacbdd", automargin: true, tickformat: ".2f"},
      uirevision: `${VERSION}:${modelId}:${complexity}:${options.period || "all"}:${analysis.source.sample_count}:${last}`};
    layout.annotations = readings ? plateauAnnotations(variant, start, last, mobile) : [];
    // These visual links span the observation gap, not a known physical jump date.
    // They are separate shapes so neither the fit nor the measured series changes.
    layout.shapes = readings ? variant.segments.slice(1).map((segment, index) => ({
      type: "line", xref: "x", yref: "y", layer: "below",
      x0: variant.segments[index].x[1], y0: variant.segments[index].y[1],
      x1: segment.x[0], y1: segment.y[0],
      line: {color: "#00867a", width: 2, dash: "dot"}
    })) : [];
    if (start) {
      layout.xaxis.range = [start, last];
      const selected = analysis.measurements.y.filter((_, index) => analysis.measurements.x[index] >= start);
      // Include the model at both ends of every visible segment. Clipping a
      // model line at the viewport is not interpolation of source measurements.
      for (const segment of variant.segments) {
        if (segment.x[1] < start) continue;
        const first = segment.x[0] < start ? start : segment.x[0];
        const duration = civilDay(segment.x[1]) - civilDay(segment.x[0]);
        const ratio = (civilDay(first) - civilDay(segment.x[0])) / duration;
        selected.push(segment.y[0] + ratio * (segment.y[1] - segment.y[0]), segment.y[1]);
      }
      const low = Math.min(...selected), high = Math.max(...selected), padding = Math.max(0.035, (high - low) * 0.12);
      layout.yaxis.range = [low - padding, high + padding];
    }
    return {data, layout, config: {responsive: true, displaylogo: false, scrollZoom: false,
      modeBarButtonsToRemove: ["lasso2d", "select2d", "autoScale2d"],
      toImageButtonOptions: {format: "png", scale: 2, filename: "datapredict-fissure"}}};
  }
  const STYLE = `
#${ROOT}.d2-crack-enhanced{background:#f3f7fb;color:#415a77;padding:24px 0}
#${ROOT}.d2-crack-enhanced .d2-production-wrap{width:calc(100% - clamp(24px,4vw,80px));max-width:1520px}
.d2-crack-panel{box-sizing:border-box;min-width:0;width:100%;background:#fff;border:1px solid #d7e3ed;border-radius:13px;padding:clamp(14px,2.2vw,30px);font:15px/1.65 Inter,ui-sans-serif,system-ui,-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;color:#415a77}
.d2-crack-panel *{box-sizing:border-box}.d2-crack-panel h1,.d2-crack-panel h2,.d2-crack-panel h3{color:#213b64;margin:0;font-weight:650;line-height:1.3}.d2-crack-panel h1{font-size:clamp(21px,2.1vw,28px);letter-spacing:-.45px}.d2-crack-panel h2{font-size:16px;margin-bottom:8px}.d2-crack-panel p{max-width:none;margin:12px 0;line-height:1.65}.d2-crack-panel .eyebrow{color:#3671a5;text-transform:uppercase;letter-spacing:.105em;font-size:11px;font-weight:750;margin:0 0 7px}.d2-crack-panel .toolbar{display:flex;flex-wrap:wrap;align-items:flex-end;gap:12px;margin:18px 0}.d2-crack-panel .toolbar label{display:flex;flex-direction:column;gap:6px;flex:1;min-width:190px;font-size:12px;font-weight:650;color:#213b64}.d2-crack-panel select{font:500 13px/1.4 inherit;border:1px solid #a9c1d4;background:#fff;color:#213b64;border-radius:7px;padding:10px 30px 10px 11px;min-height:43px;width:100%;max-width:100%}.d2-crack-panel select:focus-visible,.d2-crack-panel summary:focus-visible{outline:3px solid #84badf;outline-offset:3px}.d2-crack-panel .stats{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px;margin:16px 0}.d2-crack-panel .stat{border:1px solid #e0e9f1;background:#f5f9fc;padding:12px 14px;border-radius:8px;min-width:0}.d2-crack-panel .stat strong{display:block;color:#213b64;font-size:20px;line-height:1.25;font-weight:650}.d2-crack-panel .stat span{display:block;font-size:12px;margin-top:5px;line-height:1.45}.d2-crack-panel .plot-card{border:1px solid #d7e3ed;border-radius:9px;min-width:0;background:#fff;overflow:hidden}.d2-crack-panel .plot{width:100%;min-width:0;height:500px}.d2-crack-panel .plot-key{display:flex;gap:8px 20px;flex-wrap:wrap;padding:13px 16px 0;font-size:12px;color:#213b64}.d2-crack-panel .plot-key span{display:flex;align-items:center;gap:6px}.d2-crack-panel .plot-key i{display:inline-block;width:22px;border-top:2px solid}.d2-crack-panel .caption{font-size:13px;color:#647890}.d2-crack-panel .reading{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:28px;padding:15px 0 6px}.d2-crack-panel .reading p{font-size:14px;margin:0}.d2-crack-panel details{margin-top:18px;border-top:1px solid #d7e3ed;padding-top:14px}.d2-crack-panel summary{cursor:pointer;color:#213b64;font-size:13px;font-weight:600;line-height:1.5;padding:4px 0}.d2-crack-panel .detail-content{font-size:13px;overflow-wrap:anywhere}.d2-crack-panel table{border-collapse:collapse;width:100%;margin:12px 0;font-size:12px}.d2-crack-panel th,.d2-crack-panel td{text-align:left;padding:9px;border-bottom:1px solid #d7e3ed;vertical-align:top}.d2-crack-panel th{background:#f4f8fb}.d2-crack-panel [role=alert]{background:#fff0f0;color:#8c2c2c;padding:16px;border:1px solid #e7b5b5}.d2-crack-panel [hidden]{display:none!important}
@media(min-width:1450px){.d2-crack-panel .plot{height:550px}}
.d2-crack-panel select{font-family:inherit;font-size:13px;font-weight:500;line-height:1.4}
.d2-crack-panel .palier-details{margin:14px 0;padding:0;border:0}.d2-crack-panel .palier-details p{font-size:12px;margin:8px 0}.d2-crack-panel .palier-details table{table-layout:fixed;font-variant-numeric:tabular-nums}.d2-crack-panel .palier-details th:first-child{width:43%}.d2-crack-panel .palier-details th,.d2-crack-panel .palier-details td{overflow-wrap:anywhere}.d2-crack-panel .palier-dates{display:block;font-size:11px;font-weight:400;color:#647890;margin-top:3px}
@media(max-width:850px){.d2-crack-panel .plot{height:430px}.d2-crack-panel .reading{gap:18px}}
@media(max-width:540px){.d2-crack-panel{font-size:13px}.d2-crack-panel .toolbar label{min-width:100%}.d2-crack-panel .stats{gap:5px}.d2-crack-panel .stat{padding:8px}.d2-crack-panel .stat strong{font-size:16px}.d2-crack-panel .stat span{font-size:10px}.d2-crack-panel .plot{height:390px}.d2-crack-panel .reading{grid-template-columns:1fr;gap:18px}.d2-crack-panel .reading p{font-size:13px}.d2-crack-panel table{font-size:11px}.d2-crack-panel th,.d2-crack-panel td{padding:6px}}
`;
  const MARKUP = `
<p class="eyebrow">Fissure récente · mesures manuelles</p><h1>Évolution de la fissure : paliers et tendances</h1>
<p>Toutes les mesures restent visibles. Comparez deux façons de décrire l’évolution : des niveaux successifs ou des tendances locales.</p>
<div class="toolbar"><label>Représentation<select data-control="model"><option value="robust_plateaus">Paliers automatiques robustes</option><option value="segment_trends">Tendances linéaires par segments</option></select></label><label>Nombre de découpages<select data-control="complexity"><option value="low">Moins de segments</option><option value="medium" selected>Intermédiaire</option><option value="high">Plus de segments</option></select></label><label>Période affichée<select data-control="period"><option value="all">Tout l’historique</option><option value="recent">Les 18 derniers mois</option><option value="year">Année de la dernière mesure</option></select></label></div>
<div class="stats" data-part="stats" aria-live="polite"></div><div class="plot-card"><div class="plot-key"><span><i style="border-color:#213b64"></i>Mesures</span><span><i style="border-color:#00867a"></i><span data-part="legend">Paliers calculés</span></span></div><div class="plot" data-part="plot" role="img" aria-label="Mesures de la fissure et ajustement descriptif calculé sur toutes les observations"></div></div>
<p class="caption">Chaque segment contient au moins six mesures sur trente-cinq jours. Les séparations se situent entre deux acquisitions ; aucun trait ne prédit la suite.</p>
<details class="palier-details" data-part="palierdetails" open><summary>Durées observées et sauts entre paliers</summary><div data-part="paliers"></div></details>
<div class="reading"><article><h2>Ce que la comparaison permet</h2><p>Examiner si les mesures sont décrites par un niveau stable, une hausse ou un repli. Les points ponctuellement élevés restent dans tous les calculs.</p></article><article><h2>Ce qu’elle ne démontre pas</h2><p>Un découpage rétrospectif n’établit ni la cause des mouvements ni la qualité d’une prévision. Aucun réglage n’est déclaré meilleur sans validation sur des observations ultérieures.</p></article></div>
<details><summary>Méthodes, paramètres et données</summary><div class="detail-content" data-part="method"></div></details><p role="alert" data-part="error" hidden></p>
`;
  function install(window) {
    const plotly = window.Plotly, document = window.document;
    if (!plotly || !document || plotly.__demo2CrackAnalysis === VERSION) return false;
    const states = new WeakMap();
    function getElement(target) { return typeof target === "string" ? document.getElementById(target) : target; }
    function isTarget(target) { return (typeof target === "string" ? target : target && target.id) === TARGET; }
    function createState(plot) {
      plot.hidden = true; plot.style.display = "none"; plot.setAttribute("aria-hidden", "true");
      plot.removeAttribute("aria-label"); plot.removeAttribute("role");
      if (!document.getElementById("demo2-crack-analysis-style")) {
        const style = document.createElement("style"); style.id = "demo2-crack-analysis-style";
        style.textContent = STYLE; document.head.appendChild(style);
      }
      const root = document.getElementById(ROOT);
      if (root) root.classList.add("d2-crack-enhanced");
      const panel = document.createElement("section"); panel.id = "demo2-crack-analysis";
      panel.className = "d2-crack-panel"; panel.setAttribute("aria-label", "Analyse descriptive de la fissure récente");
      panel.innerHTML = MARKUP; plot.insertAdjacentElement("beforebegin", panel);
      const state = {panel, plot: panel.querySelector('[data-part="plot"]'), dataKey: null, analysis: null};
      state.plot.id = "demo2-crack-analysis-plot";
      panel.querySelectorAll("select").forEach(control => control.addEventListener("change", () => safeDraw(state)));
      let timer = null, width = -1;
      const schedule = () => {
        const next = Math.round(panel.getBoundingClientRect().width);
        if (next === width) return;
        width = next; window.clearTimeout(timer); timer = window.setTimeout(() => safeDraw(state), 120);
      };
      if (window.ResizeObserver) { state.observer = new window.ResizeObserver(schedule); state.observer.observe(panel); }
      window.addEventListener("resize", schedule);
      states.set(plot, state);
      return state;
    }
    function showError(state, error) {
      const alert = state.panel.querySelector('[data-part="error"]');
      alert.hidden = false;
      alert.textContent = "La figure ne peut pas être recalculée avec les données reçues. Aucun ancien ajustement n’est affiché à sa place.";
      state.plot.hidden = true;
      state.panel.querySelector('[data-part="stats"]').hidden = true;
      state.panel.querySelector('[data-part="method"]').hidden = true;
      state.panel.querySelector('[data-part="palierdetails"]').hidden = true;
      delete state.panel.dataset.sampleCount;
      delete state.panel.dataset.lastObservation;
      if (window.console) window.console.error("Crack figure calculation failed", error);
    }
    function draw(state) {
      if (!state.analysis) return Promise.resolve(state.plot);
      const panel = state.panel, analysis = state.analysis;
      const choice = name => panel.querySelector(`[data-control="${name}"]`).value;
      const modelId = choice("model"), complexity = choice("complexity"), model = analysis.models[modelId];
      const variant = model.variants[complexity], width = state.plot.getBoundingClientRect().width || window.innerWidth;
      const spec = figureSpec(analysis, {model: modelId, complexity, period: choice("period"), width});
      state.plot.hidden = false;
      panel.querySelector('[data-part="error"]').hidden = true;
      panel.querySelector('[data-part="stats"]').hidden = false;
      panel.querySelector('[data-part="method"]').hidden = false;
      panel.querySelector('[data-part="palierdetails"]').hidden = modelId !== "robust_plateaus";
      panel.querySelector('[data-part="paliers"]').innerHTML = modelId === "robust_plateaus" ? plateauTableHTML(variant) : "";
      panel.querySelector('[data-part="legend"]').textContent = modelId === "robust_plateaus" ? "Paliers calculés" : "Tendances calculées";
      const stat = (value, label) => `<div class="stat"><strong>${value}</strong><span>${label}</span></div>`;
      panel.querySelector('[data-part="stats"]').innerHTML = stat(analysis.source.sample_count, "mesures, aucune supprimée") +
        stat(variant.metrics.segments, "segments au réglage affiché") +
        stat(`${number(analysis.measurements.y.at(-1))} mm`, `${frenchDate(analysis.source.last_observation)} · dernière mesure`);
      panel.querySelector('[data-part="method"]').innerHTML = `<p><strong>${escape(model.label)}.</strong> ${escape(model.description)}</p><p>Les seuils de six mesures et trente-cinq jours évitent les segments trop courts. Les trois pénalités permettent d’examiner la sensibilité du découpage ; le réglage intermédiaire n’est pas validé comme optimal.</p><table><thead><tr><th>Réglage</th><th>Segments</th><th>Écart absolu moyen*</th></tr></thead><tbody>${Object.values(model.variants).map(item => `<tr><td>${escape(item.label)}</td><td>${item.metrics.segments}</td><td>${number(item.metrics.mae_mm)} mm</td></tr>`).join("")}</tbody></table><p>*Écart calculé sur les mesures utilisées pour ajuster le modèle, pas sur des prévisions indépendantes.</p><p>Optimisation exacte des partitions admissibles. Échelle de réglage : ${number(analysis.parameters.robust_noise_scale_mm, 5)} mm (${escape(analysis.parameters.noise_scale_formula)}). Pénalité : ${escape(model.penalty_formula)} ; valeur affichée ${number(variant.metrics.penalty_per_extra_segment, 5)} ${escape(model.cost_unit)} par séparation supplémentaire. Ces scores ne se comparent pas directement entre les deux familles de modèles.</p><p>Les calculs sont refaits à partir des mesures disponibles à chaque actualisation de la figure, sans suppression de point, conversion de fuseau ni prolongement au-delà de la dernière mesure. Les segments s’arrêtent aux acquisitions : aucune date physique précise de rupture n’est inventée.</p><p>Données : ${analysis.source.sample_count} mesures du ${frenchDate(analysis.source.first_observation)} au ${frenchDate(analysis.source.last_observation)}.</p>`;
      panel.dataset.sampleCount = String(analysis.source.sample_count);
      panel.dataset.lastObservation = analysis.source.last_observation;
      panel.dataset.model = modelId; panel.dataset.complexity = complexity;
      return plotly.react(state.plot, spec.data, spec.layout, spec.config);
    }
    function safeDraw(state) {
      try { return Promise.resolve(draw(state)).catch(error => { showError(state, error); return state.plot; }); }
      catch (error) { showError(state, error); return Promise.resolve(state.plot); }
    }
    for (const name of ["newPlot", "react", "relayout"]) {
      const original = plotly[name];
      if (typeof original !== "function") continue;
      plotly[name] = function (target, data) {
        if (!isTarget(target)) return original.apply(this, arguments);
        const plot = getElement(target), state = states.get(plot) || createState(plot);
        if (name === "relayout") return Promise.resolve(plot);
        try {
          const measurements = sourceMeasurements(data), key = JSON.stringify(measurements);
          if (key !== state.dataKey) {
            state.analysis = analyze(measurements); state.dataKey = key;
          }
        } catch (error) { state.analysis = null; state.dataKey = null; showError(state, error); return Promise.resolve(plot); }
        return safeDraw(state).then(() => plot);
      };
    }
    plotly.__demo2CrackAnalysis = VERSION;
    return true;
  }
  return {VERSION, TARGET, MIN_OBSERVATIONS, MIN_DURATION_DAYS, VARIANTS, civilDay,
    median, noiseScale, validate, sourceMeasurements, candidateSegments, partition, analyze,
    periodStart, plateauReadings, plateauAnnotations, plateauTableHTML, figureSpec, STYLE, MARKUP, install};
}));
