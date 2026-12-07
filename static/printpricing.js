"use strict";
// Print Pricing: calculator, saved quotes, settings, printers and materials for 3D printing work.
// Loaded before app.js; uses h(), api(), can(), field(), enc, money(), biz(), tbModal() from the other scripts.
// All numbers are calculated by the server (the same code prices the live preview and a saved quote).

const ppCents = (s) => Math.round(parseFloat(s) * 100);
const ppMoney = (s) => (s === null || s === undefined ? "n/a" : money(ppCents(s)));

// One labelled row list for a calculation result (used by the calculator and the saved-quote viewer).
function ppResult(r, qty) {
  const row = (label, value, strong, note) => h("tr", { class: strong ? "pp-strong" : "" },
    h("td", null, label, note ? h("div", { class: "muted small" }, note) : null), h("td", { class: "pp-num" }, value));
  const lines = [
    row("Material", ppMoney(r.material)),
    row("Machine time", ppMoney(r.machine), false, r.total_print_hours + " h at " + ppMoney(r.machine_rate) + "/h"),
    r.ballpark ? null : row("Labor", ppMoney(r.labor), false, "setup " + ppMoney(r.setup) + ", post-processing " + ppMoney(r.post_processing) + ", design " + ppMoney(r.design)),
    row("Cost (subtotal)", ppMoney(r.subtotal), true),
    row("Price", ppMoney(r.price), true, r.minimum_applied ? "minimum charge applied" : "cost plus markup"),
    r.ballpark ? null : row("Rush fee", ppMoney(r.rush_fee)),
    r.ballpark ? null : row("Shipping", ppMoney(r.shipping), false, "passed through: no markup, no tax"),
    row("Tax", ppMoney(r.tax)),
    row("Total due", ppMoney(r.total), true),
    row("Deposit", ppMoney(r.deposit)),
  ].filter(Boolean);
  const per = r.per_piece;
  const metric = (label, job, piece) => h("tr", null, h("td", null, label), h("td", { class: "pp-num" }, job), h("td", { class: "pp-num" }, qty > 1 ? piece : "–"));
  return h("div", null,
    h("table", { class: "pp-table" }, h("tbody", null, lines)),
    h("h3", null, "Profit"),
    h("table", { class: "pp-table" },
      h("thead", null, h("tr", null, h("th", null, ""), h("th", { class: "pp-num" }, "Whole job"), h("th", { class: "pp-num" }, "Per piece"))),
      h("tbody", null,
        metric("Cost", ppMoney(r.cost), ppMoney(per.cost)), metric("Price", ppMoney(r.price), ppMoney(per.price)),
        metric("Profit", ppMoney(r.profit), ppMoney(per.profit)), metric("Margin", r.margin_pct + "%", r.margin_pct + "%"),
        metric("Profit per print hour", ppMoney(r.profit_per_hour), ppMoney(per.profit_per_hour)))));
}

// Builds a small form from a field list: [{ key, label, type: "number"|"text"|"select"|"checkbox", step, options }].
function ppForm(fields, initial, writable, onSave, saveLabel) {
  const inputs = {};
  const err = h("span", { class: "error", role: "alert" });
  const els = fields.map(f => {
    let el;
    if (f.type === "select") el = h("select", null, f.options.map(o => h("option", { value: o, selected: o === initial[f.key] }, o)));
    else if (f.type === "checkbox") el = h("input", { type: "checkbox", checked: !!initial[f.key] });
    else el = h("input", { type: f.type === "number" ? "number" : "text", step: f.step || "any", min: "0", inputmode: f.type === "number" ? "decimal" : "text",
      value: initial[f.key] === null || initial[f.key] === undefined ? "" : String(initial[f.key]), maxlength: f.type === "number" ? null : 80, placeholder: f.placeholder || null });
    if (!writable) el.setAttribute("disabled", "");
    inputs[f.key] = el;
    return f.type === "checkbox" ? h("label", { class: "inline" }, el, " " + f.label) : field(f.label, el);
  });
  const values = () => Object.fromEntries(fields.map(f => [f.key, f.type === "checkbox" ? inputs[f.key].checked : inputs[f.key].value]));
  return h("form", { class: "pp-form", onsubmit: async (e) => { e.preventDefault(); err.textContent = ""; try { await onSave(values()); } catch (x) { err.textContent = x.message; } } },
    h("div", { class: "pp-fields" }, els), writable ? h("div", { class: "form-actions" }, h("button", { class: "primary", type: "submit" }, saveLabel || "Save"), err) : null);
}

