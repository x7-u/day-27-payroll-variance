// Day 27. Payroll variance front-end.
const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));
const STORAGE_KEY = "day27.lastResult.v1";

function getCsrf() {
  const m = document.cookie.match(/(?:^|;\s*)csrf_token=([^;]+)/);
  return m ? decodeURIComponent(m[1]) : "";
}

let currentRunId = null;
let currentPayload = null;   // last loaded sample payload, so the user can run it

function setRunStatus(msg, ok = true) {
  const el = $("#run-status");
  if (!el) return;
  el.hidden = !msg;
  el.textContent = msg || "";
  el.style.borderLeftColor = ok ? "var(--blue)" : "var(--red)";
}

function gbp(n, ccy = "GBP") {
  if (n === null || n === undefined || !isFinite(n)) return `${ccy} n/a`;
  return ccy + " " + Math.round(Number(n)).toLocaleString("en-GB");
}
function sgbp(n, ccy = "GBP") {
  if (n === null || n === undefined || !isFinite(n)) return `${ccy} n/a`;
  const sign = n >= 0 ? "+" : "";
  return sign + ccy + " " + Math.round(Number(n)).toLocaleString("en-GB");
}

async function loadSample(sid) {
  setRunStatus("Loading sample...");
  try {
    const r = await fetch(`/api/samples/${encodeURIComponent(sid)}`);
    if (!r.ok) throw new Error(`HTTP ${r.status}`);
    const data = await r.json();
    currentPayload = data;
    $("#f-company").value = data.company_name || "";
    $("#f-prior").value = data.prior_period_label || "";
    $("#f-current").value = data.current_period_label || "";
    $("#f-currency").value = data.base_currency || "GBP";
    setRunStatus(`Sample loaded: ${sid}. Press ANALYSE VARIANCE.`);
  } catch (e) {
    setRunStatus("Sample load failed: " + e.message, false);
  }
}

function renderKpis(r) {
  const hd = r.headcount_delta;
  const cd = r.employer_cost_delta;
  const cards = [
    {lab: "HEADCOUNT", val: `${r.prior_headcount} -> ${r.current_headcount}`,
      sub: `delta ${hd >= 0 ? "+" : ""}${hd}`,
      cls: hd === 0 ? "" : hd > 0 ? "up" : "down"},
    {lab: "GROSS PAY", val: sgbp(r.gross_delta, r.base_currency),
      sub: "vs prior period", cls: r.gross_delta > 0 ? "up" : "down"},
    {lab: "EMPLOYER COST", val: sgbp(cd, r.base_currency),
      sub: r.employer_cost_delta_pct != null
        ? `${(r.employer_cost_delta_pct * 100).toFixed(1)}% delta` : "n/a",
      cls: cd > 0 ? "up" : "down"},
    {lab: "VARIANCES", val: Object.values(r.variance_counts || {}).reduce((a, b) => a + b, 0),
      sub: "classifications detected", cls: ""},
  ];
  $("#kpi-row").innerHTML = cards.map(c => `
    <div class="kpi-card">
      <div class="lab">${c.lab}</div>
      <div class="val ${c.cls}">${c.val}</div>
      <div class="sub">${c.sub}</div>
    </div>`).join("");
}

function renderVariances(r) {
  const sorted = [...(r.variances || [])].sort(
    (a, b) => Math.abs(b.impact_employer_cost) - Math.abs(a.impact_employer_cost));
  const rows = sorted.map(v => `
    <tr>
      <td><span class="kind-pill ${v.kind}">${v.kind.replace(/_/g, " ")}</span></td>
      <td>${v.employee_id}</td>
      <td>${v.employee_name || "(unknown)"}</td>
      <td>${v.department || "(unassigned)"}</td>
      <td class="num ${v.impact_employer_cost > 0 ? 'pos' : 'neg'}">${sgbp(v.impact_employer_cost, r.base_currency)}</td>
      <td>${v.detail || ""}</td>
    </tr>
  `).join("");
  $("#tab-variances").innerHTML = rows
    ? `<table class="fin-table">
        <thead><tr><th>KIND</th><th>ID</th><th>NAME</th><th>DEPARTMENT</th>
          <th class="num">IMPACT</th><th>DETAIL</th></tr></thead>
        <tbody>${rows}</tbody>
      </table>`
    : `<div class="empty">No variances detected.</div>`;
}

