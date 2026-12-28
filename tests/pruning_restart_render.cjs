// Feed controlled daily rows to the real page, without a network or a plotting library.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const assets = "assets/analyses/demo-2/m12/assets/";
const script = fs.readFileSync(process.argv[2] || assets+"pruning-follow.js","utf8");
const fixture = vm.runInNewContext(fs.readFileSync(assets+"pruning-follow-data.js","utf8")+";pruningFollow");

class Element {
  constructor(){this.children=[];this.dataset={};this.handlers={};this.clientWidth=1000;}
  set textContent(value){this.children=[String(value)];}
  get textContent(){return this.children.map(x=>x.textContent??x).join("");}
  add(option){this.append(option);} append(...items){this.children.push(...items);}
  after(sibling){this.next=sibling;}
  find(id){return this.id===id?this:this.children.map(c=>c.find?.(id)).find(Boolean);}
  setAttribute(name,value){this[name]=value;}
  addEventListener(event,fn){this.handlers[event]=fn;}
  replaceChildren(...items){this.children=items;} querySelector(){return this;} closest(){return this;}
  child(){const item=new Element();this.append(item);return item;}
  createTHead(){return this.child();} createTBody(){return this.child();} insertRow(){return this.child();}
  insertCell(){return this.child();}
}

const date=n=>"2026-12-"+String(n).padStart(2,"0");
const local=(n,start,a,b)=>({date:date(n),local_start:date(start),local:[a,b],
  native:[-1883+a,b==null?null:-1884+b],raw:null,corrected:null,reason:"continuity"});
const reference=(n,raw,corrected)=>({date:date(n),raw,corrected,reason:null,native:null});
function render(wall,{mode="both",actual=null,anchor=null,milestones=[]}={}){
  const pruningFollow={...fixture,wall,actual,anchor,milestones,scheduled:[date(28),date(29)],
    mode:"provisional",origin:"2026-12-27T11:23:17+00:00"};
  const source=JSON.stringify(pruningFollow);
  const elements=new Map(), get=id=>{
    if(!elements.has(id))elements.set(id,new Element());
    return elements.get(id);
  };
  get("follow-mode").value=mode;
  get("follow-range").value="28";
  let traces=[],layout;
  const Plotly={react(chart,data,options){if(chart===get("pruning-wall-chart")){traces=data;layout=options;}}};
  vm.runInNewContext(script,{pruningFollow,window:{Plotly},Plotly,Option:Element,
    document:{getElementById:get,createElement:()=>new Element(),createTextNode:s=>s},
    ResizeObserver:class {observe(){}}});
  assert.equal(JSON.stringify(pruningFollow),source);
  function point(day,key){
    const t=traces.findLast(t=>t.name.startsWith(key==="raw"?"Sans":"Avec") && t.x.includes(date(day)));
    if(!t)return undefined;
    const i=t.x.indexOf(date(day));
    return {y:t.y[i],symbol:t.marker.symbol?.[i],text:t.text[i]};
  }
  function detail(day){
    const box=get("follow-wall-date");
    box.value=date(day);box.handlers.change();
    return get("follow-wall-readout").textContent;
  }
  return {point,detail,traces,layout,get,panel:get("follow-wall-note").next};
}
// Rounded illustrative fixture, an unobserved day, two resets and a weather gap.
const rows=[local(16,1,.012,-1.169),local(18,18,0,0),local(19,18,-.175,null),
  local(21,18,-.326,-.081),local(22,22,0,0),local(23,22,.125,.25)];
