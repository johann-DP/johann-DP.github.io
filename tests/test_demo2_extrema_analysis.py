"""Circular extrema delivery: public payload, independent oracle and update safety."""

from copy import deepcopy
import importlib.util
import json
import math
from pathlib import Path
import re
import subprocess
import unittest


ROOT = Path(__file__).resolve().parents[1]
MODULE = ROOT / "assets/js/demo2-extrema-analysis.js"
HTML = ROOT / "assets/figures/demo-2/retaining-wall-extrema-hours.html"
LOCAL_ORACLE = Path(
    "/media/jo/NVME_GEN4/projects/datapredict-structural-monitoring-demo/"
    "artifacts/private/figure-review-2026-11-29/extrema_preview.py"
)
BRIDGE = r"""
const fs = require('node:fs'), api = require(process.argv[1]);
const input = JSON.parse(fs.readFileSync(0, 'utf8'));
const output = {};
if (input.html) {
  const payload = JSON.parse(input.html.match(/<script[^>]*id="pattern-payload"[^>]*>([\s\S]*?)<\/script>/)[1]);
  const metadata = api.metadataFromSource(input.html);
  const before = JSON.stringify({payload, metadata});
  const model = api.prepare(payload, metadata);
  output.metadata = metadata;
  output.distributions = {};
  for (const kind of ['minimum', 'maximum']) {
    const item = model.distributions[kind];
    const curves = Object.fromEntries([30,45,60].map(band => [band,api.curveFor(item,band)]));
    const points = api.figure(item,kind,45,'concentration',true,true);
    const noInterval = api.figure(item,kind,45,'none',false,false);
    output.distributions[kind] = {hours:item.hours, dates:item.dates, histogram:item.histogram, curves,
      points:points.traces[2], shapes:points.layout.shapes, noneShapes:noInterval.layout.shapes,
      noneTraceCount:noInterval.traces.length, mobileFontSize:points.layout.font.size};
  }
  output.method = api.methodText(model,45);
  output.unchanged = before === JSON.stringify({payload,metadata});
}
if (input.samples) output.samples = input.samples.map(sample => {
  const curve = api.circularDensity(sample.hours,sample.bandwidth);
  return {...curve,arc50:api.shortestModeArc(sample.hours,curve.mode_hours),histogram:api.histogram(sample.hours)};
});
if (input.append) {
  const {payload,metadata} = input.append;
  const model = api.prepare(payload,metadata);
  output.append = {day_count:model.day_count,method:api.methodText(model,45),
    count:api.histogram(payload.minimum.hours).included_day_count,
    arc:api.shortestModeArc(payload.minimum.hours,13)};
}
if (input.validate) {
  output.rejections = [];
  for (const hours of [[],[-1],[24],[null],['3']]) {
    try {api.circularDensity(hours,45);output.rejections.push(false);} catch (_) {output.rejections.push(true);}
  }
  try {api.prepare({minimum:{hours:[1]},maximum:{hours:[2]}},{bootstrap:{blocks:[]}});output.mismatchRejected=false;}
  catch (_) {output.mismatchRejected=true;}
  const fromSplit = api.metadataFromSource('const PATTERN_METADATA={"text":"}; quoted \\"x\\"", "counts":{}};</script>');
  output.splitMetadata = fromSplit.counts;
  output.markup=api.MARKUP;
  output.css=api.STYLES;
  output.defaultBandwidth=api.DEFAULT_BANDWIDTH;
  output.dimensions = [[768,1366],[1080,1920],[1440,2560],[844,390],[667,375],[400,375],[900,768]].map(([height,width])=>api.chartHeight(height,width));
  let originalCalls=0;
  const legacy={id:'extrema-hours'};
  const fake={document:{getElementById(){return legacy;}},Plotly:{
    newPlot(){originalCalls++;return Promise.resolve('other');},
    relayout(){originalCalls++;return Promise.resolve('other');},
    Plots:{resize(){originalCalls++;return Promise.resolve('other');}}}};
  api.install(fake);api.install(fake);
  fake.Plotly.newPlot('unrelated',[],{});
  fake.Plotly.relayout('extrema-hours',{});
  fake.Plotly.Plots.resize(legacy);
  fake.Plotly.relayout('unrelated',{});
  fake.Plotly.Plots.resize('unrelated');
  output.originalCalls=originalCalls;
}
console.log(JSON.stringify(output));
"""