function renderDepartments(r) {
  const rows = (r.department_rollups || []).map(d => `
    <tr>
      <td><b>${d.department}</b></td>
      <td>${d.prior_headcount}</td>
      <td>${d.current_headcount}</td>
      <td class="num ${d.headcount_delta > 0 ? 'pos' : d.headcount_delta < 0 ? 'neg' : ''}">${d.headcount_delta >= 0 ? "+" : ""}${d.headcount_delta}</td>
      <td class="num">${gbp(d.prior_employer_cost, r.base_currency)}</td>
      <td class="num">${gbp(d.current_employer_cost, r.base_currency)}</td>
      <td class="num ${d.cost_delta > 0 ? 'pos' : 'neg'}">${sgbp(d.cost_delta, r.base_currency)}</td>
    </tr>`).join("");
  $("#tab-departments").innerHTML = `
    <table class="fin-table">
      <thead><tr><th>DEPARTMENT</th><th>PRIOR HC</th><th>CURRENT HC</th>
        <th class="num">DELTA</th><th class="num">PRIOR COST</th>
        <th class="num">CURRENT COST</th><th class="num">DELTA</th></tr></thead>
      <tbody>${rows}</tbody>
    </table>`;
}

function renderNarrative(n) {
  if (!n) {
    $("#tab-narrative").innerHTML = `<div class="empty">No narrative drafted.</div>`;
    return;
  }
  const drivers = n.drivers || {};
  const driverBlocks = [
    ["Starters and leavers", drivers.starters_leavers],
    ["Salary changes", drivers.salary_changes],
    ["Overtime and bonus", drivers.overtime_and_bonus],
    ["NIC and pension", drivers.nic_and_pension],
  ].filter(([_, v]) => v).map(([h, body]) => `
    <h3>${h}</h3>
    <div class="driver">${body}</div>
  `).join("");
  const actions = (n.actions || []).map(a => `<li>${a}</li>`).join("");
  $("#tab-narrative").innerHTML = `
    <div class="narrative">
      <div class="headline">${n.headline || ""}</div>
      <p>${n.summary || ""}</p>
      ${driverBlocks}
      <h3>Recommended actions</h3>
      <ol class="actions-list">${actions}</ol>
      <div class="footer">
        Drafted by ${n.provider === "deepseek" ? "DeepSeek V4" : "deterministic fallback"}.
        Cost USD ${(n.stats?.cost_usd || 0).toFixed(5)}.
        ${(n.warnings || []).length ? "<br>Warnings: " + n.warnings.join(" / ") : ""}
      </div>
    </div>`;
}

function renderCharts(rid) {
  $("#ch-bridge").src = `/api/charts/${rid}/bridge.png?t=${Date.now()}`;
  $("#ch-dept").src = `/api/charts/${rid}/department.png?t=${Date.now()}`;
  $("#ch-kinds").src = `/api/charts/${rid}/kinds.png?t=${Date.now()}`;
}

function renderResult(payload) {
  currentRunId = payload.run_id;
  $("#empty").hidden = true;
  $("#result").hidden = false;
  renderKpis(payload.result);
  renderNarrative(payload.commentary);
  renderVariances(payload.result);
  renderDepartments(payload.result);
  renderCharts(payload.run_id);
  try { localStorage.setItem(STORAGE_KEY, JSON.stringify(payload)); } catch (e) {}
}