const near=(x,y)=>assert.ok(Math.abs(x-y)<1e-10, x+" != "+y);
for(const mode of ["raw","corrected","both"]){
  const {point,detail,traces}=render(rows,{mode});
  for(const [key,base,delta,extra] of [["raw",.012,-.326,.125],["corrected",-1.169,-.081,.25]]){
    assert.equal(point(17,key),undefined);
    if(mode!=="both" && mode!==key){assert.equal(point(18,key),undefined);continue;}
    near(point(16,key).y,base);
    near(point(18,key).y,base);
    assert.equal(point(18,key).symbol,"circle-open");
    assert.match(point(18,key).text,/Reprise après coupure/);
    near(point(21,key).y,base+delta);
    near(point(22,key).y,base+delta);
    near(point(23,key).y,base+delta+extra);
    assert.equal(point(23,key).symbol,"diamond");
  }
  assert.ok(traces.some(t=>t.x.includes(date(19)) && t.x.includes(null)));
  assert.match(detail(18),/0,012.*-1,169/);
  assert.doesNotMatch(detail(18),/883|884/);
  assert.match(detail(21),/-0,314.*-1,250.*18\/12\/2026/);
  if(mode!=="raw")assert.equal(point(19,"corrected").y,null);
}
// A valid median always wins. The two series resume on their own first usable day.
const anchor={start:date(1),end:date(28),n:16};
const anchored=render([local(10,1,1,2),local(11,1,1.5,2.25),reference(13,3,null),
  reference(14,3.5,4),local(16,16,0,0)],{anchor});
near(anchored.point(10,"raw").y,2.5);
near(anchored.point(11,"corrected").y,4);
near(anchored.point(13,"raw").y,3);
assert.equal(anchored.point(13,"corrected").y,null);
assert.equal(anchored.point(14,"raw").symbol,"circle");
assert.equal(anchored.point(14,"corrected").symbol,"circle-open");
near(anchored.point(16,"raw").y,3.5);
const delayed=render([local(16,1,.5,-1),local(18,18,0,null),local(19,18,.125,0)]);
near(delayed.point(18,"raw").y,.5);
assert.equal(delayed.point(18,"corrected").y,null);
near(delayed.point(19,"corrected").y,-1);
assert.equal(delayed.point(19,"corrected").symbol,"circle-open");
assert.equal(delayed.point(19,"raw").symbol,"diamond");
// No artificial movement cancellation across the intervention, even with no recorded work days.
const actual={start:date(28),end:date(29),nature:"test",continuity:"unknown"};
for(const middle of [[],[{date:date(28),reason:"work",native:[0,0]}]]){
  const split=render([local(26,18,1,2),...middle,local(30,30,0,0),local(31,30,3,4)],{actual});
  near(split.point(30,"raw").y,0);
  near(split.point(31,"corrected").y,4);
  assert.doesNotMatch(split.point(30,"corrected").text,/Reprise/);
  assert.equal(split.point(28,"raw"),undefined);
}
const confirmed=render([reference(26,1,2),reference(30,3,4)],
  {actual:{...actual,continuity:"unchanged"},anchor});
near(confirmed.point(30,"raw").y,3);
near(confirmed.point(30,"corrected").y,4);
// With no median, an unchanged instrument may still retain the same local datum.
// Carry its existing offset, never pin the first post-work value to the previous level.
const uninterrupted=render([local(16,1,.5,-1),local(18,18,0,0),local(26,18,.25,-.25),
  {date:date(28),reason:"work",native:[0,0]},local(30,18,.625,-.5),local(31,31,0,0)],
  {actual:{...actual,continuity:"unchanged"}});
near(uninterrupted.point(30,"raw").y,1.125);
near(uninterrupted.point(30,"corrected").y,-1.5);
near(uninterrupted.point(31,"corrected").y,-1.5);
assert.doesNotMatch(uninterrupted.point(30,"raw").text,/Reprise/);
assert.equal(uninterrupted.point(28,"raw"),undefined);
assert.equal(render([{date:date(28),reason:"awaiting",native:[0,0]}]).traces.length,0);

// Two independently centred series. The hourly alignment must not become
// an equality between daily medians, or a segment drawn across the missing day.
const frozen={start:"2026-11-28",end:date(26),n:28,method:"hourly28-v1",
  break_day:date(17),resume:date(18),sensitivity:{
    hour:[28,.040,.010],day:[28,0,.020],week:[28,.150,.080],
    phase:[28,.060,.045],local:[28,.030,.002],short:[9,-.105,-.095]}};
