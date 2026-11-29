/* Diagramme page, part 6: the Script tab.
 *
 * A script is not sandboxed. The rules of this page:
 *  - Text the user typed here runs only when the user presses Run (that press is the approval of exactly this text).
 *  - Text from a file or an opened document is "foreign": it is shown, Run is off and it is sent to the server switched off
 *    until the user has pressed Approve. Its approval on this computer from earlier does not lift that for a file.
 *  - Any edit needs a new approval.
 * `approve: true` is set in one place only: runPressed(), the click handler of the Run button. */
(function (g) {
  "use strict";
  const DG = g.DG, S = DG.S, { el, t } = DG;
  const P = (DG.Script = {});
  const ui = S.scriptUi;
  ui.live = true;
  let host = null, editor, chips, runBtn, approveBtn, revokeBtn, modeSel, output, liveBox, timeoutBox, seq = 0;
  // Texts from files that were not reviewed yet: undo and redo can bring one back, and then it waits again.
  const unreviewed = new Set();
  // Texts that came with an opened document. Undo can bring one back after an edit, and it is still not one's own.
  const opened = new Set();

  const code =() => (S.doc && S.doc.script && S.doc.script.code) || "";
  const needsReview = () => !!code().trim() && (ui.gated || (ui.origin === "foreign" && !ui.approved));

  // ------------------------------------------------------------------ build
  P.mount = function (node) { host = node; build(); };
  function build() {
    if (!host) return;
    editor = el("textarea", { id: "scriptCode", spellcheck: "false", wrap: "off", "aria-label": t("script.code"), placeholder: t("script.placeholder") });
    editor.value = code();
    editor.addEventListener("input", edited);
    editor.addEventListener("keydown", (e) => {
      if (e.key === "Tab" && !e.shiftKey) { e.preventDefault(); editor.setRangeText("    ", editor.selectionStart, editor.selectionEnd, "end"); edited(); }
    });
    const modes = S.meta.script_modes.map((m) => [m, t("script.mode_" + m)]);
    modeSel = DG.sel(modes, (S.doc.script && S.doc.script.mode) || "off", (v) => { DG.change((d) => { d.script.mode = v; }, { key: "script.mode" }); }, { "aria-label": t("script.mode") });
    runBtn = DG.btn(t("script.run"), runPressed, "primary sm");
    runBtn.id = "scriptRun";
    approveBtn = DG.btn(t("script.approve"), approvePressed, "sm warnb");
    approveBtn.id = "scriptApprove";
    revokeBtn = DG.btn(t("script.revoke"), revokePressed, "sm");
    const checkBtn = DG.btn(t("script.check"), () => check(true), "sm");
    const fileBtn = DG.btn(t("script.from_file"), fromFile, "sm");
    timeoutBox = el("input", { type: "text", inputmode: "numeric", value: "30", "aria-label": t("script.timeout") });
    liveBox = el("input", { type: "checkbox", checked: ui.live !== false, onchange: (e) => { ui.live = e.target.checked; DG.Figure.request(); } });
    chips = el("div.scriptchips", { role: "status" });
    output = el("div.scriptout");
    host.replaceChildren(
      el("div.scriptwarn", { role: "note" }, el("b", t("script.warn_h")), " ", t("script.warn")),
      el("div.scriptbar", el("label.inl", el("span", t("script.mode")), modeSel), checkBtn, runBtn, approveBtn, revokeBtn, el("span.grow"), fileBtn),   // Run stays put when Approve gives way to Revoke
      chips, editor,
      el("details.fold", { "data-fold": "script-opts" }, el("summary", t("script.options")),
        el("label.fc", liveBox, el("span", t("script.live"))),
        el("label.f.short", el("span", t("script.timeout")), timeoutBox),
        el("p.hint", t("script.names"))),
      output,
    );
    g.LabUI.folds("diagramme", host);
    paintState();
    paintOutput();
  }
  P.relabel = () => { const v = editor ? editor.value : ""; build(); if (editor) editor.value = v; };

  // ------------------------------------------------------------------ state
  function paintState() {
    if (!host || !chips) return;
    const has = !!code().trim();
    const review = needsReview();
    const c = ui.check;
    const items = [];
    if (has) {
      if (review) items.push(el("span.tag.warn", ui.gated ? t("script.st_file") : t("script.st_foreign")));
      else if (ui.approved) items.push(el("span.tag.ok", t("script.st_ok")));
      else items.push(el("span.tag", t("script.st_new")));
      if (c && c.syntax && c.syntax.ok === false) items.push(el("span.tag.bad", t("script.syntax", { l: c.syntax.line || "?", e: c.syntax.error || "" })));
      else if (c && c.syntax && c.syntax.ok) items.push(el("span.dim", t("script.size", { n: c.lines, c: c.chars })));
      if (c && c.sha256) items.push(el("code.dim", { title: c.sha256 }, c.sha256.slice(0, 12)));
    }
    chips.replaceChildren(...items);
    approveBtn.hidden = !review;
    runBtn.disabled = !has || review;
    runBtn.textContent = ui.approved || review ? t("script.run") : t("script.run_new");
    runBtn.title = review ? t("script.review_first") : "";
    revokeBtn.hidden = !(has && ui.approved && !ui.gated);
    const badge = DG.$("#scriptBadge");
    if (badge) badge.hidden = !review;
  }
  async function check(say) {
    const text = editor ? editor.value : code();
    const my = ++seq;
    if (!text.trim()) { ui.check = null; ui.approved = false; paintState(); return; }
    const j = await DG.api("api/script/check", { code: text }, { quiet: true });
    if (my !== seq || !j || j.error !== undefined) return;
    ui.check = j;
    ui.sha = j.sha256;
    ui.approved = !!j.approved;
    paintState();
    if (say) DG.toast(j.syntax && j.syntax.ok ? t("script.check_ok") : t("script.syntax", { l: (j.syntax || {}).line || "?", e: (j.syntax || {}).error || "" }), j.syntax && j.syntax.ok ? "ok" : true);
  }
  const later = DG.debounce(() => check(false), 300);
  function edited() {
    const v = editor.value;
    ui.approved = false;                  // any edit needs a new approval
    ui.check = null;
    if (ui.gated || ui.origin === "foreign") unreviewed.add(v);   // changing a foreign text does not make it one's own
    DG.change((d) => {
      d.script.code = v;
      if (d.script.mode === "off" && v.trim() && !ui.gated && ui.origin !== "foreign") d.script.mode = "after";
    }, { key: "script.code" });
    if (modeSel) modeSel.value = S.doc.script.mode;
    paintState();
    later();
  }
  /** Before a new document is set. file: it was opened from a file, so its script waits for a review. */
  P.beforeLoad = function (doc, o) {
    const has = !!(doc && doc.script && (doc.script.code || "").trim());
    ui.origin = has ? "foreign" : "typed";
    ui.gated = has && !!(o && o.file);
    if (ui.gated) unreviewed.add(doc.script.code);
    if (has) opened.add(doc.script.code);
    ui.approved = false;
    ui.check = null;
    ui.last = null;
    // the editor already shows the new text, so that sync() does not take it for an undo of the user's own typing
    if (editor) editor.value = (doc && doc.script && doc.script.code) || "";
  };
  /** After a new document: show its script and ask the server whether this exact text is approved. */
  P.adopt = async function () {
    if (editor) editor.value = code();
    if (modeSel) modeSel.value = (S.doc.script && S.doc.script.mode) || "off";
    paintOutput();
    paintState();
    if (!code().trim()) return;
    await check(false);
    if (ui.approved && !ui.gated) ui.origin = "typed";
    paintState();
  };
  /** Undo and redo can change the text. */
  P.sync = function () {
    if (!editor) return;
    const c = code();
    if (editor.value !== c) {
      editor.value = c;
      ui.approved = false;
      ui.check = null;
      ui.gated = unreviewed.has(c);
      ui.origin = ui.gated || opened.has(c) ? "foreign" : "typed";
      paintState();
      later();
    }
    const m = (S.doc.script && S.doc.script.mode) || "off";
    if (modeSel && modeSel.value !== m) modeSel.value = m;
  };

  // ------------------------------------------------------------------ the three explicit actions
  async function fromFile() {
    const files = await g.LabFile.pick({ accept: ".py,.txt" });
    if (!files || !files[0]) return;
    const text = await g.LabFile.readText(files[0]);
    ui.origin = "foreign";
    ui.gated = true;
    ui.approved = false;
    ui.check = null;
    unreviewed.add(String(text).slice(0, S.meta.limits.script || 200000));
    DG.change((d) => { d.script.code = String(text).slice(0, S.meta.limits.script || 200000); if (d.script.mode === "off") d.script.mode = "after"; }, { key: "" });
    editor.value = code();
    modeSel.value = S.doc.script.mode;
    P.show();
    paintState();
    check(false);
  }
  /** The user has read the text on screen and approves exactly this text. */
  async function approvePressed() {
    const text = editor.value;
    if (!text.trim()) return;
    const yes = await g.LabDialog.confirm(t("script.approve_q", { n: text.split("\n").length }), { title: t("script.approve"), okLabel: t("script.approve"), danger: true });
    if (!yes || editor.value !== text) return;
    const j = await DG.api("api/script/approve", { code: text });
    if (!j || j.error !== undefined) { DG.toast(DG.msg(j) || t("err.server"), true); return; }
    unreviewed.delete(text);
    opened.delete(text);
    ui.origin = "typed";
    ui.gated = false;
    ui.approved = true;
    ui.check = j;
    paintState();
    DG.Figure.request();
  }
  async function revokePressed() {
    const j = await DG.api("api/script/revoke", { code: editor.value });
    if (!j || j.error !== undefined) { DG.toast(DG.msg(j) || t("err.server"), true); return; }
    ui.approved = false;
    ui.check = j;
    paintState();
    DG.Figure.request();
  }
  /** The Run button. Only this click may send `approve: true`, and only for text typed here. */
  async function runPressed() {
    const text = editor.value;
    if (!text.trim() || needsReview()) return;
    if (S.doc.script.mode === "off") {
      DG.change((d) => { d.script.mode = "after"; }, { key: "script.mode" });
      modeSel.value = "after";
    }
    const secs = Math.max(0.5, Math.min(300, DG.parse(timeoutBox.value) || 30));
    const body = { doc: S.doc, code: text, mode: S.doc.script.mode, dpi: DG.Figure.previewDpi(), timeout: secs, lang: DG.lang() };
    if (!ui.approved) body.approve = true;
    runBtn.disabled = true;
    const old = runBtn.textContent;
    runBtn.textContent = t("script.running");
    const j = await g.LabCore.withBusy(() => DG.api("api/script/run", body, { quiet: true }));
    runBtn.textContent = old;
    if (!j || (j.error !== undefined && j.ok === undefined)) { paintState(); DG.toast(DG.msg(j) || t("err.server"), true); return; }
    ui.last = j;
    if (j.approved) { ui.approved = true; ui.origin = "typed"; }
    check(false);
    paintOutput();
    paintState();
    if (j.image) DG.Figure.showScriptImage(j.image);
    DG.Figure.request();                  // the same job comes from the server's cache: it does not run twice
  }
  P.show = () => DG.emit("show-script");

  // ------------------------------------------------------------------ output
  function paintOutput() {
    if (!output) return;
    const r = ui.last;
    if (!r) { output.replaceChildren(); return; }
    const block = (label, text, cls) => (text ? el("div", el("h4", label), el("pre" + (cls ? "." + cls : ""), String(text))) : null);
    const vals = r.values && Object.keys(r.values).length ? r.values : null;
    const message = DG.lang() === "en" ? r.error_en || r.error : r.error;
    output.replaceChildren(...[
      el("div.scripthead", r.ok ? el("span.tag.ok", t("script.done")) : el("span.tag.bad", r.timed_out ? t("script.timed_out") : t("script.failed")),
        r.seconds !== undefined ? el("span.dim", { "data-lab-plain": true }, `${DG.fmt(r.seconds, 3)} s`) : null),
      message ? el("div.errbox", String(message)) : null,
      vals ? el("div", el("h4", t("script.values")), el("table.mini", el("tbody", Object.entries(vals).slice(0, 200).map(([k, v]) => el("tr", el("td", el("code", k)),
        el("td.num", typeof v === "number" ? { "data-lab-key": `script-${DG.slug(k)}`.slice(0, 60) } : { "data-lab-plain": true }, typeof v === "number" ? DG.fmt(v, 7) : JSON.stringify(v).slice(0, 200))))))) : null,
      block(t("script.stdout"), r.stdout),
      block(t("script.stderr"), r.stderr, "bad"),
      block(t("script.traceback"), r.traceback, "bad"),
    ].filter(Boolean));
  }
  /** A drawing that ran the script brings its output along. */
  DG.on("rendered", (j) => {
    const sc = j && j.script;
    if (!sc || sc.state === "refused") { paintState(); return; }
    ui.last = { ok: sc.state === "ran", values: sc.values, stdout: sc.stdout, stderr: sc.stderr, error: sc.error, traceback: sc.traceback, timed_out: sc.timed_out, seconds: sc.seconds };
    paintOutput();
  });
})(window);