function activateTab(name) {
  $$(".tab").forEach(t => t.classList.toggle("active", t.dataset.tab === name));
  ["narrative", "variances", "departments", "charts"].forEach(n => {
    const p = $(`#tab-${n}`);
    if (p) p.hidden = (n !== name);
  });
}

async function runCompute(e) {
  if (e) e.preventDefault();
  if (!currentPayload) {
    setRunStatus("Pick a sample chip above first.", false);
    return;
  }
  // Overwrite the metabar from the form
  currentPayload.company_name = $("#f-company").value;
  currentPayload.prior_period_label = $("#f-prior").value;
  currentPayload.current_period_label = $("#f-current").value;
  currentPayload.base_currency = $("#f-currency").value;

  const skipAi = $("#f-skip-ai").checked;
  const btn = $("#run-btn");
  btn.disabled = true;
  setRunStatus("Analysing variance...");
  try {
    const r = await fetch("/api/analyse", {
      method: "POST", credentials: "same-origin",
      headers: {"Content-Type": "application/json", "X-CSRF-Token": getCsrf()},
      body: JSON.stringify({payroll: currentPayload, skip_ai: skipAi}),
    });
    if (!r.ok) {
      const err = await r.json().catch(() => ({error: r.statusText}));
      throw new Error(err.error || `HTTP ${r.status}`);
    }
    const payload = await r.json();
    renderResult(payload);
    setRunStatus(`OK. Run ${payload.run_id}. ${payload.elapsed_ms} ms.`);
  } catch (err) {
    setRunStatus("Failed: " + err.message, false);
  } finally {
    btn.disabled = false;
  }
}

async function runExport(e) {
  e.preventDefault();
  if (!currentRunId) { setRunStatus("Run analysis first.", false); return; }
  setRunStatus("Building exports...");
  try {
    const fd = new FormData(); fd.append("run_id", currentRunId);
    const r = await fetch("/api/export", {
      method: "POST", credentials: "same-origin",
      headers: {"X-CSRF-Token": getCsrf()}, body: fd,
    });
    if (!r.ok) {
      const err = await r.json().catch(() => ({error: r.statusText}));
      throw new Error(err.error || `HTTP ${r.status}`);
    }
    const data = await r.json();
    const map = {
      "dl-xlsx": data.xlsx, "dl-variances": data.variances_csv,
      "dl-departments": data.departments_csv, "dl-narrative": data.narrative_csv,
    };
    const fname = map[e.currentTarget.id];
    if (!fname) { setRunStatus("Export complete."); return; }
    window.location.href = `/api/download/${encodeURIComponent(fname)}`;
    setRunStatus(`Downloaded ${fname}.`);
  } catch (err) {
    setRunStatus("Export failed: " + err.message, false);
  }
}

document.addEventListener("DOMContentLoaded", () => {
  $("#payroll-form").addEventListener("submit", runCompute);
  $$(".chip[data-sample]").forEach(c =>
    c.addEventListener("click", () => loadSample(c.dataset.sample)));
  $$(".tab").forEach(t =>
    t.addEventListener("click", () => activateTab(t.dataset.tab)));
  ["dl-xlsx", "dl-variances", "dl-departments", "dl-narrative"].forEach(id => {
    const b = $(`#${id}`); if (b) b.addEventListener("click", runExport);
  });
  try {
    const cached = localStorage.getItem(STORAGE_KEY);
    if (cached) {
      const payload = JSON.parse(cached);
      if (payload?.result) {
        currentPayload = payload.inputs;
        $("#f-company").value = payload.inputs?.company_name || "";
        $("#f-prior").value = payload.inputs?.prior_period_label || "";
        $("#f-current").value = payload.inputs?.current_period_label || "";
        $("#f-currency").value = payload.inputs?.base_currency || "GBP";
        renderResult(payload);
        setRunStatus(`Restored cached run ${payload.run_id}.`);
      }
    }
  } catch (e) {}
});