const fixed=[reference(16,.002,-.018),reference(18,-.040,-.010),reference(26,.105,.130)];
assert.equal(anchored.panel,undefined);
for(const mode of ["raw","corrected","both"]){
  const {point,detail,traces,get,panel}=render(fixed,{mode,anchor:frozen});
  for(const [key,before,resume] of [["raw",.002,-.040],["corrected",-.018,-.010]]){
    if(mode!=="both" && mode!==key){assert.equal(point(18,key),undefined);continue;}
    near(point(16,key).y,before);
    assert.equal(point(17,key),undefined);
    near(point(18,key).y,resume);
    assert.equal(point(18,key).symbol,"circle-open");
    assert.match(point(18,key).text,/Reprise après coupure/);
  }
  assert.ok(traces.every(t=>t.x[1]===null && t.y[1]===null && !t.line.dash));
  assert.match(detail(18),/Reprise après coupure/);
  assert.doesNotMatch(detail(18),/uniquement graphique/);
  assert.match(get("follow-wall-note").textContent,/28.*28\/11\/2026.*26\/12\/2026.*17\/12/);
  assert.doesNotMatch(get("follow-forecast-note").textContent+get("follow-metrics").textContent,/provisoire/i);
  assert.match(panel.find("follow-reference-variants").textContent,/28\+0,040\+0,010.*9-0,105-0,095/);
  assert.equal(panel.find("follow-sensitivity-range"),undefined);
}
const milestones=[{horizon:7,date:"2027-01-05",wall_status:"scored",wall:{days:7,raw:.070,corrected:.125}},
  {horizon:14,date:"2027-01-12",wall_status:"pending",wall:null}];
const scored=render(fixed,{actual:{...actual,continuity:"unchanged"},anchor:frozen,milestones});
const view=scored.panel.find("follow-sensitivity-range");
view.value="7";view.handlers.change();
const variants=scored.panel.find("follow-reference-variants");
assert.match(variants.textContent,/28\+0,070\+0,125.*28-0,040\+0,055.*9\+0,215\+0,230/);
assert.match(scored.panel.find("follow-sensitivity-result").textContent,/signe.*sans correction/i);
view.value="";view.handlers.change();
assert.match(variants.textContent,/28\+0,040\+0,010/);
assert.equal(render(fixed,{anchor:frozen,milestones}).panel.find("follow-sensitivity-range"),undefined);
assert.equal(render(fixed,{actual,anchor:frozen,milestones}).panel.find("follow-sensitivity-range"),undefined);
const later=render([...fixed,{date:date(28),reason:"work",native:[0,0]},local(30,30,0,0),local(31,30,.2,-.4)],
  {actual,anchor:frozen});
near(later.point(16,"corrected").y,-.018);
near(later.point(18,"corrected").y,-.010);
assert.equal(later.point(28,"raw"),undefined);
near(later.point(30,"raw").y,0);
near(later.point(31,"corrected").y,-.4);

// Un chantier sur une journée garde toute sa bande calendaire avec un seul libellé.
const single=render([reference(26,1,2)],{actual:{...actual,end:date(28),continuity:"unchanged"},anchor});
assert.ok(single.get("follow-status").textContent.startsWith("Élagage documenté le 28/12/2026. "));
assert.equal(single.layout.annotations[0].text,"Élagage réalisé · 28/12");
assert.equal(single.layout.shapes[0].x0,date(28));
assert.equal(single.layout.shapes[0].x1,date(29));
assert.match(single.get("follow-wall-note").textContent,/hausse.*vers la route.*baisse.*rapprochement du bâtiment/);
assert.match(confirmed.get("follow-status").textContent,/du 28.12.2026 au 29.12.2026/);
assert.equal(confirmed.layout.annotations[0].text,"Élagage réalisé · 28/12–29/12");