const PP_SETTING_FIELDS = [
  { key: "electricity_rate_kwh", label: "Electricity ($ per kWh)", type: "number" },
  { key: "labor_rate_design", label: "Design labor ($ per hour)", type: "number" },
  { key: "labor_rate_setup", label: "Setup labor ($ per hour)", type: "number" },
  { key: "labor_rate_post", label: "Post-processing labor ($ per hour)", type: "number" },
  { key: "markup_pct", label: "Markup (%)", type: "number" },
  { key: "minimum_charge", label: "Minimum charge ($)", type: "number" },
  { key: "rush_fee", label: "Rush fee ($, flat)", type: "number" },
  { key: "tax_rate", label: "Tax rate (%)", type: "number" },
  { key: "default_deposit_pct", label: "Deposit (% of total)", type: "number" },
  { key: "default_waste_pct", label: "Starting waste for new materials (%)", type: "number" },
];
const PP_PRINTER_FIELDS = [
  { key: "name", label: "Name", type: "text" }, { key: "model", label: "Model", type: "text" },
  { key: "enclosed", label: "Enclosed", type: "checkbox" },
  { key: "avg_watts", label: "Average watts", type: "number", step: "1" },
  { key: "purchase_price", label: "Purchase price ($)", type: "number" },
  { key: "lifetime_hours", label: "Lifetime (hours)", type: "number", step: "1" },
  { key: "hourly_rate", label: "Hourly rate override ($/h, optional)", type: "number" },
  { key: "status", label: "Status", type: "select", options: ["active", "maintenance", "retired"] },
];
const PP_MATERIAL_FIELDS = [
  { key: "name", label: "Material", type: "text" }, { key: "spool_price", label: "Spool price ($)", type: "number" },
  { key: "spool_weight_g", label: "Spool weight (g)", type: "number" }, { key: "waste_pct", label: "Waste (%)", type: "number" },
];

