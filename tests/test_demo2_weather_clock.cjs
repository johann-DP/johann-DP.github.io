const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const test = require('node:test');
const vm = require('node:vm');
const clock = require('../assets/js/demo2-weather-clock.js');
const temperature = 'weather-legacy-temperature-review';
const rain = 'weather-legacy-precipitation-review';
const sample = () => [{x: ['2026-11-29T19:00:46.000+0800'], y: [12.75], name: 'Température °C'}];

test('le 29 novembre à 19 h dans l’export est affiché à 12 h à Paris, sans modifier la mesure', () => {
  const input = sample(), snapshot = JSON.stringify(input);
  const result = clock.project(temperature, input, {}, 1000);
  assert.equal(result.data[0].x[0], Date.UTC(2026, 10, 29, 11, 0, 46));
  assert.equal(result.data[0].y, input[0].y);
  assert.equal(result.data[0].name, 'Température °C');
  assert.deepEqual(result.data[0].customdata[0], [input[0].x[0], '29/11/2026 12:00:46 (UTC+1)']);
  assert.match(result.data[0].hovertemplate, /Europe\/Paris/);
  assert.match(result.data[0].hovertemplate, /Horodatage export/);
  assert.equal(JSON.stringify(input), snapshot);
  assert.equal(result.layout.xaxis.type, 'linear');
});

test('les six transitions été/hiver 2024–2026 gardent l’ordre UTC et les deux 02 h 30', () => {
  const transitions = [[2024, '03-31', '10-27'], [2025, '03-30', '10-26'], [2026, '03-29', '10-25']];
  for (const [year, spring, fall] of transitions) {
    for (const [day, labels] of [[spring, ['01:30:00 (UTC+1)', '03:30:00 (UTC+2)']],
      [fall, ['02:30:00 (UTC+2)', '02:30:00 (UTC+1)']]]) {
      const trace = { x: [`${year}-${day}T08:30:00+08:00`, `${year}-${day}T09:30:00+08:00`], y: [5, 6] };
      const result = clock.project(temperature, [trace], {}).data[0];
      assert.equal(result.x[1] - result.x[0], 3600000);
      result.customdata.forEach((row, index) => assert.ok(row[1].endsWith(labels[index]), row[1]));
      assert.equal(result.y, trace.y);
      const ticks = clock.ticks(result.x, 1000);
      assert.ok(ticks.ticktext.some(label => label.includes(day === fall ? 'UTC+2' : 'UTC+1')));
      assert.ok(ticks.ticktext.some(label => label.includes(day === fall ? 'UTC+1' : 'UTC+2')));
    }
  }
});

test('les positions hebdomadaires naïves désignent explicitement UTC+8 quel que soit le fuseau machine', () => {
  const previous = process.env.TZ;
  try {
    for (const zone of ['UTC', 'America/New_York', 'Asia/Tokyo', 'Europe/Paris']) {
      process.env.TZ = zone;
      const input = [{ x: ['2026-11-25T00:00:00', '2026-11-25T00:00:00'], y: [0, 3] }];
      const result = clock.project(rain, input, {}).data[0];
      assert.deepEqual(result.x, [Date.UTC(2026, 10, 24, 16), Date.UTC(2026, 10, 24, 16)]);
      assert.equal(result.customdata[0][1], '24/11/2026 17:00:00 (UTC+1)');
      assert.equal(result.y, input[0].y);
      assert.equal(result.customdata[0][0], '2026-11-25T00:00:00');
      assert.match(result.hovertemplate, /Repère hebdomadaire \(calendrier UTC\+8 de l’export\)/);
      assert.doesNotMatch(result.hovertemplate, /Horodatage export/);
      assert.throws(() => clock.project(temperature, input, {}), /conversion/);
    }
  } finally {
    if (previous === undefined) delete process.env.TZ;
    else process.env.TZ = previous;
  }
});

