(() => {
  "use strict";

  const {timings, pairs} = wallCrackComparisons;

  const firstColor = "#075f64";
  const secondColor = "#915800";
  const orderLabels = ["Comparateur avant", "Comparateur après"];
  const pathLabels = ["Après la hausse du comparateur", "Après la baisse du comparateur"];
  const number = (v, d = 2) => v == null ? "indisponible" : (v < 0 ? "−" : v > 0 ? "+" : "") + Math.abs(v).toFixed(d).replace(".", ",");
  const shortDate = (iso) => iso.slice(8) + "/" + iso.slice(5, 7);
  const date = (iso) => shortDate(iso) + "/" + iso.slice(0, 4);

  function elem(tag, cls, content) {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (content !== undefined) node.textContent = content;
    return node;
  }

  function svg(parent, tag, attrs, content) {
    const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
    for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v);
    if (content !== undefined) node.textContent = content;
    parent.append(node);
    return node;
  }

  function line(parent, x1, y1, x2, y2, stroke, weight = 1) {
    return svg(parent, "line", {x1, y1, x2, y2, stroke, "stroke-width": weight});
  }

  function label(parent, x, y, cls, value, anchor = "start") {
    return svg(parent, "text", {x, y, class: cls, "text-anchor": anchor}, value);
  }

  function marker(parent, x, y, index) {
    if (index === 0) svg(parent, "circle", {cx: x, cy: y, r: 5, fill: firstColor});
    else svg(parent, "path", {d: `M${x} ${y-5.8} l5.8 5.8 -5.8 5.8 -5.8 -5.8 Z`, fill: "#fff", stroke: secondColor, "stroke-width": 2});
  }

  function key(names, extra) {
    const legend = elem("div", "chart-legend wall-plot-key");
    names.forEach((name, i) => {
      const item = elem("span");
      item.append(elem("i", "wall-key-shape " + (i ? "wall-key-after" : "wall-key-before")), name);
      legend.append(item);
    });
    if (extra) legend.append(elem("span", "", extra));
    return legend;
  }

  function table(title, cols, rows) {
    const details = elem("details", "wall-plot-values");
    details.append(elem("summary", "", "Lire les valeurs du graphique"));
    const scroll = elem("div", "wall-scroll");
    const table = elem("table");
    table.append(elem("caption", "", title));
    const header = table.createTHead().insertRow();
    cols.forEach(c => {
      const th = elem("th", "", c);
      th.scope = "col";
      header.append(th);
    });
    const body = table.createTBody();
    for (const cells of rows) {
      const tr = body.insertRow();
      for (const cell of cells) tr.insertCell().textContent = cell;
    }
    scroll.append(table);
    details.append(scroll);
    return details;
  }

  function plot(root, title, draw) {
    const frame = elem("div", "wall-plot-frame");
    const tip = elem("div", "wall-float");
    tip.hidden = true;
    tip.setAttribute("aria-hidden", "true");
    root.append(frame);
    frame.append(tip);
    const graph = svg(frame, "svg", {role: "group", "aria-label": title});
    let active = null;
    const hide = () => {
      if (active) active.removeAttribute("data-active");
      active = null;
      tip.hidden = true;
    };

    function hit(x, y, w, h, heading, lines) {
      const node = svg(graph, "rect", {
        x, y, width: w, height: h, rx: 4, class: "wall-hit", tabindex: 0,
        role: "img", "aria-label": [heading, ...lines].join(". "),
      });
      const show = (event) => {
        if (active && active !== node) active.removeAttribute("data-active");
        active = node;
        node.setAttribute("data-active", "");
        tip.replaceChildren(elem("strong", "", heading), ...lines.map(t => elem("span", "", t)));
        tip.hidden = false;
        const bounds = frame.getBoundingClientRect();
        const tx = event.clientX === undefined ? 14 : event.clientX - bounds.left + 12;
        const tw = tip.offsetWidth;
        const th = tip.offsetHeight;
        let ty = y + h + 4;
        if (ty + th > bounds.height) ty = y - th - 4;
        tip.style.left = Math.max(5, Math.min(tx, bounds.width - tw - 6)) + "px";
        tip.style.top = Math.max(4, ty) + "px";
      };
      node.addEventListener("pointerenter", show);
      node.addEventListener("pointerdown", show);
      node.addEventListener("pointerleave", () => { if (active === node && node !== document.activeElement) hide(); });
      node.addEventListener("focus", show);
      node.addEventListener("blur", hide);
      node.addEventListener("keydown", event => { if (event.key === "Escape") hide(); });
    }

    let lastWidth = 0;
    function render() {
      const width = Math.floor(frame.clientWidth);
      if (width <= 0) return;
      lastWidth = width;
      hide();
      graph.replaceChildren();
      const height = draw(graph, width, hit);
      graph.setAttribute("height", height);
      graph.setAttribute("viewBox", `0 0 ${width} ${height}`);
    }
    new ResizeObserver(() => { if (Math.floor(frame.clientWidth) !== lastWidth) render(); }).observe(frame);
    document.addEventListener("pointerdown", e => { if (!frame.contains(e.target)) hide(); });
    render();
    return render;
  }

  function grid(graph, limits, ticks, left, right, y1, y2, digits) {
    const x = n => left + (n - limits[0]) / (limits[1] - limits[0]) * (right - left);
    svg(graph, "rect", {x: left, y: y1, width: right - left, height: y2 - y1, rx: 3, fill: "#e5ecf6"});
    ticks.forEach(t => {
      line(graph, x(t), y1, x(t), y2, t === 0 ? "#718695" : "#fff", t === 0 ? 1.4 : 1.2);
      label(graph, x(t), y2 + 19, "wall-tick", t === 0 ? "0" : number(t, digits), "middle");
    });
    return x;
  }

  function timing(root) {
    const toolbar = elem("div", "chart-toolbar");
    const filter = elem("div", "chart-filter");
    const labelNode = elem("label", "", "Cycle annuel");
    labelNode.htmlFor = "wall-season";
    const select = elem("select");
    select.id = "wall-season";
    select.add(new Option("Sans ajustement saisonnier", "plain"));
    select.add(new Option("Avec ajustement saisonnier", "seasonal"));
    filter.append(labelNode, select);
    toolbar.append(filter);
    root.append(toolbar, key(orderLabels, "Le point donne la médiane des six raccords et le trait leur étendue."));
    const redraw = plot(root, "Corrélation selon le moment où le comparateur est mesuré", (g, width, hit) => {
      const compact = width < 550;
      const left = compact ? 66 : 168;
      const right = width - (compact ? 20 : 54);
      const top = 27, row = compact ? 83 : 89, bottom = top + row * 3;
      const x = grid(g, [-1, 1], compact ? [-1, -0.5, 0, 0.5, 1] : [-1, -0.75, -0.5, -0.25, 0, 0.25, 0.5, 0.75, 1], left, right, top, bottom, compact ? 1 : 2);
      label(g, left, top - 8, "wall-tick", "Sens opposés");
      label(g, right, top - 8, "wall-tick", "Même sens", "end");
      timings.forEach((t, i) => {
        const cy = top + (i + 0.5) * row;
        label(g, compact ? 8 : 18, cy + (compact ? 4 : -1), "wall-label", t.days + (compact ? " j" : " jours"));
        if (!compact) label(g, 18, cy + 18, "wall-tick", t.n + " intervalles");
        const values = t[select.value];
        values.forEach(([low, mid, high], j) => {
          const y = cy + (j ? 13 : -13);
          if (mid == null) return;
          const col = j ? secondColor : firstColor;
          line(g, x(low), y, x(high), y, col, 2.7);
          for (const v of [low, high]) line(g, x(v), y - 4, x(v), y + 4, col, 1.6);
          marker(g, x(mid), y, j);
          label(g, Math.max(x(mid) + 9, x(high) + 6), y + 4, j ? "wall-second" : "wall-first", number(mid));
        });
        if (i) line(g, left, top + i * row, right, top + i * row, "#fff", 1.7);
        hit(2, top + i * row + 2, width - 4, row - 4, "Fissure sur " + t.days + " jours", [
          ...values.map(([low, mid, high], j) => `${orderLabels[j]} : ${number(mid)} (de ${number(low)} à ${number(high)})`),
          `${t.n} intervalles comparés · ${t.disjoint} ensembles complets disjoints au plus`,
        ]);
      });
      label(g, (left + right) / 2, bottom + 42, "wall-label", "Corrélation des variations", "middle");
      return bottom + 57;
    });
    let tab;
    function updateTable() {
      const wasOpen = tab?.open ?? false;
      const rows = timings.flatMap(t => t[select.value].map(([lo, med, hi], i) => [
        t.days + " j", orderLabels[i], number(med), number(lo) + " à " + number(hi), t.n, t.disjoint,
      ]));
      const next = table(select.selectedOptions[0].textContent + " · Corrélations sur les mêmes dates",
        ["Horizon", "Ordre", "Médiane", "Étendue des raccords", "Intervalles", "Ensembles disjoints au plus"], rows);
      next.open = wasOpen;
      if (tab) tab.replaceWith(next); else root.append(next);
      tab = next;
    }
    function updateReading() {
      const plain = document.getElementById("wall-order-plain");
      const seasonal = document.getElementById("wall-order-seasonal");
      if (plain && seasonal) {
        plain.hidden = select.value === "seasonal";
        seasonal.hidden = select.value !== "seasonal";
      }
    }
    select.addEventListener("change", () => { redraw(); updateTable(); updateReading(); });
    updateTable();
    updateReading();
  }

  function trajectories(root) {
    if (!pairs.length) { root.append(elem("p", "", "Aucune paire de visites ne satisfait les critères à cet horizon.")); return; }
    root.append(key(pathLabels, "Chaque trait relie deux visites à niveau et température voisins."));
    plot(root, "Ouverture ultérieure après deux trajectoires du comparateur", (g, width, hit) => {
      const compact = width < 550;
      const left = compact ? 68 : 175, right = width - (compact ? 20 : 52);
      const top = 26, row = compact ? 62 : 60, bottom = top + row * pairs.length;
      const rates = pairs.flatMap(pair => pair.map(record => record[2]));
      let ticks = compact ? [-0.05, 0, 0.10, 0.20] : [-0.05, 0, 0.05, 0.10, 0.15, 0.20];
      let limits = [-0.085, 0.20];
      if (Math.min(...rates) < limits[0] || Math.max(...rates) > limits[1]) {
        const span = Math.max(...rates,0) - Math.min(...rates,0);
        const unit = 10 ** Math.floor(Math.log10(span / (compact ? 3 : 5)));
        const step = [1,2,5,10].map(v=>v*unit).find(v=>v >= span / (compact ? 3 : 5));
        const lo = Math.floor(Math.min(0,...rates)/step), hi = Math.ceil(Math.max(0,...rates)/step);
        ticks = Array.from({length:hi-lo+1},(_,i)=>(i+lo)*step);
        limits = [lo*step-step*.45, hi*step+step*.45];
      }
      const x = grid(g, limits, ticks, left, right, top, bottom, 2);
      const years = [...new Set(pairs.flatMap(pair => pair.map(r=>r[0].slice(0,4))))].sort();
      label(g, compact ? 6 : 16, top - 8, "wall-tick", (compact?"":"Visites · ")+(years.length<2?years[0]:years[0]+"–"+years.at(-1)));
      pairs.forEach((pair, i) => {
        const y = top + row * (i + 0.5);
        if (i) line(g, left, y - row / 2, right, y - row / 2, "#fff", 1.6);
        line(g, x(pair[0][2]), y, x(pair[1][2]), y, "#829baa", 2);
        pair.forEach(([start, , rate], j) => {
          const cls = j ? "wall-second" : "wall-first";
          label(g, compact ? 4 : 16, y + (j ? 11 : -4), cls, (j ? "↓ " : "↑ ") + (compact && years.length === 1 ? shortDate(start) : date(start)));
          marker(g, x(rate), y, j);
          label(g, x(rate), y + (j ? 20 : -11), cls, number(rate, 3), "middle");
        });
        hit(2, top + row * i + 2, width - 4, row - 4, "Paire de visites · variation sur 28 jours", [
          ...pair.map(([a, b, v], j) => `${j ? "Baisse" : "Hausse"} · du ${date(a)} au ${date(b)} : ${number(v, 3)} mm`),
          "Écart hausse moins baisse : " + number(pair[0][2] - pair[1][2], 3) + " mm",
        ]);
      });
      const axisTitle = width < 285 ? "Variation (mm pour 28 jours)" : "Variation de la fissure (mm pour 28 jours)";
      label(g, width / 2, bottom + 42, "wall-label", axisTitle, "middle");
      return bottom + 57;
    });
    root.append(table("Taux calculés entre deux relevés réels, ramenés à 28 jours", ["Paire", "Trajectoire", "Visite initiale", "Visite finale", "Variation (mm / 28 j)"],
      pairs.flatMap((p, i) => p.map(([a, b, v], j) => [i+1, j ? "Baisse" : "Hausse", date(a), date(b), number(v, 3)]))));
  }
  const timeRoot = document.getElementById("wall-timing");
  const pairRoot = document.getElementById("wall-pairs");
  if (timeRoot) timing(timeRoot);
  if (pairRoot) trajectories(pairRoot);
})();
