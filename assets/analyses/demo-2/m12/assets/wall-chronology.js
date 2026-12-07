/* Display the checked summaries of the two measurement series on one calendar. */
(() => {
  "use strict";
  const {wall, crack} = wallCrackSeries;
  const chart = document.getElementById("wall-overview");
  const mode = document.getElementById("wall-adjustment");
  const readout = document.getElementById("wall-date");
  const dateResult = document.getElementById("wall-reading");
  const dates = [...new Set([...wall, ...crack].map(row => row[0]))].sort();
  const wallByDate = new Map(wall.map(row => [row[0], row]));
  const crackByDate = new Map(crack.map(row => [row[0], row]));
  const millisPerDay = 86400000;
  const day = value => Date.parse(value + "T00:00:00Z") / millisPerDay;
  const formatDate = value => value.split("-").reverse().join("/");
  const mm = v => v.toLocaleString("fr-FR", {minimumFractionDigits: 2, maximumFractionDigits: 2});
  const frenchDate = new Intl.DateTimeFormat("fr-FR", {month:"short", year:"2-digit", timeZone:"UTC"});
  dates.forEach(date => readout.add(new Option(formatDate(date), date)));
  readout.value = [...crack].reverse().find(row => wallByDate.has(row[0]))?.[0] || dates.at(-1);
  const colors = {aqua:"#087f86", navy:"#153f68", amber:"#9b5b05", ink:"#304b5d", grid:"#fff"};
  const wallRange = wall.flatMap(row => [row[2][1],row[2][2],row[3][1],row[3][2]]);
  const yRange = [Math.min(...wallRange) - 0.3, Math.max(...wallRange) + 0.35];

  function readDate() {
    const w = wallByDate.get(readout.value);
    const c = crackByDate.get(readout.value);
    const v = w?.[Number(mode.value)];
    const wallText = v ? 'Indication du mur '+mm(v[0])+' mm, de '+mm(v[1])+' à '+mm(v[2])+' mm selon le raccord.' : 'Aucune valeur comparable du mur ce jour-là.';
    const crackText = c ? 'Fissure : '+(c[1] !== null ? 'tendance '+mm(c[1])+' mm, ' : '')+'palier estimé '+mm(c[3])+' mm.' : 'Aucun relevé de fissure ce jour-là.';
    dateResult.textContent = wallText+' '+crackText;
  }

  function split(rows, same) {
    const groups = [];
    rows.forEach((row, i) => {
      if (!i || !same(rows[i - 1], row)) groups.push([]);
      groups.at(-1).push(row);
    });
    return groups;
  }
  const spans = split(wall, (a,b) => a[1] === b[1] && day(b[0]) - day(a[0]) === 1);
  function wallTraces(column) {
    const traces = [], x = [], y = [], text = [];
    spans.forEach(span => {
      const t = span.map(row => row[0]), z = span.map(row => row[column]);
      if (span.length > 1) {
        traces.push({type:"scatter", mode:"lines", fill:"toself", fillcolor:"rgba(8,127,134,0.19)",
          x:[...t,...[...t].reverse()], y:[...z.map(v=>v[1]),...[...z].reverse().map(v=>v[2])],
          line:{width:0}, hoverinfo:"skip", showlegend:false});
      }
      t.forEach((d,i) => {
        x.push(d); y.push(z[i][0]);
        text.push(formatDate(d)+"<br>Raccord au dernier niveau : "+mm(z[i][0])+" mm<br>Six raccords : "+mm(z[i][1])+" à "+mm(z[i][2])+" mm");
      });
      x.push(null); y.push(null); text.push("");
    });
    traces.push({type:"scatter", mode:"lines+markers", x,y,text, connectgaps:false,
      line:{color:colors.aqua,width:2},marker:{size:2.5,color:colors.aqua},
      name:"Comparateur du mur", hovertemplate:"%{text}<extra></extra>"});
    return traces;
  }
  function crackTrace(plateau) {
    const x = [], y = [], text = [];
    crack.forEach((row,i) => {
      if (i && (day(row[0])-day(crack[i-1][0])>28 || (plateau && row[2] !== crack[i-1][2]))) {
        x.push(null); y.push(null); text.push("");
      }
      const v = row[plateau ? 3 : 1];
      x.push(row[0]); y.push(v);
      text.push(v === null ? "" : formatDate(row[0])+"<br>"+(plateau ? "Niveau du palier estimé : " : "Tendance de la fissure : ")+mm(v)+" mm");
    });
    const color = plateau ? colors.amber : colors.navy;
    return {type:"scatter",x,y,text,mode:"lines+markers",xaxis:"x2",yaxis:"y2",connectgaps:false,
      line:{color,width:plateau?2:2.6,dash:plateau?"dash":"solid"},marker:{size:plateau?3:4,color},
      name:plateau?"Palier estimé":"Tendance de la fissure",hovertemplate:"%{text}<extra></extra>"};
  }

  function draw() {
    const narrow = chart.clientWidth < 610;
    const ticks = [];
    const start = new Date(dates[0] + "T00:00:00Z");
    const stop = new Date(dates.at(-1) + "T00:00:00Z");
    const months = (stop.getUTCFullYear()-start.getUTCFullYear())*12 + stop.getUTCMonth()-start.getUTCMonth();
    const step = Math.max(3,3*Math.ceil(months / (3*(narrow?4:8))));
    const first = new Date(Date.UTC(start.getUTCFullYear(),start.getUTCMonth(),1));
    while (first < start || first.getUTCMonth()%3 !== 0) first.setUTCMonth(first.getUTCMonth()+1);
    for (let t = first; t <= stop; t.setUTCMonth(t.getUTCMonth()+step)) ticks.push(t.toISOString().slice(0,10));
    const axis = {fixedrange:true,automargin:true,gridcolor:colors.grid,zerolinecolor:"#91a3ae",tickfont:{size:narrow?10:12}};
    const xAxis = {...axis,type:"date",range:[dates[0],dates.at(-1)],tickmode:"array",tickvals:ticks,
      ticktext:ticks.map(s=>frenchDate.format(Date.parse(s+"T00:00:00Z"))),tickangle:0};
    const labels = [{y:1,text:"Comparateur du mur · mm depuis "+new Intl.DateTimeFormat("fr-FR",{month:"long",year:"numeric",timeZone:"UTC"}).format(Date.parse(wall[0][0]+"T00:00:00Z"))},
      {y:.42,text:"Ouverture de la fissure · mm"}].map(a=>({...a,x:0,xref:"paper",yref:"paper",xanchor:"left",yanchor:"bottom",
        showarrow:false,font:{size:narrow?12:15,color:colors.ink}}));
    const traces = [...wallTraces(Number(mode.value)),crackTrace(true),crackTrace(false)];
    return Plotly.react(chart,traces,{width:chart.clientWidth,height:narrow?400:450,margin:{l:narrow?40:48,r:narrow?12:18,t:33,b:36},
      font:{family:"system-ui, sans-serif",color:colors.ink},separators:", ",paper_bgcolor:"#fff",plot_bgcolor:"#e5ecf6",
      showlegend:false,hovermode:"closest",hoverdistance:20,dragmode:false,
      hoverlabel:{bgcolor:"#fff",bordercolor:"#8da4b3",font:{size:12,color:"#163744"}},
      xaxis:{...xAxis,anchor:"y",showticklabels:false},xaxis2:{...xAxis,anchor:"y2",matches:"x"},
      yaxis:{...axis,domain:[.58,1],range:yRange,nticks:5},
      yaxis2:{...axis,domain:[0,.42],anchor:"x2",nticks:5},annotations:labels
    },{responsive:false,displayModeBar:false,scrollZoom:false,displaylogo:false});
  }
  mode.addEventListener("change",readDate);
  readout.addEventListener("change",readDate);
  readDate();
  if (!window.Plotly) {
    chart.textContent = "Le graphique est indisponible. Les valeurs par date sont accessibles ci-dessous.";
    return;
  }
  // Plotly renders asynchronously. Keep a single render active while the viewport changes.
  let dirty = false;
  let drawing = false;
  let previousWidth = chart.clientWidth;
  async function queueDraw() {
    dirty = true;
    if (drawing) return;
    drawing = true;
    try {
      while (dirty) {
        dirty = false;
        if (chart.clientWidth > 0) await draw();
      }
    } finally {
      drawing = false;
    }
  }
  mode.addEventListener("change", queueDraw);
  queueDraw();
  const resize = new ResizeObserver(() => {
    if (chart.clientWidth === previousWidth) return;
    previousWidth = chart.clientWidth;
    queueDraw();
  });
  resize.observe(chart);
})();
