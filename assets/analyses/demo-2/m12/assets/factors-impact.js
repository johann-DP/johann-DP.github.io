/* Keep the summary and the plotted cohort tied to the same numerical response. */
(() => {
  "use strict";
  const set = (id, value) => {
    const node = document.getElementById(id);
    if (node) node.textContent = value;
  };
  const decimal = (n, precision) => n.toLocaleString("fr-FR", {
    minimumFractionDigits:precision, maximumFractionDigits:precision
  });
  const asOf = d => new Date(d + "T12:00:00Z").toLocaleDateString("fr-FR", {
    day:"numeric", month:"long", year:"numeric", timeZone:"Europe/Paris"
  });
  function sync(data) {
    const global = data.global_test;
    const valid = data.contrasts.filter(r => r.simultaneous_95_mm?.status === "ESTIMABLE");
    const total = data.contrasts.length;
    const unavailable = total - valid.length;
    if (valid.length !== global.estimable_contrasts || total !== global.contrast_universe) return;
    const sizes = [...new Set(data.contrasts.map(r => r.n))].sort((a,b)=>a-b);
    const nText = sizes.length===1 ? String(sizes[0]) : sizes[0] + " à " + sizes.at(-1);
    const allIncludeZero = valid.length > 0 && valid.every(r =>
      r.simultaneous_95_mm.lower <= 0 && r.simultaneous_95_mm.upper >= 0);
    set("factor-count",total);
    set("factor-targets",nText);
    set("factor-support-text","Le nombre de mesures de fissure communes aux deux modèles est de "+nText+" par comparaison. Plusieurs modèles réutilisent les mêmes mesures.");
    set("factor-limits",valid.length+" plages d’incertitude calculables sur "+total);
    set("factor-result-text",(allIncludeZero ? "Les "+valid.length+" plages calculables contiennent zéro." : "Les plages donnent les gains compatibles avec l’incertitude d’ensemble.")+
      " Pour "+unavailable+" autres comparaisons, l’incertitude ne peut pas être chiffrée.");
    set("factor-date","Calcul d’ensemble arrêté au "+asOf(data.analysis_cutoff)+".");
    const p = global.p_value;
    set("factor-p",Number.isFinite(p)?decimal(p,3):"Indisponible");
    set("factor-pmeaning", Number.isFinite(p)
      ? "Pour les "+valid.length+" comparaisons dont la plage est calculable, le test global donne p = "+decimal(p,3)+". Si les ajouts ne changeaient pas l’erreur, une différence au moins aussi marquée, dans un sens ou dans l’autre, sur l’ensemble testé surviendrait dans environ "+Math.round(p*100)+" % des répétitions du test."
      : "L’effectif de ce lot ne permet pas de calculer le test global.");
  }
  const original = window.M12Live;
  if (original) window.M12Live = {...original, async refresh(page,data) {
    if (page === "factors") {
      const valid = data.contrasts.filter(r => r.simultaneous_95_mm?.status === "ESTIMABLE");
      const atZero = valid.filter(r => r.simultaneous_95_mm.lower <= 0 && r.simultaneous_95_mm.upper >= 0);
      data.limitations[0] = valid.length + " plages simultanées sont calculables, dont " + atZero.length + " contiennent zéro.";
      data.provenance = "Comparaisons chronologiques des facteurs et variations de fissure mesurées jusqu’au " + asOf(data.analysis_cutoff) + ".";
    }
    const out = await original.refresh(page,data);
    if (page==="factors") sync(out);
    return out;
  }};
})();
