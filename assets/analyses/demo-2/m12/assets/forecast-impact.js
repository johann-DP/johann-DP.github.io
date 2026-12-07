/* Keep the edition date of the two scientific checks, update counts from the displayed package. */
(() => {
  "use strict";
  if (document.body.dataset.page !== "forecast" || !window.M12Live) return;
  const refresh = window.M12Live.refresh;
  const label = (id, value) => {const e = document.getElementById(id); if (e) e.textContent = value;};
  const day = new Intl.DateTimeFormat("fr-FR", {day:"numeric",month:"long",year:"numeric",timeZone:"Europe/Paris"});
  const bounds = row => Number.isFinite(row.lower95_mm) && Number.isFinite(row.upper95_mm);
  window.M12Live.refresh = async (page, data) => {
    const panels = data.historical_comparison?.panels || [];
    const sim = data.simulation || {};
    const recorded = sim.method_id === "stage3-m11-causal-v1" && Boolean(sim.issued_at);
    if (recorded) {
      // The public package retains legacy prose. Correct the displayed download metadata too.
      data.interpretation = "Prévision horodatée à son calcul. Les essais chronologiques historiques sont reconstitués.";
      data.provenance = "Relevés de fissure et sortie enregistrée du calcul. Les vérifications rétrospectives sont distinctes.";
      const rules = data.historical_comparison?.selection_rule;
      if (rules && panels.length) {
        const counts = panels.map(p => p.rows.filter(bounds).length);
        delete rules.interval_targets_per_panel;
        rules.interval_targets_by_horizon = Object.fromEntries(panels.map((p,i) => [p.horizon,counts[i]]));
      }
    }
    const display = await refresh(page, data);
    if (recorded) {
      label("issue-date-caption", "Enregistrée le " + day.format(new Date(sim.issued_at)));
      label("issue-targets", String(sim.targets.length));
    } else {
      label("issue-date-caption", "Simulation reconstruite après coup");
      label("issue-targets", String((sim.targets || []).length));
    }
    if (panels.length) {
      const dates = new Set(panels.flatMap(p => p.rows.map(r => r.target_date)));
      const perPanel = panels.map(p => p.horizon_label + " : " + p.rows.length + " essais, dont " + p.rows.filter(bounds).length + " avec une plage");
      label("historical-periods", perPanel.join(" · ") + ". Les horizons partagent certaines dates. Ensemble, ils couvrent " + dates.size + " dates de mesure distinctes.");
    }
    return display;
  };
})();