async function printPricingView() {
  await biz();
  const writable = can("services.write");
  const [settings0, pr, ma] = await Promise.all([api("GET", "/api/print/settings"), api("GET", "/api/print/printers"), api("GET", "/api/print/materials")]);
  let printers = pr.printers, materials = ma.materials;
  const calcCard = h("section", { class: "card" }), quotesCard = h("section", { class: "card" });
  const settingsCard = h("section", { class: "card" }), printersCard = h("section", { class: "card" }), materialsCard = h("section", { class: "card" });
  const reloadLists = async () => {
    [printers, materials] = [(await api("GET", "/api/print/printers")).printers, (await api("GET", "/api/print/materials")).materials];
    drawCalc(); drawPrinters(); drawMaterials();
  };

  // ---------------------------------------------------------------- calculator
  const calcState = { mode: "full", rush: false };
  let calcTimer = 0, lastResult = null;
  function drawCalc() {
    const active = printers.filter(p => p.status === "active");
    const num = (ph, extra) => h("input", Object.assign({ type: "number", min: "0", step: "any", inputmode: "decimal", placeholder: ph }, extra || {}));
    const mode = h("select", { "aria-label": "Mode" }, h("option", { value: "full", selected: calcState.mode === "full" }, "Full quote"),
      h("option", { value: "ballpark", selected: calcState.mode === "ballpark" }, "Ballpark (material, grams, hours)"));
    const material = h("select", { "aria-label": "Material" }, materials.map(m => h("option", { value: m.id }, m.name)));
    const printer = h("select", { "aria-label": "Printer" }, (active.length ? active : printers).map(p => h("option", { value: p.id }, p.name)));
    const grams = num("grams per piece"), hours = num("hours", { step: "1" }), minutes = num("minutes", { max: "59", step: "1" });
    const qty = num("1", { min: "1", step: "1", value: "1" });
    const setup = num("minutes", { step: "1" }), post = num("minutes per piece", { step: "1" }), design = num("minutes", { step: "1" });
    const shipping = num("$");
    const rush = h("input", { type: "checkbox" });
    const out = h("div", { class: "pp-out" }, h("p", { class: "muted" }, "Enter the grams and print time to see the price."));
    const customer = h("input", { maxlength: 120, placeholder: "Customer name (optional)" });
    const description = h("input", { maxlength: 500, placeholder: "What is being printed?" });
    const msg = h("div", { class: "error", role: "alert" });
    const fullOnly = [];
    const full = (label, el, hint) => { const f = field(label, el); if (hint) f.append(h("div", { class: "muted small" }, hint)); fullOnly.push(f); return f; };

    const body = () => ({ mode: mode.value, material_id: material.value, printer_id: mode.value === "ballpark" ? "" : printer.value, grams: grams.value,
      hours: hours.value || "0", minutes: minutes.value || "0", quantity: qty.value || "1", setup_min: setup.value || "0", post_min: post.value || "0",
      design_min: design.value || "0", shipping: shipping.value || "0", rush: rush.checked });
    async function recalc() {
      msg.textContent = ""; lastResult = null;
      if (!grams.value || !(parseFloat(hours.value || "0") + parseFloat(minutes.value || "0") > 0) || !material.value) {
        out.replaceChildren(h("p", { class: "muted" }, "Enter the grams and print time to see the price.")); return;
      }
      try {
        const r = await api("POST", "/api/print/calculate", body());
        lastResult = r.result;
        out.replaceChildren(h("p", { class: "muted small" }, r.material + (r.printer ? " on " + r.printer : "") + (r.result.ballpark ? " (ballpark: no labor, rush or shipping)" : "")), ppResult(r.result, r.result.quantity));
      } catch (e) { out.replaceChildren(h("p", { class: "error" }, e.message)); }
    }
    const later = () => { clearTimeout(calcTimer); calcTimer = setTimeout(recalc, 250); };
    const syncMode = () => { calcState.mode = mode.value; fullOnly.forEach(f => f.classList.toggle("pp-hidden", mode.value === "ballpark")); later(); };
    [material, printer, grams, hours, minutes, qty, setup, post, design, shipping, rush].forEach(el => { el.addEventListener("input", later); el.addEventListener("change", later); });
    mode.addEventListener("change", syncMode);

    const save = h("button", { type: "button", class: "primary", onclick: async () => {
      msg.textContent = "";
      if (!lastResult) { msg.textContent = "Enter the job details first."; return; }
      try {
        await api("POST", "/api/print/quotes", Object.assign(body(), { customer_name: customer.value, description: description.value }));
        customer.value = ""; description.value = ""; msg.className = "ok"; msg.textContent = "Quote saved."; loadQuotes();
      } catch (e) { msg.className = "error"; msg.textContent = e.message; }
    } }, "Save quote");

    const noData = !materials.length || (!printers.length);
    calcCard.replaceChildren(h("h2", null, "Calculator"),
      noData ? h("p", { class: "error" }, "Add at least one material and one printer below first.") : null,
      h("div", { class: "pp-grid" },
        h("div", null, field("Mode", mode), field("Material", material), field("Grams per piece", grams),
          h("div", { class: "pp-pair" }, field("Print hours", hours), field("Minutes", minutes)),
          full("Printer", printer), full("Quantity", qty),
          full("Setup minutes (once per job)", setup), full("Post-processing minutes (per piece)", post), full("Design minutes (once per job)", design),
          full("Shipping charged ($)", shipping, "Passed through to the customer: no markup, not taxed."),
          (() => { const l = h("label", { class: "inline" }, rush, " Rush job"); fullOnly.push(l); return l; })()),
        h("div", null, out,
          writable ? h("div", { class: "pp-save" }, customer, description, h("div", { class: "form-actions" }, save), msg) : null)));
    fullOnly.forEach(f => f.classList.toggle("pp-hidden", calcState.mode === "ballpark"));
  }

  // ---------------------------------------------------------------- saved quotes
  async function loadQuotes() {
    const { quotes, total } = await api("GET", "/api/print/quotes?limit=50");
    quotesCard.replaceChildren(h("h2", null, "Saved quotes"),
      quotes.length ? h("div", { class: "table-wrap" }, h("table", null,
        h("thead", null, h("tr", null, ["Date", "Customer", "Description", "Qty", "Total", ""].map(t => h("th", null, t)))),
        h("tbody", null, quotes.map(q => h("tr", null, h("td", null, (q.created_at || "").replace("T", " ").replace("Z", "")), h("td", null, q.customer_name),
          h("td", null, q.description), h("td", null, String(q.quantity)), h("td", { class: "pp-num" }, money(q.total_cents)),
          h("td", null, h("button", { type: "button", onclick: () => viewQuote(q.id) }, "View"), " ",
            writable ? h("button", { type: "button", onclick: async () => {
              if (!confirm("Delete this saved quote? This cannot be undone.")) return;
              try { await api("DELETE", "/api/print/quotes/" + enc(q.id)); loadQuotes(); } catch (e) { alert(e.message); }
            } }, "Delete") : null)))))) : h("p", { class: "muted" }, "No saved quotes yet."),
      total > quotes.length ? h("p", { class: "muted small" }, "Showing the latest " + quotes.length + " of " + total + ".") : null);
  }
  async function viewQuote(id) {
    const q = await api("GET", "/api/print/quotes/" + enc(id));
    const s = q.snapshot, i = s.inputs;
    const dlg = tbModal(h("h2", null, "Quote" + (q.customer_name ? " for " + q.customer_name : "")),
      h("p", { class: "muted small" }, "Saved " + q.created_at.replace("T", " ").replace("Z", "") + " by " + (q.created_by_name || "unknown") + ". Locked: later changes to rates, printers or materials do not affect it."),
      q.description ? h("p", null, q.description) : null,
      h("p", { class: "muted small" }, s.material.name + (s.printer ? " on " + s.printer.name : "") + " · " + i.grams + " g · " + i.hours + " h " + i.minutes + " min · qty " + i.quantity +
        " · markup " + s.settings.markup_pct + "% · min charge $" + s.settings.minimum_charge + (i.rush ? " · rush" : "")),
      ppResult(s.result, s.result.quantity),
      h("div", { class: "form-actions" }, h("button", { type: "button", autofocus: true, onclick: () => dlg.close() }, "Close")));
  }

  // ---------------------------------------------------------------- settings, printers, materials
  settingsCard.replaceChildren(h("h2", null, "Settings"), h("p", { class: "muted" }, "Rates used by the calculator. Saved quotes keep the rates they were made with."),
    ppForm(PP_SETTING_FIELDS, settings0, writable, async (v) => { await api("PUT", "/api/print/settings", v); await reloadLists(); }, "Save settings"));

  function drawPrinters() {
    const edit = (p) => { const dlg = tbModal(h("h2", null, p ? "Edit printer" : "Add printer"),
      ppForm(PP_PRINTER_FIELDS, p || { status: "active", avg_watts: 0, purchase_price: 0, lifetime_hours: 0 }, writable, async (v) => {
        const body = Object.assign({}, v, { hourly_rate: v.hourly_rate === "" ? null : v.hourly_rate });
        if (p) await api("PUT", "/api/print/printers/" + enc(p.id), body); else await api("POST", "/api/print/printers", body);
        dlg.close(); await reloadLists();
      }), h("div", { class: "form-actions" }, h("button", { type: "button", onclick: () => dlg.close() }, "Cancel"))); };
    printersCard.replaceChildren(h("h2", null, "Printers"),
      h("div", { class: "table-wrap" }, h("table", null,
        h("thead", null, h("tr", null, ["Name", "Model", "Enclosed", "Machine rate", "Status", ""].map(t => h("th", null, t)))),
        h("tbody", null, printers.map(p => h("tr", null, h("td", null, p.name), h("td", null, p.model), h("td", null, p.enclosed ? "Yes" : "No"),
          h("td", { class: "pp-num" }, ppMoney(p.machine_rate) + "/h" + (p.hourly_rate ? " (override)" : "")), h("td", null, p.status),
          h("td", null, writable ? [h("button", { type: "button", onclick: () => edit(p) }, "Edit"), " ", h("button", { type: "button", onclick: async () => {
            if (!confirm("Remove " + p.name + "? Saved quotes keep their own copy.")) return;
            try { await api("DELETE", "/api/print/printers/" + enc(p.id)); await reloadLists(); } catch (e) { alert(e.message); }
          } }, "Remove")] : null)))))),
      writable ? h("div", { class: "form-actions" }, h("button", { type: "button", onclick: () => edit(null) }, "+ Add printer")) : null);
  }
  function drawMaterials() {
    const edit = (m) => { const dlg = tbModal(h("h2", null, m ? "Edit material" : "Add material"),
      ppForm(PP_MATERIAL_FIELDS, m || { spool_price: 20, spool_weight_g: 1000, waste_pct: settings0.default_waste_pct }, writable, async (v) => {
        if (m) await api("PUT", "/api/print/materials/" + enc(m.id), v); else await api("POST", "/api/print/materials", v);
        dlg.close(); await reloadLists();
      }), h("div", { class: "form-actions" }, h("button", { type: "button", onclick: () => dlg.close() }, "Cancel"))); };
    materialsCard.replaceChildren(h("h2", null, "Materials"), h("p", { class: "muted" }, "The prices shown for the starter materials are placeholders: set your own."),
      h("div", { class: "table-wrap" }, h("table", null,
        h("thead", null, h("tr", null, ["Material", "Spool", "Cost per gram", "Waste", ""].map(t => h("th", null, t)))),
        h("tbody", null, materials.map(m => h("tr", null, h("td", null, m.name), h("td", null, ppMoney(String(m.spool_price)) + " / " + m.spool_weight_g + " g"),
          h("td", { class: "pp-num" }, "$" + m.cost_per_gram), h("td", null, m.waste_pct + "%"),
          h("td", null, writable ? [h("button", { type: "button", onclick: () => edit(m) }, "Edit"), " ", h("button", { type: "button", onclick: async () => {
            if (!confirm("Remove " + m.name + "? Saved quotes keep their own copy.")) return;
            try { await api("DELETE", "/api/print/materials/" + enc(m.id)); await reloadLists(); } catch (e) { alert(e.message); }
          } }, "Remove")] : null)))))),
      writable ? h("div", { class: "form-actions" }, h("button", { type: "button", onclick: () => edit(null) }, "+ Add material")) : null);
  }

  drawCalc(); drawPrinters(); drawMaterials();
  await loadQuotes();
  return [calcCard, quotesCard, settingsCard, printersCard, materialsCard];
}