def node_result(value):
    result = subprocess.run(
        ["node", "-e", BRIDGE, str(MODULE)], input=json.dumps(value),
        text=True, capture_output=True, timeout=60, check=False,
    )
    if result.returncode:
        raise AssertionError(result.stderr)
    return json.loads(result.stdout)


def reference_density_at(hours, bandwidth, x):
    """Independent standard-library implementation of the declared wrapped kernel."""
    sigma = bandwidth / 60
    images = math.ceil(8 * sigma / 24) + 1
    return math.fsum(
        math.exp(-0.5 * ((((x - value + 12) % 24 - 12) + 24 * image) / sigma) ** 2)
        for image in range(-images, images + 1) for value in hours
    ) / (len(hours) * sigma * math.sqrt(2 * math.pi))


class ExtremaAnalysisTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.html = HTML.read_text(encoding="utf-8")
        cls.result = node_result({"html": cls.html})
        cls.payload = json.loads(re.search(
            r'<script[^>]*id="pattern-payload"[^>]*>(.*?)</script>', cls.html, re.S
        )[1])

    def test_all_six_curves_match_independent_wrapped_gaussian_reference(self):
        for kind, item in self.result["distributions"].items():
            with self.subTest(kind=kind):
                self.assertEqual(sum(item["histogram"]["counts"]), len(item["hours"]))
                self.assertEqual(item["hours"], self.payload[kind]["hours"])
                for bandwidth, curve in item["curves"].items():
                    # Full curve continuity plus every 15-minute point and the selected peak.
                    indices = sorted(set(range(0, 1441, 15)) | {
                        round(curve["mode_hours"] * 60), 1439,
                    })
                    for index in indices:
                        expected = reference_density_at(item["hours"], int(bandwidth), curve["x_hours"][index])
                        self.assertAlmostEqual(curve["y_density_per_hour"][index], expected, delta=1e-12)
                    self.assertEqual(curve["y_density_per_hour"][0], curve["y_density_per_hour"][-1])
                    self.assertEqual(len(curve["x_hours"]), 1441)
                    mode_index = max(range(1440), key=curve["y_density_per_hour"].__getitem__)
                    self.assertEqual(curve["mode_hours"], curve["x_hours"][mode_index])
                    arc = curve["arc50"]
                    self.assertGreaterEqual(arc["contained_day_count"], math.ceil(len(item["hours"]) / 2))
                    self.assertTrue(arc["contains_mode"])
                    self.assertFalse(arc["is_confidence_interval"])
                    counted = sum((hour - arc["start_hours"]) % 24 <= arc["width_hours"] + 1e-10
                                  for hour in item["hours"])
                    self.assertEqual(arc["contained_day_count"], counted)
        self.assertTrue(self.result["unchanged"])

    @unittest.skipUnless(LOCAL_ORACLE.is_file() and importlib.util.find_spec("numpy"),
                         "Full local Python-oracle parity requires the private approved preview and numpy")
    def test_full_parity_with_approved_python_oracle_all_six_curves(self):
        spec = importlib.util.spec_from_file_location("approved_extrema_oracle", LOCAL_ORACLE)
        oracle = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(oracle)
        for item in self.result["distributions"].values():
            for bandwidth, curve in item["curves"].items():
                x, y, mode = oracle.circular_density(item["hours"], int(bandwidth))
                self.assertEqual(x.tolist(), curve["x_hours"])
                self.assertAlmostEqual(mode, curve["mode_hours"], delta=1e-12)
                self.assertLess(max(abs(a - b) for a, b in zip(y.tolist(), curve["y_density_per_hour"])), 1e-12)
                arc = oracle.shortest_mode_arc(item["hours"], mode)
                for field in ["start_hours", "end_hours", "width_hours", "contained_day_count", "wraps_midnight"]:
                    self.assertEqual(curve["arc50"][field], arc[field])
        report = json.loads(oracle.SOURCE.read_bytes())
        # Only compare the identity mapping when the public lot is this oracle's lot.
        if all(self.payload[kind]["hours"] == report["distributions"][kind]["hours"]
               for kind in ("minimum", "maximum")):
            for kind, item in self.result["distributions"].items():
                self.assertEqual(list(zip(item["dates"], item["hours"])), [
                    (row["source_naive_date"], row[f"{kind}_source_naive_time_hours"])
                    for row in report["daily_extrema"]
                ])

    def test_midnight_duplicate_hours_secondary_mode_and_determinism(self):
        hours = [23.9, 0.1] * 10 + [12.0, 12.1, 11.9]
        samples = [{"hours": hours, "bandwidth": 45}, {"hours": list(reversed(hours)), "bandwidth": 45}]
        result = node_result({"samples": samples})["samples"]
        self.assertEqual(result[0], result[1])
        curve = result[0]
        self.assertLess(min(curve["mode_hours"], 24 - curve["mode_hours"]), 0.1)
        self.assertEqual(curve["y_density_per_hour"][0], curve["y_density_per_hour"][-1])
        self.assertGreater(curve["y_density_per_hour"][720], curve["y_density_per_hour"][360])
        self.assertTrue(curve["arc50"]["wraps_midnight"])
        self.assertEqual(sum(curve["histogram"]["counts"]), len(hours))

    def test_new_lot_updates_counts_dates_concentration_and_method_copy(self):
        payload = {kind: {"hours": [23.9, 0.1, 12.0, 13.0, 13.2],
                          "dates": [f"2030-01-0{i}" for i in range(1, 6)]}
                   for kind in ("minimum", "maximum")}
        metadata = {"counts": {"daily_extrema_excluded_day_count": 2}}
        first = node_result({"append": {"payload": payload, "metadata": metadata}})["append"]
        updated = deepcopy(payload)
        for item in updated.values():
            item["hours"].append(13.4)
            item["dates"].append("2030-01-06")
        second = node_result({"append": {"payload": updated, "metadata": metadata}})["append"]
        self.assertEqual((first["count"], second["count"]), (5, 6))
        self.assertEqual((first["arc"]["target_day_count"], second["arc"]["target_day_count"]), (3, 3))
        self.assertIn("au moins 3 des 5 journées", " ".join(first["method"]))
        self.assertIn("au moins 3 des 6 journées", " ".join(second["method"]))
        self.assertIn("06/01/2030", second["method"][0])
        for text in second["method"]:
            self.assertNotIn("594", text)
            self.assertNotIn("297", text)

    def test_individual_marks_and_concentration_toggle_keep_all_observations(self):
        for item in self.result["distributions"].values():
            self.assertEqual(item["points"]["x"], item["hours"])
            self.assertEqual(len(item["points"]["customdata"]), len(item["hours"]))
            self.assertEqual(item["noneTraceCount"], 2)
            self.assertFalse(any(shape["type"] == "rect" for shape in item["noneShapes"]))
            self.assertTrue(any(shape["type"] == "rect" for shape in item["shapes"]))
            self.assertEqual(item["mobileFontSize"], 11)

    def test_prospect_copy_validations_and_legacy_observer_isolation(self):
        result = node_result({"validate": True})
        self.assertTrue(all(result["rejections"]))
        self.assertTrue(result["mismatchRejected"])
        self.assertEqual(result["splitMetadata"], {})
        self.assertEqual(result["originalCalls"], 3)
        markup = result["markup"]
        self.assertIn('value="concentration"', markup)
        self.assertIn('value="none"', markup)
        self.assertIn('value="30" selected', markup)
        for forbidden in ["95 %", "historical", "aperçu", "à valider", "bootstrap", "297", "594"]:
            self.assertNotIn(forbidden, markup)

    def test_failed_render_recovers_on_next_control_event_and_clears_alert(self):
        script = r"""
const api=require(process.argv[1]);
(async()=>{
  let attempts=0, errors=0, unhandled=0;
  process.on('unhandledRejection',()=>{unhandled++;});
  const alert={hidden:true,textContent:''};
  const onControlChange=api.createRenderScheduler(async()=>{
    attempts++;
    if(attempts===1)throw new Error('simulated Plotly failure');
    return 'rendered';
  },alert,()=>{errors++;});
  const first=await onControlChange();
  const failed={...alert};
  const second=await onControlChange();
  const recovered={...alert};
  await new Promise(resolve=>setImmediate(resolve));
  console.log(JSON.stringify({first,second,failed,recovered,attempts,errors,unhandled}));
})().catch(error=>{console.error(error);process.exitCode=1;});
"""
        result = subprocess.run(["node", "-e", script, str(MODULE)],
                                text=True, capture_output=True, timeout=30, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)
        value = json.loads(result.stdout)
        self.assertFalse(value["first"]["ok"])
        self.assertFalse(value["failed"]["hidden"])
        self.assertIn("n’a pas pu", value["failed"]["textContent"])
        self.assertTrue(value["second"]["ok"])
        self.assertEqual(value["second"]["value"], "rendered")
        self.assertTrue(value["recovered"]["hidden"])
        self.assertEqual(value["recovered"]["textContent"], "")
        self.assertEqual(value["attempts"], 2)
        self.assertEqual(value["errors"], 1)
        self.assertEqual(value["unhandled"], 0)

    def test_dom_initialization_failures_show_alert_and_retry_after_payload_repair(self):
        script = r"""
const api=require(process.argv[1]);
class Node {
  constructor(tag,document){this.tagName=tag.toUpperCase();this.document=document;this.children=[];
    this.style={};this.hidden=false;this.events={};this.clientWidth=400;this.textContent='';}
  set id(value){this._id=value;this.document.nodes.set(value,this);} get id(){return this._id;}
  appendChild(node){this.children.push(node);node.parentElement=this;return node;}
  insertBefore(node,before){const index=this.children.indexOf(before);this.children.splice(index<0?0:index,0,node);node.parentElement=this;}
  get firstChild(){return this.children[0];}
  closest(tag){return this.tagName===tag.toUpperCase()?this:this.parentElement?.closest(tag);}
  replaceChildren(...nodes){this.children=[];for(const node of nodes)this.appendChild(node);}
  addEventListener(name,handler){(this.events[name]??=[]).push(handler);}
  set innerHTML(text){this.children=[];for(const match of text.matchAll(/id="([^"]+)"/g)){
    const node=new Node('div',this.document);node.id=match[1];
    node.value=node.id==='d2e-view'?'concentration':node.id==='d2e-bandwidth'?String(api.DEFAULT_BANDWIDTH):'';
    node.checked=false;node.hidden=node.id==='d2e-error';this.appendChild(node);
  }}
}
function environment(failure){
  const document={nodes:new Map(),scripts:[],getElementById(id){return this.nodes.get(id)||null;},
    createElement(tag){return new Node(tag,this);},createTextNode(text){const node=new Node('#text',this);node.textContent=text;return node;}};
  document.head=document.createElement('head');
  const main=document.createElement('main'),old=document.createElement('section');main.appendChild(old);
  const legacy=document.createElement('div');legacy.id='extrema-hours';old.appendChild(legacy);
  const payload=document.createElement('script');payload.id='pattern-payload';main.appendChild(payload);
  const meta=document.createElement('script');main.appendChild(meta);
  const data={minimum:{hours:[23.9,0.1,12]},maximum:{hours:[7,8,9]}};
  const metadata={bootstrap:{blocks:[{source_naive_dates:['2030-01-01','2030-01-02','2030-01-03']}]},
    counts:{daily_extrema_excluded_day_count:0}};
  payload.textContent=JSON.stringify(data);meta.textContent='const PATTERN_METADATA='+JSON.stringify(metadata)+';';
  document.scripts=[payload,meta];
  if(failure==='missing-metadata')document.scripts=[payload];
  if(failure==='mismatched-dates')meta.textContent='const PATTERN_METADATA={"bootstrap":{"blocks":[]}};';
  if(failure==='malformed-payload')payload.textContent='{bad json';
  if(failure==='missing-payload')document.nodes.delete('pattern-payload');
  const calls=[],errors=[],windowEvents={},window={document,innerHeight:1080,innerWidth:1920,console:{error(error){errors.push(error.message);}},
    addEventListener(name,handler){windowEvents[name]=handler;},setTimeout,clearTimeout,Plotly:{
      newPlot:async(node,traces,layout)=>{calls.push({id:node.id,points:traces[0].y.reduce((a,b)=>a+b,0),height:layout.height,styleHeight:node.style.height});return node;},
      react:async(node,traces,layout)=>{calls.push({id:node.id,points:traces[0].y.reduce((a,b)=>a+b,0),height:layout.height,styleHeight:node.style.height});return node;},relayout:async()=>{},Plots:{resize:async()=>{}}}};
  return {window,windowEvents,document,main,legacy,calls,errors,repair(){
    document.nodes.set('pattern-payload',payload);payload.textContent=JSON.stringify(data);
    meta.textContent='const PATTERN_METADATA='+JSON.stringify(metadata)+';';document.scripts=[payload,meta];
  }};
}
(async()=>{
  const results=[];
  for(const failure of ['missing-metadata','mismatched-dates','malformed-payload','missing-payload']){
    const env=environment(failure);api.install(env.window);
    await env.window.Plotly.newPlot('extrema-hours',[],{});
    const alert=env.document.getElementById('d2e-error'),root=env.document.getElementById('demo2-extrema-analysis');
    const before={hidden:alert.hidden,text:alert.textContent,calls:env.calls.length};
    env.repair();
    // Both routes must recover: a new invocation and an ordinary UI change.
    if(failure==='missing-metadata'||failure==='malformed-payload')await env.window.Plotly.newPlot('extrema-hours',[],{});
    else await env.document.getElementById('d2e-bandwidth').events.change[0]();
    const after={hidden:alert.hidden,text:alert.textContent,calls:env.calls.slice()};
    env.window.innerWidth=375;env.window.innerHeight=667;env.windowEvents.resize();
    await new Promise(resolve=>setTimeout(resolve,160));
    results.push({failure,before,after,resized:env.calls.slice(2),
      sameRoot:root===env.document.getElementById('demo2-extrema-analysis'),
      roots:env.main.children.filter(node=>node.id==='demo2-extrema-analysis').length,
      styles:env.document.head.children.length,
      handlers:env.document.getElementById('d2e-bandwidth').events.change.length,errors:env.errors.length});
  }
  console.log(JSON.stringify(results));
})().catch(error=>{console.error(error);process.exitCode=1;});
"""
        result = subprocess.run(["node", "-e", script, str(MODULE)],
                                text=True, capture_output=True, timeout=30, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)
        for value in json.loads(result.stdout):
            with self.subTest(failure=value["failure"]):
                self.assertFalse(value["before"]["hidden"])
                self.assertIn("absentes ou incohérentes", value["before"]["text"])
                self.assertEqual(value["before"]["calls"], 0)
                self.assertTrue(value["after"]["hidden"])
                self.assertEqual(value["after"]["text"], "")
                self.assertEqual(len(value["after"]["calls"]), 2)
                self.assertEqual([call["points"] for call in value["after"]["calls"]], [3, 3])
                self.assertEqual([call["height"] for call in value["after"]["calls"]], [713, 713])
                self.assertEqual([call["styleHeight"] for call in value["after"]["calls"]], ["713px", "713px"])
                self.assertEqual([call["height"] for call in value["resized"]], [414, 414])
                self.assertEqual([call["styleHeight"] for call in value["resized"]], ["414px", "414px"])
                self.assertTrue(value["sameRoot"])
                self.assertEqual((value["roots"], value["styles"], value["handlers"]), (1, 1, 1))
                self.assertEqual(value["errors"], 1)

    def test_initial_lissage_and_chart_height_follow_the_screen(self):
        result = node_result({"validate": True})
        self.assertEqual(result["defaultBandwidth"], 30)
        self.assertIn('<option value="30" selected>30 minutes</option>', result["markup"])
        self.assertIn('<option value="45">45 minutes</option>', result["markup"])
        self.assertNotIn('<option value="45" selected>', result["markup"])
        self.assertEqual(result["dimensions"], [507, 713, 760, 520, 414, 360, 558])
        self.assertIn("height:clamp(480px,66vh,760px)", result["css"])
        self.assertIn("height:clamp(360px,62vh,520px)", result["css"])


if __name__ == "__main__":
    unittest.main()