test('plages, bandes mensuelles, sous-axes et repères calendaires ont des coordonnées UTC explicites', () => {
  const layout = {
    xaxis: {type: 'date', matches: 'x2', range: ['2026-10-25T08:30:00+08:00', '2026-10-25T09:30:00+08:00'],
      dtick: 'M1', tickformat: '%d/%m', tickformatstops: [], rangebreaks: [], hoverformat: '%H:%M'},
    xaxis2: {title: {text: 'Date'}, domain: [0, 1]},
    shapes: [{xref: 'x2', x0: '2026-10-25T08:30:00+08:00', x1: '2026-10-25T09:30:00+08:00'},
      {xref: 'paper', x0: 0, x1: 1}],
    annotations: [{xref: 'x2', x: '2026-10-25', y: 2, text: 'Interruption'},
      {xref: 'paper', x: 0.5, y: 1}]
  };
  const snapshot = JSON.stringify(layout), result = clock.project(temperature, sample(), layout).layout;
  assert.equal(result.xaxis.matches, 'x2');
  assert.equal(result.xaxis2.type, 'linear');
  assert.equal(result.xaxis2.title.text, 'Date — Europe/Paris');
  assert.deepEqual(result.xaxis2.domain, [0, 1]);
  for (const key of ['dtick', 'tickformat', 'tickformatstops', 'hoverformat', 'rangebreaks']) assert.equal(result.xaxis[key], undefined);
  assert.deepEqual(result.xaxis.range, [Date.UTC(2026, 9, 25, 0, 30), Date.UTC(2026, 9, 25, 1, 30)]);
  assert.equal(result.shapes[0].x0, result.xaxis.range[0]);
  assert.equal(result.shapes[0].x1, result.xaxis.range[1]);
  assert.deepEqual(result.shapes[1], layout.shapes[1]);
  assert.equal(result.annotations[0].x, Date.UTC(2026, 9, 24, 22));
  assert.match(result.annotations[0].hovertext, /heure de l’événement non renseignée/);
  assert.equal(result.annotations[1].x, 0.5);
  assert.equal(clock.parisMidnight('2026-03-29'), Date.UTC(2026, 2, 28, 23));
  assert.equal(clock.parisMidnight('2026-03-30'), Date.UTC(2026, 2, 29, 22));
  assert.equal(JSON.stringify(layout), snapshot);
});

test('aucune double conversion après react et aucun retrait de doublon ou de valeur nulle', () => {
  const input = [{x: ['2026-10-25T08:30:00+08:00', '2026-10-25T08:30:00+08:00', null,
    '2026-10-25T09:30:00+08:00'], y: [5, 5, null, 6], line: {color: 'red', width: 1}}];
  const layout = {xaxis: {range: ['2026-10-25T08:30:00+08:00', '2026-10-25T09:30:00+08:00']}};
  const once = clock.project(temperature, input, layout);
  const twice = clock.project(temperature, once.data, once.layout);
  assert.deepEqual(twice, once);
  assert.equal(twice.data[0].y, input[0].y);
  assert.equal(twice.data[0].x.length, 4);
  assert.equal(twice.data[0].x[0], twice.data[0].x[1]);
  assert.equal(twice.data[0].x[2], null);
  assert.equal(twice.data[0].line, input[0].line);
  const mobile = clock.project(temperature, once.data, layout, 360);
  assert.deepEqual(mobile.data[0].x, once.data[0].x);
  assert.deepEqual(mobile.layout.xaxis.range, once.layout.xaxis.range);
});

test('les horodatages imprévus sont refusés et les deux graphiques non temporels restent intacts', () => {
  for (const x of ['2026-11-29T19:00:46Z', '2026-11-29T19:00:46+01:00', '2026-11-29', 'bad', 1795950046000]) {
    assert.throws(() => clock.project(temperature, [{x: [x], y: [0]}], {}), /conversion/);
  }
  assert.throws(() => clock.project(temperature, [{...sample()[0], customdata: [['existing']]}], {}), /Métadonnées/);
  for (const invalid of ['2026-02-30T12:00:00+08:00', '2026-11-29T24:00:00+08:00']) {
    assert.throws(() => clock.sourcePoint(invalid, false), /invalide/);
  }
  assert.throws(() => clock.parisMidnight('2026-02-30'), /invalide/);
  for (const id of ['weather-legacy-pairplots-review', 'weather-legacy-wind-direction-review', 'unrelated']) {
    const data = [{x: [1, 2], y: [3, 4]}], layout = {xaxis: {type: 'linear'}};
    const result = clock.project(id, data, layout);
    assert.equal(result.data, data); assert.equal(result.layout, layout);
  }
});

function fakeBrowser(id = temperature) {
  const nodes = new Map(), callbacks = [], calls = [];
  const plot = {id, clientWidth: 360, data: [], _fullLayout: {},
    on(name, fn) {assert.equal(name, 'plotly_relayout'); callbacks.push(fn);},
    insertAdjacentElement(position, node) {assert.equal(position, 'beforebegin'); nodes.set(node.id, node);}};
  nodes.set(id, plot);
  const window = {document: {getElementById: id => nodes.get(id),
    createElement: () => ({style: {}, setAttribute() {}})}};
  window.Plotly = {};
  for (const method of ['newPlot', 'react']) window.Plotly[method] = async (target, data, layout, config) => {
    calls.push({method, data, layout, config}); plot.data = data; plot._fullLayout = layout;
    for (const key of Object.keys(layout).filter(key => /^xaxis\d*$/.test(key))) {
      plot._fullLayout[key].range ||= [Date.UTC(2026, 10, 29, 10), Date.UTC(2026, 10, 29, 12)];
    }
    return plot;
  };
  window.Plotly.relayout = async (_, update) => {calls.push({method: 'relayout', update}); callbacks.forEach(fn => fn(update)); return plot;};
  return {window, plot, nodes, callbacks, calls};
}

