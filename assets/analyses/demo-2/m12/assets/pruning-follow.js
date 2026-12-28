(() => {
  "use strict";
  const d=pruningFollow;
  const $=id=>document.getElementById(id);
  const el=(name,txt)=>{const n=document.createElement(name);if(txt!==undefined)n.textContent=txt;return n;};
  const date=s=>s?s.slice(0,10).split("-").reverse().join("/"):"—";
  const day=s=>Date.parse(s.slice(0,10)+"T00:00:00Z");
  const shift=(s,k)=>new Date(day(s)+86400000*k).toISOString().slice(0,10);
  const mm=(v,n=3)=>v==null?"—":v.toLocaleString("fr-FR",{minimumFractionDigits:n,maximumFractionDigits:n});
  const signed=v=>v==null?"—":(v>0?"+":"")+mm(v);
  const work=d.actual?[d.actual.start,d.actual.end]:d.scheduled;
  const frozen=d.anchor?.method==="hourly28-v1"?d.anchor:null;
  const upcoming=!d.actual, lock=d.mode.startsWith("locked")||Boolean(frozen && d.origin), fallback=d.mode.endsWith("fallback");
  const singleDay=work[0]===work[1];
  const when=singleDay?" le "+date(work[0]):" du "+date(work[0])+" au "+date(work[1]);
  const chartDates=singleDay?date(work[0]).slice(0,5):date(work[0]).slice(0,5)+"–"+date(work[1]).slice(0,5);
  const today=new Intl.DateTimeFormat("sv-SE",{timeZone:"Europe/Paris",year:"numeric",month:"2-digit",day:"2-digit"}).format(new Date());
  const waiting=upcoming&&(d.awaiting_confirmation||today>=work[0]);
  const period=waiting?"Réalisation à confirmer · dates annoncées":upcoming?"Élagage prévu":"Élagage documenté";
  const issue=d.origin?new Intl.DateTimeFormat("fr-FR",{dateStyle:"short",timeStyle:"short",timeZone:"Europe/Paris"}).format(new Date(d.origin)):"—";
  const wallStatus={planned:"À suivre après réalisation",pending:"En attente des journées complètes",no_anchor:"Référence indisponible",continuity:"Continuité instrumentale non établie",insufficient:"Jours comparables insuffisants"};
  function table(root,headers,rows,empty,caption) {
    if(!rows.length){root.replaceChildren(el("p",empty));return;}
    const sc=el("div");sc.className="follow-scroll";const t=el("table");t.className="follow-table";sc.append(t);
    if(caption)t.append(el("caption",caption));
    const hr=t.createTHead().insertRow();headers.forEach(h=>{const cell=el("th",h);cell.scope="col";hr.append(cell);});
    const body=t.createTBody();rows.forEach(row=>{const tr=body.insertRow();row.forEach((v,i)=>{const td=tr.insertCell();td.textContent=v;td.dataset.label=headers[i];});});root.replaceChildren(sc);
  }
  $("follow-fresh").textContent="Suivi publié · fissure jusqu’au "+date(d.cutoff)+" · journées complètes du mur jusqu’au "+date(d.wall_through)+".";
  $("follow-status").replaceChildren(el("strong",period+when+". "),
    document.createTextNode(upcoming?"Les dates effectives et la nature exacte des travaux seront confirmées sur le terrain.":d.actual.nature+". Le suivi ultérieur est compté depuis le dernier jour de chantier."));
  const last=d.crack.at(-1), metrics=[
    [mm(last.value_mm,2)+" mm","Dernière ouverture publiée",date(last.date)],
    [lock?"Conservée":d.mode==="missing"?"Indisponible":"Provisoire","Référence de prévision",d.origin?"Calcul du "+issue+" (Paris)":"Aucune émission conservée admissible"],
    [waiting?"À confirmer":upcoming?"À venir":String(d.post_count),"Relevés de fissure après travaux",upcoming?"À partir des dates effectives":("Depuis le "+date(shift(work[1],1)))]];
  metrics.forEach(([a,b,c])=>{const n=el("div");n.className="metric";n.append(el("strong",a),el("span",b),el("small",c));$("follow-metrics").append(n);});
  const predictedAfter=d.forecast.filter(p=>p.date>work[1]);
  const targetSummary=predictedAfter.length ? (predictedAfter.length===1?"Une cible se situe":"Les cibles se situent")+" après la fin "+(upcoming?"prévue":"documentée")+" des travaux : "+predictedAfter.map(p=>date(p.date)+" ("+mm(p.mm)+" mm)").join(", ")+".":"Aucune date cible après la fin de l’intervention.";
  $("follow-forecast-note").textContent=(d.origin?
    (lock?"Référence conservée":"Scénario provisoire")+" du "+issue+" (heure de Paris). "+targetSummary+
    (fallback?" Une émission plus récente existe mais sa copie pré-intervention manque. Le suivi utilise la dernière copie antérieure vérifiable.":""):
    "Aucune référence antérieure vérifiable n’est disponible. Les mesures de la fissure restent consultables.")+
    " Un écart à la prévision exige un relevé exactement à sa date cible.";
  const hasInterval=t=>Number.isFinite(t.lo)&&Number.isFinite(t.hi);
  table($("follow-targets"),["Date cible","Prévision (mm)","Plage 95 % (mm)","Mesure (mm)","Mesure moins prévision (mm)"],
    d.forecast.map(t=>[date(t.date),mm(t.mm),hasInterval(t)?mm(t.lo)+" à "+mm(t.hi):"Indisponible",mm(t.observed,2),signed(t.diff)]),"Aucune prévision disponible.");
  // Only translate copies for display. Keep the comparison baseline, when available,
  // fixed at zero. Never force equality across the intervention.
  function wallDisplay(rows){
    const periods=[];
    let current=null;
    for(const row of rows){
      if(row.reason==="work" || row.reason==="awaiting"){current=null;continue;}
      if(!row.local && !Number.isFinite(row.raw))continue;
      const after=Boolean(d.actual && row.date>work[1]);
      const start=row.local_start ?? null;
      if(!current || current.after!==after || current.start!==start){
        const restart=Boolean(current && current.after===after);
        const previous=periods.at(-1);
        const shared=Boolean(after && start && !previous?.after && start===previous?.start
          && d.actual.continuity==="unchanged");
        current={after,start,restart,shared,rows:[]};
        periods.push(current);
      }
      const [raw,corrected]=row.local ?? [row.raw,row.corrected];
      // The hourly offset is already included on both sides of this break.
      // Mark the next complete day without pinning its value to the previous day.
      const resumed=!row.local && row.date===frozen?.resume?{raw:true,corrected:Number.isFinite(corrected)}:{};
      current.rows.push({date:row.date,raw,corrected,resumed});
    }
    // Per series, work outwards from the reference. A missing temperature
    // must not introduce a zero, move the raw series or fill a missing day.
    for(const key of ["raw","corrected"]){
      let chain=[],lastOffset=0;
      for(const period of periods){
        if(!period.restart)chain=[];
        const points=period.rows.filter(r=>Number.isFinite(r[key]));
        if(!points.length){lastOffset=0;continue;}
        const first=points[0][key];
        if(period.shared){
          // Same sensor datum on both sides. Retain the actual change across
          // the works, and keep the gap between the two traces.
          for(const r of points)r[key]+=lastOffset;
        }else if(chain.length){
          points[0].resumed[key]=true;
          if(period.start===null){
            const offset=points[0][key]-chain.at(-1)[key];
            for(const r of chain)r[key]+=offset;
          }else{
            const offset=chain.at(-1)[key]-points[0][key];
            for(const r of points)r[key]+=offset;
          }
        }
        lastOffset=points[0][key]-first;
        chain.push(...points);
      }
    }
    return periods;
  }
  const periods=wallDisplay(d.wall);
  const wallPoints=new Map(periods.flatMap(p=>p.rows.map(r=>[r.date,r])));
  const restarts=periods.filter(p=>p.restart);
  const note=$("follow-wall-note");
  note.textContent=frozen?
    "Chaque courbe a pour zéro sa médiane figée sur "+frozen.n+" journées complètes, du "+date(frozen.start)+" au "+date(frozen.end)+". Le "+date(frozen.break_day)+" est exclu. Les mesures horaires qui encadrent la coupure servent à raccorder les deux périodes. Le cercle vide marque la première journée complète après la reprise, le "+date(frozen.resume)+". Le mouvement pendant la coupure reste inconnu.":
    d.anchor?
    "Le zéro de chaque courbe correspond à sa médiane sur "+d.anchor.n+" journées communes, du "+date(d.anchor.start)+" au "+date(d.anchor.end)+".":
    "Les 28 jours avant travaux ne fournissent pas les 14 journées comparables nécessaires pour évaluer un changement de niveau.";
  if(periods.some(p=>p.start)){
    const description=$("pruning-wall-chart").closest("section").querySelector("h2 + p");
    description.textContent="Chaque point résume 24 heures de mesures. Les pointillés montrent les variations observées sans entrer dans le calcul de l’effet de l’élagage.";
    if(!d.anchor && !periods[0].after){
      note.append(" Avant travaux, chaque courbe part de sa première valeur disponible dans la période ouverte le "+date(periods[0].start)+".");
    }
    if(restarts.length){
      const first=restarts[0].rows[0];
      const when=restarts.length===1 && first.resumed.raw && first.resumed.corrected?" le "+date(first.date):"";
      note.append(frozen?" Pour les périodes en pointillés, le raccord au dernier niveau connu est uniquement graphique.":
        " Après une remise à zéro, chaque courbe reprend au dernier niveau connu (cercle vide"+when+"). Le déplacement pendant la coupure reste inconnu.");
    }
    const firstAfter=periods.find(p=>p.after);
    if(firstAfter?.shared){
      note.append(" Le capteur a conservé le même repère pendant les travaux. L’écart entre les deux périodes reste visible.");
    }else if(firstAfter?.start){
      note.append(" Après les travaux, les pointillés ont leur propre origine. Aucun raccord ne traverse le chantier.");
    }
  }
  if(d.actual?.continuity==="unchanged" && work[0]==="2026-12-28"){
    note.append(" Selon le sens de montage confirmé par le propriétaire, une hausse de la lecture brute du comparateur S1 correspond à un déplacement relatif vers la route, une baisse à un rapprochement du bâtiment. Cette lecture inclut les effets thermiques et ne mesure pas directement la pression exercée sur le mur.");
  }
  function showSensitivity(anchor){
    const panel=el("details");panel.id="follow-sensitivity";panel.className="technical";
    const body=el("div");body.className="details-body";
    panel.append(el("summary","Le choix du raccordement change-t-il le résultat ?"),body);
    const variants=[
      ["hour","Dernière mesure horaire avant la coupure et première après la reprise (méthode retenue)"],
      ["day","Moyennes journalières du 16 et du 18 décembre"],
      ["week","Moyennes des sept jours de chaque côté"],
      ["phase","Médianes aux mêmes heures sur trois jours de chaque côté"],
      ["local","Tendances prolongées jusqu’à la coupure à partir des 14 jours avant et des 9 jours après"],
      ["short","Sans raccordement, du 18 au 26 décembre uniquement"]
    ];
    const scored=d.actual?.continuity==="unchanged"?d.milestones.filter(m=>m.wall && m.wall_status==="scored"):[];
    const intro=el("p"), box=el("div"), result=el("p");
    box.id="follow-reference-variants";result.id="follow-sensitivity-result";
    result.setAttribute("aria-live","polite");
    function compare(m){
      intro.textContent=m?
        "À J+"+m.horizon+" ("+date(m.date)+"), chaque écart correspond au niveau médian observé sur "+m.wall.days+" jours moins la référence de la ligne. Un écart positif indique un niveau supérieur à cette référence.":
        "Le graphique utilise la première ligne comme référence. Pour comparer les méthodes dans ce tableau, on prend le "+date(anchor.resume)+" comme zéro pour chaque série. Une valeur positive indique une référence plus haute que le niveau de ce jour.";
      const rows=variants.map(([id,label])=>{
        const [days,raw,corrected]=anchor.sensitivity[id];
        if(!m)return [label,days,raw,corrected];
        const [,baseRaw,baseCorrected]=anchor.sensitivity.hour;
        return [label,days,m.wall.raw+baseRaw-raw,m.wall.corrected+baseCorrected-corrected];
      });
      table(box,["Raccordement","Jours de référence","Sans correction (mm)","Avec correction (mm)"],
        rows.map(([label,days,raw,corrected])=>[label,days,signed(raw),signed(corrected)]),"",
        m?"Écart à la référence à J+"+m.horizon:"Niveaux de référence par rapport au "+date(anchor.resume));
      const uncertain=[];
      const spreads=["sans correction","avec correction"].map((name,i)=>{
        const values=rows.map(row=>row[2+i]), lo=Math.min(...values), hi=Math.max(...values);
        if(lo<=0 && hi>=0)uncertain.push(name);
        return mm(hi-lo)+" mm "+name;
      });
      result.textContent="Sur ces six scénarios, l’écart entre les deux extrêmes atteint "+spreads.join(" et ")+". "+
        (!m?"Si le signe de la variation après travaux dépend de la référence choisie, on ne pourra pas conclure à une hausse ou à une baisse.":
          uncertain.length?"Le signe de la variation reste incertain "+uncertain.join(" et ")+". Le choix de la référence empêche de conclure à une hausse ou à une baisse.":
          "Dans chaque série, toutes les méthodes donnent le même signe. Ce constat ne suffit pas à attribuer un changement à l’élagage.");
    }
    if(scored.length){
      const filter=el("div"), label=el("label","Comparaison"), select=el("select");
      filter.className="chart-filter";select.id="follow-sensitivity-range";label.htmlFor=select.id;
      select.add(new Option("Références avant travaux",""));
      for(const m of scored)select.add(new Option("Écart à J+"+m.horizon+" · "+date(m.date),String(m.horizon)));
      select.addEventListener("change",()=>compare(scored.find(m=>String(m.horizon)===select.value)));
      filter.append(label,select);body.append(filter);
    }
    body.append(intro,box,result);compare();note.after(panel);
  }
  if(frozen)showSensitivity(frozen);
  const wallSelect=$("follow-wall-date");
  d.wall.forEach(r=>wallSelect.add(new Option(date(r.date),r.date)));if(d.wall.length)wallSelect.value=d.wall.at(-1).date;
  function showDay(){
    const r=d.wall.find(w=>w.date===wallSelect.value);
    const out=$("follow-wall-readout");
    if(!r){out.textContent="Aucune journée disponible.";return;}
    const point=wallPoints.get(r.date);
    if(!point){
      const why=r.reason==="work"?"travaux":r.reason==="awaiting"?"réalisation et continuité à confirmer":"référence instrumentale indisponible";
      out.textContent="Journée exclue de la comparaison ("+why+").";
      if(r.native)out.append(" Lecture du capteur dans son propre repère, sans raccord graphique, "+mm(r.native[0])+" mm sans correction"+(r.native[1]==null?".":" et "+mm(r.native[1])+" mm avec correction."));
      return;
    }
    const pair=(raw,corrected)=>signed(raw)+" mm sans correction, "+(corrected==null?"correction thermique indisponible":signed(corrected)+" mm avec correction")+".";
    out.textContent="Sur le graphique, "+pair(point.raw,point.corrected);
    if(point.resumed.raw || point.resumed.corrected)out.append(r.date===frozen?.resume?
      " Reprise après coupure. On rapproche les mesures horaires qui encadrent la coupure. Les niveaux des deux journées complètes peuvent donc différer.":
      " Reprise après coupure. Le raccord est uniquement graphique.");
    if(r.local && (point.raw!==r.local[0] || point.corrected!==r.local[1])){
      out.append(" Dans la période ouverte le "+date(r.local_start)+", la variation depuis la première valeur disponible de chaque série est de "+pair(...r.local));
    }
  }
  showDay();wallSelect.addEventListener("change",showDay);
  $("follow-calendar-copy").textContent=(upcoming?"Les dates du tableau supposent que le chantier se termine le "+date(work[1])+". Elles seront recalées sur la fin réelle. ":"Les dates sont comptées depuis la fin documentée de l’intervention. ")+
    (d.base_crack?"Pour la variation de fissure, la référence conservée avant travaux est de "+mm(d.base_crack.mm,2)+" mm au "+date(d.base_crack.date)+". ":"")+
    ((d.base_crack && d.latest_pre && d.base_crack.date!==d.latest_pre.date)?"Le dernier relevé antérieur retrouvé est celui du "+date(d.latest_pre.date)+" ("+mm(d.latest_pre.mm,2)+" mm). ":"")+
    "Aux jalons J+28 et J+84, la dernière colonne donne aussi la première visite réellement effectuée dans les sept jours à partir de la date cible. Le mur est comparé sur des fenêtres de sept jours. Un tiret indique une valeur indisponible.";
  table($("follow-milestones"),["Échéance","Date "+(upcoming?"indicative":"cible"),"Fissure mesurée (mm)","Écart au niveau avant (mm)","Écart à la prévision (mm)","Mur sur 7 jours","Visite des jalons J+28 et J+84"],
    d.milestones.map(m=>["J+"+m.horizon,date(m.date),mm(m.measured,2),signed(m.change),signed(m.difference),m.wall?
    signed(m.wall.raw)+" mm sans correction, "+signed(m.wall.corrected)+" mm avec correction ("+m.wall.days+" jours)":wallStatus[m.wall_status],m.nearby?date(m.nearby.date)+" (+"+m.nearby.delay+" j) · "+mm(m.nearby.measured,2)+" mm · écart avant "+signed(m.nearby.change)+" mm":m.horizon>=28?"Aucune visite disponible dans la fenêtre":"—"]));
  function visits(id,rows) {table($(id),["Date du relevé","Ouverture (mm)","Écart au niveau avant (mm)","Écart à la prévision (mm)"],
    rows.map(r=>[date(r.date),mm(r.measured,2),signed(r.change),signed(r.difference)]),upcoming?"Le décompte commencera après la fin réelle du chantier.":"Aucun relevé après la fin documentée du chantier.");}
  visits("follow-first",d.first);visits("follow-all",d.post_visits);
  $("follow-slope").textContent="Pour suivre la tendance, on compare les pentes médianes entre paires de visites durant les huit semaines précédant le début et de J+28 à J+84 après la fin. Il faut quatre visites réparties sur au moins 28 jours dans chaque fenêtre. Avant : "+
    (d.slopes.before.value==null?"historique insuffisant":signed(d.slopes.before.value)+" mm par 28 jours ("+d.slopes.before.n+" visites du "+date(d.slopes.before.first)+" au "+date(d.slopes.before.last)+")")+
    ". Après : "+(d.slopes.after.value==null?"en attente d’un recul suffisant":(d.slopes.after.complete?"fenêtre close, ":"estimation provisoire en cours de fenêtre, ")+signed(d.slopes.after.value)+" mm par 28 jours ("+d.slopes.after.n+" visites du "+date(d.slopes.after.first)+" au "+date(d.slopes.after.last)+")")+".";
  $("follow-takeaway").textContent=!upcoming && !d.post_count && !d.wall.some(r=>r.date>work[1] && r.raw!=null)?
    "Le jour des travaux est exclu des comparaisons. Les premières mesures des jours suivants permettront de rechercher un changement durable du mur ou de la fissure.":waiting?"Le calendrier annoncé est atteint. Le suivi attend la confirmation des dates et du montage. Les mesures de la fissure et les lectures du capteur dans son propre repère restent consultables.":upcoming?"Les mesures décrivent pour le moment la situation avant l’élagage. La chronologie permettra de rechercher un changement durable de niveau ou de pente après l’intervention.":
    "Les mesures postérieures renseignent l’évolution observée. La météo, le mouvement propre de la fissure et les changements du capteur restent des explications possibles.";
  if(!window.Plotly)return;
  const rawCol="#416f9f", corrCol="#087f86", crackCol="#153f68", amber="#a65c00";
  const month=s=>new Intl.DateTimeFormat("fr-FR",{month:"short", year:"2-digit",timeZone:"UTC"}).format(new Date(day(s)));
  function lineValues(rows,key,label,color){
    const x=[],y=[],text=[];rows.forEach((r,i)=>{
      if(i && r.date!==shift(rows[i-1].date,1)){x.push(null);y.push(null);text.push("");}
      x.push(r.date);y.push(r[key]);text.push(date(r.date)+" UTC<br>"+label+" : "+signed(r[key])+" mm"+(r.resumed[key]?"<br>Reprise après coupure":""));
    });return {x,y,text,type:"scatter",mode:"lines+markers",line:{color,width:2},marker:{color,size:4},name:label,hovertemplate:"%{text}<extra></extra>"};
  }
  const charts=[$("pruning-crack-chart"),$("pruning-wall-chart")];
  function layout(chart,label,manual) {
    const compact=chart.clientWidth<600;
    const finish=[shift(work[1],Number($("follow-range").value)+4),shift(d.cutoff,3),shift(d.wall_through||d.cutoff,3)].sort().at(-1);
    const start=d.left, tick=(day(finish)-day(start))/86400000>155?(compact?55:28):(compact?35:18);
    const fraction=(day(work[0])-day(start))/(day(finish)-day(start));
    const noteAnchor=fraction>.65?"right":fraction<.30?"left":"center";
    const ticks=[];for(let s=shift(start,6);s<=finish;s=shift(s,tick))ticks.push(s);
    return {width:chart.clientWidth,height:compact?325:380,margin:{l:compact?48:62,r:compact?12:22,t:50,b:42},
      showlegend:false,hovermode:"closest",dragmode:false,paper_bgcolor:"#fff",plot_bgcolor:"#e5ecf6",font:{family:"system-ui, sans-serif",color:"#304b5d"},separators:", ",
      xaxis:{type:"date",range:[start,finish],tickvals:ticks,ticktext:ticks.map(s=>compact?date(s).slice(0,5):date(s)),gridcolor:"white",fixedrange:true},
      yaxis:{title:{text:"mm"},gridcolor:"white",zerolinecolor:"#788b96",fixedrange:true,automargin:true},
      shapes:[{type:"rect",xref:"x",yref:"paper",x0:work[0],x1:shift(work[1],1),y0:0,y1:1,layer:"below",fillcolor:"rgba(210,144,36,0.22)",line:{color:"#966208",width:1,dash:upcoming?"dot":"solid"}}],
      annotations:[{xref:"x",yref:"paper",x:work[0],y:1.04,showarrow:false,xanchor:noteAnchor,yanchor:"bottom",
        text:(waiting?"Dates annoncées":upcoming?"Élagage prévu":"Élagage réalisé")+" · "+chartDates,font:{size:compact?10:12,color:"#76500c"}}],
      hoverlabel:{bgcolor:"#fff",font:{color:"#153f68"}}};
  }
  function draw(){
    const view=$("follow-mode").value;
    $("follow-key-raw").hidden=view==="corrected";$("follow-key-corrected").hidden=view==="raw";
    const m=d.crack, forecast=d.forecast;
    const observed={type:"scatter",x:m.map(r=>r.date),y:m.map(r=>r.value_mm),mode:"markers",marker:{color:crackCol,size:8},
      text:m.map(r=>date(r.date)+" · mesure "+mm(r.value_mm,2)+" mm"),hovertemplate:"%{text}<extra></extra>"};
    const predicted={type:"scatter",x:forecast.map(r=>r.date),y:forecast.map(r=>r.mm),mode:"markers",marker:{color:amber,size:9,symbol:"diamond"},
      text:forecast.map(r=>date(r.date)+" · prévision "+mm(r.mm)+" mm<br>"+(hasInterval(r)?"Plage à 95 % : "+mm(r.lo)+" à "+mm(r.hi)+" mm":"Plage indisponible")),hovertemplate:"%{text}<extra></extra>"};
    const bounded=forecast.filter(hasInterval);
    const intervals={type:"scatter",mode:"markers",x:bounded.map(r=>r.date),y:bounded.map(r=>r.mm),marker:{size:1,opacity:0},hoverinfo:"skip",
      error_y:{type:"data",symmetric:false,color:amber,thickness:1.6,width:4,array:bounded.map(r=>r.hi-r.mm),arrayminus:bounded.map(r=>r.mm-r.lo)}};
    const opt={responsive:false,displayModeBar:false,scrollZoom:false,displaylogo:false};
    const wall=[];
    for(const period of periods){
      for(const [key,label,color] of [["raw","Sans correction",rawCol],["corrected","Avec correction",corrCol]]){
        if(view!=="both" && view!==key)continue;
        const trace=lineValues(period.rows,key,label,color);
        if(period.start)trace.line.dash="dot";
        trace.marker.symbol=trace.x.map(x=>wallPoints.get(x)?.resumed[key]?"circle-open":period.start?"diamond":"circle");
        trace.marker.size=trace.x.map(x=>wallPoints.get(x)?.resumed[key]?8:4);
        wall.push(trace);
      }
    }
    return Promise.all([Plotly.react(charts[0],[observed,intervals,predicted],layout(charts[0],"fissure",true),opt),Plotly.react(charts[1],wall,layout(charts[1],"mur",false),opt)]);
  }
  let drawing=false,dirty=false;
  async function render(){dirty=true;if(drawing)return;drawing=true;try{while(dirty){dirty=false;await draw();}}finally{drawing=false;}}
  $("follow-mode").addEventListener("change",render);$("follow-range").addEventListener("change",render);
  let width=charts[0].clientWidth;new ResizeObserver(()=>{if(charts[0].clientWidth!==width){width=charts[0].clientWidth;render();}}).observe(charts[0]);render();
})();
