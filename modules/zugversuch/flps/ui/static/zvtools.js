"use strict";
/* Erweiterung der Zugversuch-Seite: Auswertung nach ISO 6892-1 (Rp, Rt, ReH/ReL, Z, n), Protokoll mit Rückgängig,
   Serienstatistik, direkter CSV-Import. Nutzt die globalen Funktionen der Seite (S, api, flash, dialog, f, num ...) erst beim
   Aufruf, daher darf diese Datei vor dem Seitenskript geladen werden. Alle Texte deutsch und englisch (LabCore.L). */
(function (g) {
  if (!g.LabCore) return;
  const { L, esc } = LabCore;
  const $ = (s, el) => (el || document).querySelector(s);
  const fm = (v, dec, unit) => (v === null || v === undefined || !isFinite(v) ? "–" : LabCore.num.fmt(Number(v), { dec, minus: true }) + (unit ? " " + unit : ""));
  const get = (el) => LabCore.num.parse(el.value);
  const ZVX = { picking: null };
  g.ZVX = ZVX;

  // ------------------------------------------------------------------------ Maske: Auswertung und Angaben nach dem Bruch
  const MASK = () => `
  <details class="lab-fold" data-fold="iso"><summary><span>${esc(L("Auswertung nach ISO 6892-1", "Evaluation after ISO 6892-1"))}</span> <span class="small" id="zvIsoSum"></span></summary>
    <div class="row2">
      <div><label for="zvRpOff">${esc(L("Dehngrenze Rp bei [% Dehnung]", "Proof strength Rp at [% strain]"))}</label><input id="zvRpOff" type="text" inputmode="decimal"></div>
      <div><label for="zvRt">${esc(L("Rt bei [% Gesamtdehnung]", "Rt at [% total strain]"))}</label><input id="zvRt" type="text" inputmode="decimal"></div>
    </div>
    <label for="zvFall">${esc(L("Bruch beim ersten Punkt nach Fmax unter [% von Fmax]", "Fracture at the first point after Fmax below [% of Fmax]"))}</label>
    <input id="zvFall" type="text" inputmode="decimal" placeholder="${esc(L("leer: Sprung unter „Bruch unten“", "empty: jump below “break lower”"))}">
    <label for="zvModM">${esc(L("Modul bestimmen aus", "Determine the modulus from"))}</label>
    <select id="zvModM">
      <option value="steepest">${esc(L("steilstem Fenster (Standard)", "steepest window (default)"))}</option>
      <option value="stress">${esc(L("Spannungsbereich [% von Rm]", "stress range [% of Rm]"))}</option>
      <option value="strain">${esc(L("Dehnungsbereich [% Dehnung]", "strain range [% strain]"))}</option>
    </select>
    <div class="row2" id="zvModR" hidden>
      <div><label for="zvModLo" id="zvModLoL">von</label><input id="zvModLo" type="text" inputmode="decimal"></div>
      <div><label for="zvModHi" id="zvModHiL">bis</label><input id="zvModHi" type="text" inputmode="decimal"></div>
    </div>
    <label for="zvComp">${esc(L("Nachgiebigkeit des Aufbaus [mm/kN]", "Compliance of the set-up [mm/kN]"))}</label>
    <input id="zvComp" type="text" inputmode="decimal" placeholder="${esc(L("leer: keine Korrektur", "empty: no correction"))}">
    <div class="small">${esc(L("Wird von der Verlängerung abgezogen (Weg minus Kraft mal Nachgiebigkeit). Wert aus einer Messung ohne Probe oder dem Gerätehandbuch; die Rp bleibt scheinbar, solange der Weg nicht an der Probe gemessen wird.", "Subtracted from the extension (displacement minus force times compliance). Value from a test without specimen or the machine manual; Rp stays apparent as long as the displacement is not measured on the specimen."))}</div>
    <div class="row2">
      <div><label for="zvNlo">${esc(L("n ab wahrer plast. Dehnung [%]", "n from true plastic strain [%]"))}</label><input id="zvNlo" type="text" inputmode="decimal" placeholder="5"></div>
      <div><label for="zvNhi">${esc(L("bis [%]", "to [%]"))}</label><input id="zvNhi" type="text" inputmode="decimal" placeholder="${esc(L("Höchstkraft", "max. force"))}"></div>
    </div>
  </details>
  <details class="lab-fold" data-fold="after"><summary><span>${esc(L("Nach dem Bruch: Z und Lu", "After fracture: Z and Lu"))}</span> <span class="small" id="zvAfterSum"></span></summary>
    <div class="small">${esc(L("Von Hand an der gebrochenen Probe gemessen; nur nötig für die Brucheinschnürung Z und die Bruchdehnung aus Lu.", "Measured by hand on the broken specimen; only needed for the reduction of area Z and the elongation from Lu."))}</div>
    <div id="zvAfRect" class="row2"><div><label for="zvFb">${esc(L("Stegbreite bu [mm]", "Width bu [mm]"))}</label><input id="zvFb" type="text" inputmode="decimal"></div>
      <div><label for="zvFh">${esc(L("Dicke hu [mm]", "Thickness hu [mm]"))}</label><input id="zvFh" type="text" inputmode="decimal"></div></div>
    <div id="zvAfRound"><label for="zvFd">${esc(L("Durchmesser du [mm]", "Diameter du [mm]"))}</label><input id="zvFd" type="text" inputmode="decimal"></div>
    <label for="zvSu">${esc(L("oder Querschnitt Su direkt [mm²]", "or cross-section Su directly [mm²]"))}</label><input id="zvSu" type="text" inputmode="decimal">
    <label for="zvLu">${esc(L("Messlänge nach dem Bruch Lu [mm]", "Gauge length after fracture Lu [mm]"))}</label><input id="zvLu" type="text" inputmode="decimal">
  </details>
  <details class="lab-fold" data-fold="rval" id="zvRFold"><summary><span>${esc(L("r-Wert (Flachprobe)", "r value (flat specimen)"))}</span> <span class="small" id="zvRSum"></span></summary>
    <div class="small">${esc(L("Plastisches Dehnungsverhältnis r = ln(b/b₀) / ln(t/t₀) nach ISO 10113 (Definition nicht am Original geprüft). Breite und Messlänge von Hand nach dem Versuch messen, bei einer Dehnung im Bereich der gleichmässigen Dehnung; b₀, t₀ und L₀ stehen oben bei der Probe. Ohne Dickenmessung folgt die Dickendehnung aus der Volumenkonstanz. Erscheint nur, wenn Werte eingegeben sind.", "Plastic strain ratio r = ln(b/b₀) / ln(t/t₀) after ISO 10113 (definition not checked against the original). Measure width and gauge length by hand after the test, at a strain within the uniform elongation; b₀, t₀ and L₀ are the specimen values above. Without a thickness measurement the thickness strain follows from constancy of volume. Appears only when values are entered."))}</div>
    <div class="row2">
      <div><label for="zvRw">${esc(L("Breite nach dem Versuch b [mm]", "Width after the test b [mm]"))}</label><input id="zvRw" type="text" inputmode="decimal"></div>
      <div><label for="zvRl">${esc(L("Messlänge nach dem Versuch L [mm]", "Gauge length after the test L [mm]"))}</label><input id="zvRl" type="text" inputmode="decimal"></div>
    </div>
    <label for="zvRh">${esc(L("oder Dicke nach dem Versuch t [mm] (statt der Länge)", "or thickness after the test t [mm] (instead of the length)"))}</label><input id="zvRh" type="text" inputmode="decimal">
  </details>`;

  const MASK_FIELDS = [["zvRpOff", "rp_offset_pct", 0.2], ["zvRt", "rt_strain_pct", 0.5], ["zvFall", "break_fall_pct", null],
    ["zvComp", "compliance_mm_kn", null], ["zvNlo", "n_lo_pct", null], ["zvNhi", "n_hi_pct", null], ["zvFb", "final_width_mm", null],
    ["zvFh", "final_thickness_mm", null], ["zvFd", "final_diameter_mm", null], ["zvSu", "su_mm2", null], ["zvLu", "lu_mm", null],
    ["zvRw", "r_width_mm", null], ["zvRl", "r_length_mm", null], ["zvRh", "r_thickness_mm", null]];

  function buildMask() {
    const mask = $("#mask");
    if (!mask || $("#zvIsoSum")) return;
    const h2 = [...mask.querySelectorAll("h2")].find((x) => x.dataset.i18n === "zv.h_out");
    const box = document.createElement("div");
    box.innerHTML = MASK();
    while (box.firstChild) mask.insertBefore(box.firstChild, h2 || null);
    const cur = () => S.files[S.sel];
    const set = (k, v) => { const o = cur(); if (!o) return; if (v === null || v === undefined) delete o.cfg[k]; else o.cfg[k] = v; scheduleAnalyse(); };
    for (const [id, key, dflt] of MASK_FIELDS) {
      $("#" + id).addEventListener("input", (e) => {
        const raw = e.target.value.trim(), v = get(e.target);
        if (raw === "") return set(key, dflt);                       // leer = Standard
        if (v === null) return;                                      // unfertige Eingabe
        if (["rp_offset_pct", "rt_strain_pct", "break_fall_pct", "compliance_mm_kn"].includes(key) && !(v > 0)) return;
        if (key === "break_fall_pct" && v >= 100) return;
        set(key, v);
      });
    }
    $("#zvModM").addEventListener("change", () => { const o = cur(); if (!o) return; o.cfg.modulus_method = $("#zvModM").value; scheduleAnalyse(); ZVX.fillMask(); });
    for (const [id, key] of [["zvModLo", "modulus_lo"], ["zvModHi", "modulus_hi"]]) {
      $("#" + id).addEventListener("input", (e) => { const raw = e.target.value.trim(), v = get(e.target); if (raw === "") return set(key, null); if (v !== null && v >= 0) set(key, v); });
    }
  }

  ZVX.fillMask = function () {
    const o = S.files[S.sel];
    document.querySelectorAll("#zvIsoSum, #zvAfterSum, #zvRSum").forEach((el) => { el.textContent = ""; });
    for (const [id, key, dflt] of MASK_FIELDS) {
      const el = $("#" + id); if (!el || document.activeElement === el) continue;
      const v = o ? o.cfg[key] : null;
      el.value = v === null || v === undefined ? (dflt !== null && key !== "break_fall_pct" ? String(dflt).replace(".", ",") : "") : String(v).replace(".", ",");
      el.disabled = !o;
    }
    const m = (o && o.cfg.modulus_method) || "steepest";
    $("#zvModM").value = m; $("#zvModM").disabled = !o;
    $("#zvModR").hidden = m === "steepest";
    $("#zvModLoL").textContent = m === "stress" ? L("von [% von Rm]", "from [% of Rm]") : L("von [% Dehnung]", "from [% strain]");
    $("#zvModHiL").textContent = m === "stress" ? L("bis [% von Rm]", "to [% of Rm]") : L("bis [% Dehnung]", "to [% strain]");
    for (const [id, dflt] of [["zvModLo", m === "stress" ? "10" : "0,05"], ["zvModHi", m === "stress" ? "40" : "0,25"]]) {
      const el = $("#" + id); el.placeholder = dflt; const k = id === "zvModLo" ? "modulus_lo" : "modulus_hi";
      if (document.activeElement !== el) el.value = o && o.cfg[k] !== null && o.cfg[k] !== undefined ? String(o.cfg[k]).replace(".", ",") : "";
      el.disabled = !o;
    }
    const sec = o ? o.cfg.section : "rechteckig";
    $("#zvAfRect").hidden = sec !== "rechteckig"; $("#zvAfRound").hidden = sec !== "rund";
    $("#zvRFold").hidden = sec !== "rechteckig";
    if (o) {
      const c = o.cfg, bits = [];
      if (c.modulus_method && c.modulus_method !== "steepest") bits.push(L("Modul: ", "modulus: ") + (c.modulus_method === "stress" ? L("Spannungsbereich", "stress range") : L("Dehnungsbereich", "strain range")));
      if (c.compliance_mm_kn) bits.push(L("Nachgiebigkeit", "compliance"));
      if (c.break_fall_pct) bits.push(L("Bruch bei ", "fracture at ") + fm(c.break_fall_pct, 0, "%"));
      $("#zvIsoSum").textContent = bits.join(" · ");
      const r = o.res && o.res.kv;
      $("#zvAfterSum").innerHTML = r && r.Z_pct !== null && r.Z_pct !== undefined ? "Z " + LK("Z", fm(r.Z_pct, 1, "%")) : "";
      $("#zvRSum").innerHTML = r && r.r_value ? "r " + LK("rval", fm(r.r_value.r, 2)) : "";
    }
  };

  // ------------------------------------------------------------------------ Panels rechts
  function panels() {
    if ($("#isoPanel")) return;
    const kv = $("#kvTable");
    const anchor = kv && kv.closest(".panel");
    if (!anchor) return;
    const wrap = document.createElement("div");
    wrap.innerHTML = `
    <div class="panel" id="isoPanel">
      <details class="lab-fold ph" data-fold="isores"><summary><span>${esc(L("Kennwerte nach ISO 6892-1", "Values after ISO 6892-1"))}</span> <span class="small" id="isoSum"></span></summary>
        <div class="tablewrap"><table id="isoTable"></table></div>
        <div class="notes" id="isoNotes"></div>
        <div class="small" id="isoSrc" data-lab-plain style="margin-top:6px"></div>
      </details>
    </div>
    <div class="panel" id="protPanel">
      <details class="lab-fold ph" data-fold="prot"><summary><span>${esc(L("Protokoll und manuelle Auswertung", "Protocol and manual evaluation"))}</span> <span class="small" id="protSum" data-lab-kind="count"></span></summary>
        <div class="small">${esc(L("Zuschneiden, Fitfenster und Bruchpunkt im Diagramm wählen. Jeder Schritt steht im Protokoll, geht in den Bericht und lässt sich zurücknehmen.", "Trim, fit window and fracture point are picked in the chart. Every step is in the protocol, goes into the report and can be undone."))}</div>
        <div class="btnrow" id="protBtns" style="margin-top:6px">
          <button type="button" data-pick="trim_start">${esc(L("Anfang zuschneiden", "Trim start"))}</button>
          <button type="button" data-pick="trim_end">${esc(L("Ende zuschneiden", "Trim end"))}</button>
          <button type="button" data-pick="fit">${esc(L("Fitfenster setzen", "Set fit window"))}</button>
          <button type="button" data-pick="break">${esc(L("Bruchpunkt setzen", "Set fracture point"))}</button>
        </div>
        <div class="btnrow" style="margin-top:6px">
          <button type="button" id="protUndo">${esc(L("Rückgängig", "Undo"))}</button>
          <button type="button" id="protRedo">${esc(L("Wiederholen", "Redo"))}</button>
          <button type="button" id="protReset">${esc(L("Original", "Original"))}</button>
        </div>
        <div class="small" id="protHint" style="margin:6px 0"></div>
        <ol id="protList" data-lab-plain style="margin:6px 0 0 18px;padding:0"></ol>
      </details>
    </div>
    <div class="panel" id="seriesPanel" hidden>
      <details class="lab-fold ph" data-fold="series"><summary><span>${esc(L("Serie: Mittelwert und Streuung", "Series: mean and scatter"))}</span> <span class="small" id="serSum" data-lab-kind="count"></span></summary>
        <div class="small" data-lab-plain>${esc(L("Mittelwert, Standardabweichung s (n − 1), Variationskoeffizient und Vertrauensbereich (Student-t, 95 %) der gewählten Proben. Der Grubbs-Test markiert einen Ausreisser nur; ausgeschlossen wird nur, was hier abgewählt ist (die Messung bleibt im Bericht).", "Mean, standard deviation s (n − 1), coefficient of variation and confidence interval (Student t, 95 %) of the selected specimens. The Grubbs test only flags an outlier; only what is unticked here is excluded (the measurement stays in the report)."))}</div>
        <div class="xlist" id="serChips" data-lab-plain style="margin:6px 0"></div>
        <div class="tablewrap"><table id="serTable"></table></div>
        <div class="small" id="serSrc" data-lab-plain style="margin-top:6px"></div>
        <div class="btnrow" style="margin-top:6px"><button type="button" id="serExport">${esc(L("Serie als eine Mappe speichern (xlsx + csv)", "Save series as one workbook (xlsx + csv)"))}</button></div>
        <div class="small" id="serExportMsg" style="margin-top:4px"></div>
      </details>
    </div>`;
    let ref = anchor;
    while (wrap.firstElementChild) { const el = wrap.firstElementChild; ref.after(el); ref = el; }
    $("#protBtns").addEventListener("click", (e) => { const b = e.target.closest("[data-pick]"); if (b) ZVX.pick(b.dataset.pick); });
    $("#protUndo").addEventListener("click", () => step(-1));
    $("#protRedo").addEventListener("click", () => step(1));
    $("#protReset").addEventListener("click", reset);
    $("#serExport").addEventListener("click", () => exportSeries(false));
    document.addEventListener("keydown", (e) => { if (e.key === "Escape" && ZVX.picking) { ZVX.pick(null); } });
    const plot = $("#plot");
    if (plot) {
      let down = null;
      plot.addEventListener("pointerdown", (e) => { down = [e.clientX, e.clientY]; });
      plot.addEventListener("click", (e) => { if (down && Math.hypot(e.clientX - down[0], e.clientY - down[1]) > 5) return; onChartClick(e); });   // ein Zoom-Rahmen ist kein Klick
    }
  }

  // ------------------------------------------------------------------------ ISO-Tabelle
  function renderIso() {
    const o = S.files[S.sel], r = o && o.res;
    const tb = $("#isoTable"); if (!tb) return;
    const notes = $("#isoNotes");
    if (!r) { tb.innerHTML = ""; notes.innerHTML = ""; $("#isoSum").textContent = ""; return; }
    const k = r.kv, st = r.mode === "Spannung", app = !(o.cfg.displacement_source === "probe");
    const badge = (x) => (x && x.apparent) || (app && x) ? ` <span class="badge warn" title="${esc(L("Weg nicht an der Probe gemessen: scheinbar", "displacement not measured on the specimen: apparent"))}">${esc(L("scheinbar", "apparent"))}</span>` : "";
    const row = (a, b, c) => `<tr><td data-lab-plain>${a}</td><td class="n">${b}</td><td>${c || ""}</td></tr>`;
    const rv = k.r_value, nv = k.n_value;
    const rvLabel = (de, en) => L(de, en);
    const eT = rv && (rv.method === "thickness"
      ? ["\\varepsilon_t = \\ln(t_1/t_0)", `\\varepsilon_t = \\ln\\frac{${texn(rv.t1, 3)}}{${texn(rv.t0, 3)}} = ${texn(rv.eps_t, 4)}`]
      : ["\\varepsilon_t = -(\\varepsilon_l + \\varepsilon_b)", `\\varepsilon_t = -(${texn(rv.eps_l, 4)} ${rv.eps_b < 0 ? "-" : "+"} ${texn(Math.abs(rv.eps_b), 4)}) = ${texn(rv.eps_t, 4)}`]);
    const hiAuto = nv && (o.cfg.n_hi_pct === null || o.cfg.n_hi_pct === undefined) && k.true_max && k.E_fit;   // ohne Eingabe: wahre plastische Dehnung bei Fmax
    let h = `<tr><th>${esc(L("Grösse", "Quantity"))}</th><th class="n">${esc(L("Wert", "Value"))}</th><th>${esc(L("Angabe", "Note"))}</th></tr>`;
    if (st) {
      const rp = k.Rp02, rt = k.Rt05, yp = k.ReH_ReL;
      h += row(`R<sub>p${fm(o.cfg.rp_offset_pct || 0.2, 1)}</sub>`, rp ? `<b>${LK("Rp02", fm(rp.y, 0, "MPa"))}</b>` : "–", rp ? `ε = ${EQV(fm(rp.strain * 100, 3, "%"), "\\sigma(\\varepsilon^*) = E\\,(\\varepsilon^* - \\varepsilon_p)", `\\varepsilon^* = ${texn(rp.strain * 100, 3)}\\,\\%`, L("Dehnung bei der Dehngrenze", "strain at the proof strength"))}${badge(rp)}` : esc(L("keine Dehngrenze", "no proof strength")));
      h += row(`R<sub>t${fm(o.cfg.rt_strain_pct || 0.5, 1)}</sub>`, rt ? `<b>${LK("Rt05", fm(rt.y, 0, "MPa"))}</b>` : "–", rt ? badge(rt) : "");
      h += row("R<sub>eH</sub>", yp ? `<b>${LK("ReH", fm(yp.ReH, 0, "MPa"))}</b>` : "–", yp ? badge(yp) : esc(L("keine ausgeprägte Streckgrenze", "no distinct yield point")));
      h += row("R<sub>eL</sub>", yp ? `<b>${LK("ReL", fm(yp.ReL, 0, "MPa"))}</b>` : "–", "");
      h += row("R<sub>m</sub>", `<b>${LK("Rm", fm(k.Rm, 0, "MPa"))}</b>`, "");
    }
    if (r.e_schein_gpa !== null && r.e_schein_gpa !== undefined) h += row("E", LK("E", fm(r.e_schein_gpa, 1, "GPa")), badge(k) + (k.compliance_mm_kn ? " " + esc(L("mit Nachgiebigkeitskorrektur", "compliance corrected")) : ""));
    if (k.Agt_pct !== undefined && k.Agt_pct !== null) {
      h += row("A<sub>gt</sub> / A<sub>g</sub>", `${LK("Agt", fm(k.Agt_pct, 2))} / ${LK("Ag", fm(k.Ag_pct, 2, "%"))}`, badge(k));
      h += row("A<sub>t</sub> / A", `${LK("At", fm(k.At_pct, 2))} / ${LK("A", fm(k.A_pct, 2, "%"))}`, badge(k));
    }
    if (k.A_lu_pct !== null && k.A_lu_pct !== undefined) h += row(esc(L("A aus Lu", "A from Lu")), LK("Alu", fm(k.A_lu_pct, 1, "%")), esc(L("von Hand gemessen", "measured by hand")));
    if (k.Z_pct !== null && k.Z_pct !== undefined) h += row("Z", `<b>${LK("Z", fm(k.Z_pct, 1, "%"))}</b>`, `S<sub>u</sub> = ${KIND("measured", fm(k.Su_mm2, 3, "mm²"))}`);
    if (rv) h += row("r", `<b>${LK("rval", fm(rv.r, 3))}</b>`, `ε<sub>b</sub> = ${EQV(fm(rv.eps_b, 4), "\\varepsilon_b = \\ln(b_1/b_0)", `\\varepsilon_b = \\ln\\frac{${texn(rv.b1, 3)}}{${texn(rv.b0, 3)}} = ${texn(rv.eps_b, 4)}`, rvLabel("wahre Breitendehnung", "true width strain"))}, ε<sub>t</sub> = ${EQV(fm(rv.eps_t, 4), eT[0], eT[1], rvLabel("wahre Dickendehnung", "true thickness strain"))}${rv.method === "thickness" ? ", " + esc(L("Dicke gemessen", "thickness measured")) : ", " + esc(L("Dicke aus Volumenkonstanz", "thickness from constancy of volume"))}${rv.elong_pct !== undefined ? ", " + esc(L("bei Dehnung", "at strain")) + " " + EQV(fm(rv.elong_pct, 1, "%"), "\\varepsilon_l = \\left(\\frac{l_1}{l_0} - 1\\right)\\cdot 100\\,\\%", `\\varepsilon_l = ${texn(rv.elong_pct, 1)}\\,\\%`, rvLabel("Dehnung bei der Messung des r-Werts", "strain at the r-value measurement")) : ""}`);
    if (nv) {
      const b2 = nR2Bind(nv, "");
      const hi = hiAuto
        ? EQV(fm(nv.hi_pct, 1, "%"), "\\varepsilon_{w,\\mathrm{pl}}(F_{\\max}) = \\varepsilon_w - \\sigma_w/E", `\\varepsilon_{w,\\mathrm{pl}} = ${texn(k.true_max.strain * 100, 3)}\\,\\% - 100\\,\\%\\cdot\\frac{${texn(k.true_max.stress, 1)}}{${texn(k.E_fit, 0)}} = ${texn(nv.hi_pct, 1)}\\,\\%`, L("obere Grenze des Bereichs für n", "upper limit of the range for n"))
        : KIND("input", fm(nv.hi_pct, 1, "%"));
      h += row("n", `<b>${LK("nhard", fm(nv.n, 3))}</b>`, `R² = ${EQV(fm(nv.r2, 4), b2.eq, b2.eqn, b2.label)}, ${esc(L("wahre plast. Dehnung", "true plastic strain"))} ${KIND("input", fm(nv.lo_pct, 1))}–${hi}${badge(nv)}`);
    }
    if (k.true_max) h += row(esc(L("wahre Spannung / Dehnung bei Fmax", "true stress / strain at Fmax")), `${LK("sigt", fm(k.true_max.stress, 0, "MPa"))} / ${LK("epst", fm(k.true_max.strain * 100, 2, "%"))}`, esc(L("nur bis zur Höchstkraft gültig", "valid up to the maximum force only")));
    tb.innerHTML = h;
    if (g.LabTable) LabTable.enhance(tb, { sort: true, tool: true, csv: "iso6892.csv" });
    const codes = ["6.1", "6.2", "4.2", "4.6", "8.1", "8.2", "8.3"];
    notes.innerHTML = r.warnings.filter((w) => codes.includes(w.code)).map((w) => wBox(w, r)).join("");
    const rp = k.Rp02;
    $("#isoSum").innerHTML = [rp ? `Rp ${LK("Rp02", fm(rp.y, 0, "MPa"))}` : "", k.Z_pct !== null && k.Z_pct !== undefined ? `Z ${LK("Z", fm(k.Z_pct, 1, "%"))}` : ""].filter(Boolean).join(" · ");
    $("#isoSrc").textContent = L("Verfahren nach ISO 6892-1:2019 (ISO 10275 für n), Angaben nicht am Original geprüft. Dehnungsbasierte Werte stehen nur im Bericht, wenn der Weg an der Probe gemessen wurde.", "Procedures after ISO 6892-1:2019 (ISO 10275 for n), details not checked against the original. Strain-based values appear in the report only if the displacement was measured on the specimen.");
  }

  // ------------------------------------------------------------------------ Protokoll
  const OPS = {
    trim_start: () => L("Anfang zugeschnitten", "Start trimmed"), trim_end: () => L("Ende zugeschnitten", "End trimmed"),
    fit: () => L("Fitfenster gesetzt", "Fit window set"), break: () => L("Bruchpunkt gesetzt", "Fracture point set"),
  };
  function opText(o, e) {
    const r = o.res, off = (r && r.kv.trim_offset) || 0, t = (i) => {
      const j = i - off; return r && j >= 0 && j < r.series.t.length ? ` (t = ${fm(r.series.t[j], 2, "s")})` : "";
    };
    return `${OPS[e.op]()}: ${L("Punkt", "point")} ${e.idx}${t(e.idx)}${e.op === "fit" ? ` ${L("bis", "to")} ${e.hi}${t(e.hi)}` : ""}`;
  }
  function renderProt() {
    const o = S.files[S.sel], ops = (o && o.cfg.ops) || [];
    const list = $("#protList"); if (!list) return;
    list.innerHTML = ops.map((e) => `<li>${esc(opText(o, e))}</li>`).join("") || `<li class="small" style="list-style:none;margin-left:-18px">${esc(L("Noch keine manuellen Schritte.", "No manual steps yet."))}</li>`;
    $("#protUndo").disabled = !ops.length; $("#protRedo").disabled = !(o && o.redo && o.redo.length);
    $("#protReset").disabled = !ops.length;
    document.querySelectorAll("#protBtns [data-pick]").forEach((b) => { b.disabled = !(o && o.res); b.classList.toggle("primary", !!(ZVX.picking && ZVX.picking.kind === b.dataset.pick)); });
    $("#protSum").textContent = ops.length ? (ops.length === 1 ? L("1 Schritt", "1 step") : L(`${ops.length} Schritte`, `${ops.length} steps`)) : "";
    const P = ZVX.picking;
    $("#protHint").textContent = P ? (P.kind === "fit" ? (P.pts.length ? L("Zweiten Punkt des Fitfensters im Diagramm anklicken. Esc bricht ab.", "Click the second point of the fit window in the chart. Esc cancels.") : L("Ersten Punkt des Fitfensters im Diagramm anklicken. Esc bricht ab.", "Click the first point of the fit window in the chart. Esc cancels."))
      : L("Punkt im Diagramm anklicken. Esc bricht ab.", "Click a point in the chart. Esc cancels.")) : "";
  }
  async function apply(o) { await analyse(o); renderAll(); }
  async function step(dir) {
    const o = S.files[S.sel]; if (!o) return;
    o.redo = o.redo || [];
    const ops = [...(o.cfg.ops || [])];
    if (dir < 0 && ops.length) o.redo.push(ops.pop());
    else if (dir > 0 && o.redo.length) ops.push(o.redo.pop());
    else return;
    if (ops.length) o.cfg.ops = ops; else delete o.cfg.ops;
    await apply(o);
  }
  async function reset() {
    const o = S.files[S.sel]; if (!o || !(o.cfg.ops || []).length) return;
    if (!(await LabDialog.confirm(L("Alle manuellen Schritte zurücknehmen?", "Undo all manual steps?"), { okLabel: L("Zurücknehmen", "Undo all") }))) return;
    o.redo = [...(o.cfg.ops || [])].reverse();
    delete o.cfg.ops;
    await apply(o);
  }
  ZVX.pick = function (kind) {
    ZVX.picking = kind && !(ZVX.picking && ZVX.picking.kind === kind) ? { kind, pts: [] } : null;
    const svg = $("#plot"); if (svg) svg.style.cursor = ZVX.picking ? "crosshair" : "";
    if (ZVX.picking && S.tab === "feld") switchTab("verlauf");
    renderProt();
  };
  async function onChartClick(ev) {
    const P = ZVX.picking; if (!P) return;
    const o = S.files[S.sel], r = o && o.res, el = $("#plot");
    if (!r || !el._map) return;
    const pt = el.createSVGPoint(); pt.x = ev.clientX; pt.y = ev.clientY;
    const p = pt.matrixTransform(el.getScreenCTM().inverse());
    const { m, pw, o: opt } = el._map;
    const xv = opt.xmin + (p.x - m.l) / pw * (opt.xmax - opt.xmin);
    const ax = (S.tab === "verlauf" && S.xaxis === "eps" && r.series.strain) ? "eps" : "t";
    let bi = -1, bd = Infinity;
    for (let i = 0; i < r.series.t.length; i++) { const x = xOf(r, i, ax); if (x === null || !isFinite(x)) continue; const d = Math.abs(x - xv); if (d < bd) { bd = d; bi = i; } }
    if (bi < 0) return;
    const idx = bi + ((r.kv.trim_offset) || 0);
    if (P.kind === "fit") {
      P.pts.push(idx);
      if (P.pts.length < 2) { renderProt(); return; }
    }
    const e = P.kind === "fit" ? { op: "fit", idx: Math.min(...P.pts), hi: Math.max(...P.pts) } : { op: P.kind, idx };
    if (e.op === "fit" && e.hi - e.idx < 2) { flash(L("Das Fitfenster braucht mindestens 3 Punkte.", "The fit window needs at least 3 points."), true); P.pts = []; renderProt(); return; }
    ZVX.pick(null);
    o.cfg.ops = [...(o.cfg.ops || []), e]; o.redo = [];
    await apply(o);
  }

  // ------------------------------------------------------------------------ Serie
  let serSeq = 0;
  async function renderSeries() {
    const panel = $("#seriesPanel"); if (!panel) return;
    const files = S.files.filter((o) => o.res);
    panel.hidden = files.length < 2;
    if (files.length < 2) return;
    const my = ++serSeq;
    const chips = $("#serChips");
    chips.innerHTML = S.files.map((o, i) => `<label class="chip" style="cursor:pointer;color:var(--ink);margin:0"><input type="checkbox" data-ex="${i}" style="width:auto"${o.excl ? "" : " checked"}><span class="dot" style="background:${o.color}"></span>${esc(o.name)}</label>`).join("");
    chips.querySelectorAll("[data-ex]").forEach((c) => c.addEventListener("change", () => {
      S.files[+c.dataset.ex].excl = !c.checked; if (g.ENVS) g.ENVS.save(); renderSeries();
    }));
    const j = await api("api/series", { items: S.files.map((o) => ({ id: o.id, config: o.cfg, exclude: !!o.excl })), lang: LabCore.lang() });
    if (my !== serSeq) return;
    if (j.error) { $("#serTable").innerHTML = `<tr><td class="small">${esc(j.error)}</td></tr>`; return; }
    const st = j.n_used;
    $("#serSum").textContent = L(`n = ${st}`, `n = ${st}`);
    let h = `<tr><th>${esc(L("Kennwert", "Property"))}</th><th class="n">n</th><th class="n">${esc(L("Mittelwert", "Mean"))}</th><th class="n">s</th><th class="n">${esc(L("VK [%]", "CV [%]"))}</th><th class="n">±&nbsp;CI95</th><th class="n">Min</th><th class="n">Max</th><th>${esc(L("Ausreisser (Grubbs)", "Outlier (Grubbs)"))}</th></tr>`;
    // Im Vergleichsbericht steht jede Statistik als serie-<Kennwert>-…; ohne gemeinsamen Vergleich (Kraft und Spannung gemischt) und für „sy“ steht die Gleichung am Wert
    const shared = !!specKeys();
    for (const x of j.rows) {
      const d = x.digits, u = x.unit ? " " + x.unit : "", n = x.n, ut = x.unit ? `\\,\\mathrm{${x.unit === "%" ? "\\%" : x.unit.replace("²", "^2")}}` : "";
      const cell = (suffix, html, de, en, eq, eqn) => !/\d/.test(html) ? html
        : shared && x.key !== "sy" ? LK(`serie-${x.key}-${suffix}`, html) : EQV(html, eq, eqn, `${x.label}: ${L(de, en)}`);
      const mean = cell("mean", fm(x.mean, d), "Mittelwert", "mean", "\\bar{x} = \\frac{1}{n}\\sum_{j=1}^{n} x_j", `\\bar{x} = \\frac{${texn(x.mean * n, d)}}{${n}} = ${texn(x.mean, d)}${ut}`);
      const sd = cell("s", fm(x.s, d + 1), "Standardabweichung", "standard deviation", "s = \\sqrt{\\frac{1}{n-1}\\sum_{j=1}^{n} (x_j - \\bar{x})^2}", `s = \\sqrt{\\frac{${texn(x.s * x.s * (n - 1), d + 2)}}{${n - 1}}} = ${texn(x.s, d + 1)}${ut}`);
      const cv = cell("cv", fm(x.cv, 1), "Variationskoeffizient", "coefficient of variation", "\\mathrm{CV} = \\frac{s}{|\\bar{x}|}\\cdot 100\\,\\%", `\\mathrm{CV} = \\frac{${texn(x.s, d + 1)}}{${texn(Math.abs(x.mean), d)}}\\cdot 100\\,\\% = ${texn(x.cv, 1)}\\,\\%`);
      const ci = cell("ci", fm(x.ci, d + 1), "95-Prozent-Bereich", "95 percent range", "U_{95} = t_{0{,}975,\\,n-1}\\,\\frac{s}{\\sqrt{n}}", `U_{95} = t_{0{,}975,\\,${n - 1}}\\cdot\\frac{${texn(x.s, d + 1)}}{\\sqrt{${n}}} = ${texn(x.ci, d + 1)}${ut}`);
      const lo = cell("vmin", fm(x.min, d), "Minimum", "minimum", "x_{\\min} = \\min_j x_j", `x_{\\min} = ${texn(x.min, d)}${ut}`);
      const hi = cell("vmax", fm(x.max, d), "Maximum", "maximum", "x_{\\max} = \\max_j x_j", `x_{\\max} = ${texn(x.max, d)}${ut}`);
      h += `<tr><td data-lab-plain>${esc(x.label)}${u ? ` <span class="small">[${esc(x.unit)}]</span>` : ""}</td><td class="n">${KIND("count", String(x.n))}</td><td class="n"><b>${mean}</b></td><td class="n">${sd}</td><td class="n">${cv}</td><td class="n">${ci}</td><td class="n">${lo}</td><td class="n">${hi}</td><td data-lab-plain>${x.outlier !== null && x.outlier !== undefined ? `<span class="badge warn">${esc(j.names[x.outlier])}</span>` : ""}</td></tr>`;
    }
    $("#serTable").innerHTML = h;
    if (g.LabTable) LabTable.enhance($("#serTable"), { sort: true, tool: true, csv: "serie.csv" });
    $("#serSrc").textContent = Object.values(j.sources || {}).join(" · ");
  }

  async function exportSeries(overwrite) {
    const msg = $("#serExportMsg"); if (!msg) return;
    msg.textContent = L("schreibe …", "writing …");
    const j = await api("api/series/export", { items: S.files.filter((o) => o.res).map((o) => ({ id: o.id, config: o.cfg, exclude: !!o.excl })), overwrite });
    if (j._status === 409) {
      if (await LabDialog.confirm(L(`Im Ordner\n${j.folder}\nliegt diese Serie schon. Überschreiben?`, `The folder\n${j.folder}\nalready holds this series. Overwrite?`), { danger: true, okLabel: L("Überschreiben", "Overwrite") })) return exportSeries(true);
      msg.textContent = L("Übersprungen, nichts überschrieben.", "Skipped, nothing overwritten."); return;
    }
    if (j.error) { msg.textContent = j.error; return; }
    msg.innerHTML = `${esc(L("Geschrieben:", "Written:"))} ${esc(j.files.join(", "))}. <a href="#" data-f="${esc(j.folder)}">${esc(L("Ordner öffnen", "Open folder"))}</a>`;
    if (typeof bindOpenLinks === "function") bindOpenLinks(msg);
  }

  // ------------------------------------------------------------------------ CSV-Import
  async function importCsv(file) {
    const q = (extra) => "api/csv/columns?name=" + encodeURIComponent(file.name) + (extra || "");
    const buf = await file.arrayBuffer();
    let j = await api(q(), buf, true);
    if (j.error) { flash(j.error, true); return; }
    const Q = (k) => k ? L({ force: "Kraft", stress: "Spannung", length: "Weg", strain: "Dehnung", time: "Zeit" }[k], k) : "";
    const lab = (c) => `${esc(c.name)}${c.unit ? " [" + esc(c.unit) + "]" : ""}${c.q ? " · " + esc(Q(c.q)) : ""}`;
    const opts = (qs, sel, none) => (none ? `<option value="">${esc(none)}</option>` : "") + j.columns.filter((c) => qs.includes(c.q)).map((c) => `<option value="${esc(c.key)}"${c.key === sel ? " selected" : ""}>${lab(c)}</option>`).join("");
    const nv = (v) => (v === null || v === undefined ? "" : String(+(+v).toPrecision(6)).replace(".", ","));
    const body = () => {
      const gs = j.guess || {}, ge = j.geometry || {};
      return `<p class="small"><b>${esc(file.name)}</b> · ${j.rows} ${esc(L("Zeilen", "rows"))} · ${esc(L("Trennzeichen", "delimiter"))}: ${esc({ ";": ";", "\t": "Tab", ",": ",", " ": L("Leerzeichen", "space") }[j.read.sep] || j.read.sep)} · ${esc(L("Dezimalzeichen", "decimal sign"))}: ${j.read.dec_comma ? "," : "."}</p>
      <div class="row2"><div><label>${esc(L("Kraft oder Spannung", "Force or stress"))}</label><select id="zcLoad">${opts(["force", "stress"], gs.load)}</select></div>
        <div><label>${esc(L("Verlängerung oder Dehnung", "Elongation or strain"))}</label><select id="zcExt">${opts(["length", "strain"], gs.ext, L("– keine –", "– none –"))}</select></div></div>
      <div class="row2"><div><label>${esc(L("Zeit (optional)", "Time (optional)"))}</label><select id="zcT">${opts(["time"], gs.t, L("– keine –", "– none –"))}</select></div>
        <div><label>${esc(L("Weg gemessen an", "Displacement measured on"))}</label><select id="zcSrc"><option value="">${esc(L("nicht dokumentiert", "not documented"))}</option><option value="probe">${esc(L("der Probe (Extensometer)", "the specimen (extensometer)"))}</option><option value="traverse">${esc(L("der Traverse", "the crosshead"))}</option></select></div></div>
      <div class="row3"><div><label>A₀ [mm²]</label><input id="zcA0" inputmode="decimal" value="${nv(ge.a0_mm2)}"></div>
        <div><label>L₀ [mm]</label><input id="zcL0" inputmode="decimal" value="${nv(ge.l0_mm)}"></div>
        <div><label>v [mm/min]</label><input id="zcV" inputmode="decimal" value="${nv(ge.speed_mm_min)}"></div></div>
      <label style="display:flex;gap:6px;align-items:center;font-size:13px;margin-top:8px"><input type="checkbox" id="zcC" style="width:auto"> ${esc(L("Druckversuch (sonst Zug)", "Compression test (otherwise tension)"))}</label>
      <details class="lab-fold" style="margin-top:8px"><summary>${esc(L("Importoptionen", "Import options"))}</summary>
        <div class="row2"><div><label>${esc(L("Trennzeichen", "Delimiter"))}</label><select id="zcSep"><option value="">${esc(L("automatisch", "automatic"))}</option><option value="semicolon">;</option><option value="tab">Tab</option><option value="comma">,</option><option value="space">${esc(L("Leerzeichen", "space"))}</option></select></div>
          <div><label>${esc(L("Dezimalzeichen", "Decimal sign"))}</label><select id="zcDec"><option value="">${esc(L("automatisch", "automatic"))}</option><option value="comma">,</option><option value="point">.</option></select></div></div>
      </details>
      <p class="small" id="zcHint"></p>`;
    };
    const hint = (b) => {
      const kind = (id) => { const c = j.columns.find((x) => x.key === b.querySelector(id).value); return c ? c.q : null; };
      const lq = kind("#zcLoad"), eq = kind("#zcExt"), tq = kind("#zcT"), h = [];
      h.push(lq === "stress" ? L("A₀ ist Pflicht: die Kraft wird F = σ·A₀.", "A₀ is required: force becomes F = σ·A₀.") : L("Mit A₀ wird die Spannung berechnet, ohne bleibt es eine Kraftauswertung.", "With A₀ stress is calculated; without it the evaluation stays in force."));
      if (eq === "strain") h.push(L("L₀ ist Pflicht: die Verlängerung wird ΔL = ε·L₀.", "L₀ is required: elongation becomes ΔL = ε·L₀.")); else if (eq === "length") h.push(L("Mit L₀ wird die Dehnung berechnet.", "With L₀ strain is calculated."));
      h.push(eq ? (tq ? L("Die Zeitachse entsteht aus dem Weg und v; ohne v wird es aus der Zeitspalte gemittelt (bis Fmax).", "The time axis comes from the displacement and v; without v it is averaged from the time column (up to Fmax).") : L("Die Zeitachse entsteht aus dem Weg und v (ohne Angabe 1 mm/min).", "The time axis comes from the displacement and v (1 mm/min if not given)."))
        : L("Ohne Weg wird über der Zeitspalte ausgewertet; die Dehnung braucht dann v und L₀.", "Without displacement the evaluation runs over the time column; strain then needs v and L₀."));
      b.querySelector("#zcHint").textContent = h.join(" ");
    };
    const r = await dialog(L("Messdatei als Zugversuch auswerten", "Evaluate a test file as a tensile test"), body(), {
      ok: L("Auswerten", "Evaluate"), cancel: L("Abbrechen", "Cancel"), wide: true,
      onOpen: (b) => {
        hint(b);
        b.addEventListener("change", async (ev) => {
          if (ev.target.id === "zcSep" || ev.target.id === "zcDec") {
            const sep = b.querySelector("#zcSep").value, dec = b.querySelector("#zcDec").value;
            const k = await api(q((sep ? "&sep=" + sep : "") + (dec ? "&decimal=" + dec : "")), buf, true);
            if (k.error) { flash(k.error, true); return; }
            j = k; b.innerHTML = body(); b.querySelector("#zcSep").value = sep; b.querySelector("#zcDec").value = dec; hint(b);
          } else hint(b);
        });
      },
      check: async (b) => {
        const v = (id) => b.querySelector(id).value.trim();
        const res = await api("api/csv/test", { token: j.token, roles: { load: v("#zcLoad"), ext: v("#zcExt"), t: v("#zcT") },
          geometry: { a0_mm2: v("#zcA0"), l0_mm: v("#zcL0"), speed_mm_min: v("#zcV"), displacement_source: v("#zcSrc"), compression: b.querySelector("#zcC").checked } });
        return res.error ? { error: res.error } : res;
      } });
    if (!r) return;
    const cfg = JSON.parse(JSON.stringify(META.defaults));
    for (const [k, x] of Object.entries(r.config || {})) if (x !== null && x !== undefined) cfg[k] = x;
    S.files.push({ id: r.id, name: r.name, cfg, res: null, color: FILE_COLORS[S.files.length % FILE_COLORS.length] });
    S.sel = S.files.length - 1;
    await analyse(S.files[S.sel]); renderAll();
    flash(L(`„${r.name}“ aus der Datei ausgewertet (${r.points} Punkte).`, `“${r.name}” evaluated from the file (${r.points} points).`));
  }
  ZVX.importCsv = importCsv;

  const serSoon = LabCore.debounce(() => renderSeries(), 500);
  ZVX.render = function () {
    panels();
    ZVX.fillMask();
    renderIso(); renderProt();
    if (S.files.filter((o) => o.res).length < 2) renderSeries(); else serSoon();      // mehrere Proben: gebündelt, weil jede Änderung neu rechnet
  };
  buildMask();
})(window);