test('zoom sans boucle, react mobile sans décalage et note unique avec date de dernière mesure', async () => {
  const env = fakeBrowser(rain), config = {responsive: true, displaylogo: false};
  clock.install(env.window); clock.install(env.window);
  const data = [...sample(), {x: ['2026-12-02T00:00:00'], y: [4]}];
  await env.window.Plotly.newPlot(rain, data, {}, config);
  assert.equal(env.callbacks.length, 1);
  assert.equal(env.calls[0].config, config);
  const note = env.nodes.get(rain + '-paris-clock-note');
  assert.match(note.textContent, /Dernière mesure : 29\/11\/2026 12:00:46 \(UTC\+1\)/);
  assert.match(note.textContent, /calendrier de l’export/);
  assert.doesNotMatch(note.textContent, /02\/12\/2026/);
  await env.window.Plotly.react(env.plot, env.plot.data, {xaxis: {tickfont: {size: 11}}}, config);
  assert.equal(env.nodes.get(rain + '-paris-clock-note'), note);
  assert.equal(env.callbacks.length, 1);
  assert.deepEqual(env.plot.data[0].x, [Date.UTC(2026, 10, 29, 11, 0, 46)]);
  env.plot._fullLayout.xaxis.range = [Date.UTC(2026, 9, 25, 0, 30), Date.UTC(2026, 9, 25, 1, 30)];
  env.callbacks[0]({'xaxis.range[0]': env.plot._fullLayout.xaxis.range[0], 'xaxis.range[1]': env.plot._fullLayout.xaxis.range[1]});
  const relayouts = env.calls.filter(call => call.method === 'relayout');
  assert.equal(relayouts.length, 1);
  assert.ok(relayouts[0].update['xaxis.ticktext'].some(value => value.includes('UTC+2')));
  assert.ok(relayouts[0].update['xaxis.ticktext'].some(value => value.includes('UTC+1')));
  env.callbacks[0]({'autosize': true});
  assert.equal(env.calls.filter(call => call.method === 'relayout').length, 1);
});

test('les six fichiers réellement livrés gardent leurs valeurs, styles et disposition desktop/mobile', () => {
  const dir = path.join(__dirname, '../assets/figures/demo-2/weather/legacy');
  for (const name of ['meteo_temperature.html', 'meteo_temp_minmax.html', 'meteo_humidity.html',
    'meteo_light_uv.html', 'meteo_precipitation.html', 'meteo_wind_speed.html']) {
    const source = fs.readFileSync(path.join(dir, name), 'utf8');
    let captured;
    const context = vm.createContext({window: {}, Plotly: {newPlot: (...args) => {captured = args; return {then() {}};}}});
    for (const match of source.matchAll(/<script>([\s\S]*?)<\/script>/g)) vm.runInContext(match[1], context);
    const [id, data, desktop] = captured;
    const mobile = vm.runInContext('mobileLayout', context);
    for (const [layout, width] of [[desktop, 1200], [mobile, 360]]) {
      const before = JSON.stringify({data, layout});
      const result = clock.project(id, data, layout, width);
      result.data.forEach((trace, i) => {
        assert.equal(trace.y, data[i].y, `${name}: y identity`);
        assert.equal(trace.type, data[i].type);
        assert.equal(trace.line, data[i].line);
        assert.equal(trace.x.length, data[i].x.length);
        for (let j = 0; j < trace.x.length; j += 1) {
          assert.ok(Number.isFinite(trace.x[j]));
          assert.equal(trace.customdata[j][0], data[i].x[j]);
        }
      });
      assert.equal(result.layout.font.size, layout.font.size);
      assert.equal(result.layout.showlegend, layout.showlegend);
      assert.equal(JSON.stringify({data, layout}), before);
      for (const key of Object.keys(result.layout).filter(key => /^xaxis\d*$/.test(key))) {
        assert.equal(result.layout[key].type, 'linear');
        assert.ok(result.layout[key].tickvals.length <= 9);
      }
      const again = clock.project(id, result.data, result.layout, width);
      assert.deepEqual(again, result, `${name}: repeat projection`);
    }
  }
});
