(() => {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const ENDPOINT = "/api/v1/bank-statements/analyze";
  const MIN_FILES = 3, MAX_FILES = 4;
  const COLORS = ["#4f46e5", "#06b6d4", "#10b981", "#f59e0b", "#ef4444", "#8b5cf6", "#ec4899", "#64748b"];

  let files = [];
  let controller = null;
  let lastResult = null;

  /* ---------- helpers ---------- */
  const nf = new Intl.NumberFormat("en-BD", { maximumFractionDigits: 2, minimumFractionDigits: 0 });
  const num = (v) => (typeof v === "number" && isFinite(v) ? v : 0);
  const money = (v) => (v === null || v === undefined ? "—" : "৳ " + nf.format(num(v)));
  const pct = (a, b) => (b > 0 ? (a / b) * 100 : 0);
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const prettySize = (b) => (b > 1048576 ? (b / 1048576).toFixed(1) + " MB" : Math.max(1, Math.round(b / 1024)) + " KB");
  const baseUrl = () => $("apiUrl").value.trim().replace(/\/+$/, "");
  const humanStatus = (s) => ({ ESTIMATED: "Estimated", INSUFFICIENT_INFORMATION: "Insufficient information", PARTIAL_ESTIMATE: "Partial estimate" }[s] || s || "—");

  /* ---------- settings / health ---------- */
  $("apiUrl").value = localStorage.getItem("apiUrl") || "http://127.0.0.1:9001";
  async function checkHealth() {
    const dot = $("health");
    dot.className = "health";
    try {
      const r = await fetch(baseUrl() + "/health", { cache: "no-store" });
      dot.className = "health " + (r.ok ? "ok" : "bad");
      dot.title = r.ok ? "API reachable" : "API responded with an error";
    } catch {
      dot.className = "health bad";
      dot.title = "API not reachable";
    }
  }
  $("apiUrl").addEventListener("change", () => { localStorage.setItem("apiUrl", baseUrl()); checkHealth(); });
  checkHealth();

  /* ---------- file handling ---------- */
  const drop = $("drop"), input = $("fileInput");
  drop.addEventListener("click", () => input.click());
  drop.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); input.click(); } });
  ["dragenter", "dragover"].forEach((ev) => drop.addEventListener(ev, (e) => { e.preventDefault(); drop.classList.add("over"); }));
  ["dragleave", "drop"].forEach((ev) => drop.addEventListener(ev, (e) => { e.preventDefault(); drop.classList.remove("over"); }));
  drop.addEventListener("drop", (e) => addFiles(e.dataTransfer.files));
  input.addEventListener("change", () => { addFiles(input.files); input.value = ""; });

  function addFiles(list) {
    hideError();
    for (const f of list) {
      if (!f.name.toLowerCase().endsWith(".pdf")) { showError(`"${f.name}" is not a PDF.`); continue; }
      if (files.some((x) => x.name === f.name && x.size === f.size)) continue;
      if (files.length >= MAX_FILES) { showError(`You can upload at most ${MAX_FILES} statements.`); break; }
      files.push(f);
    }
    renderFiles();
  }

  function renderFiles() {
    const ul = $("fileList");
    ul.innerHTML = files.map((f, i) =>
      `<li><span class="pdf">PDF</span><span class="name" title="${esc(f.name)}">${esc(f.name)}</span>
       <span class="size">${prettySize(f.size)}</span><button type="button" data-i="${i}" aria-label="Remove ${esc(f.name)}">×</button></li>`
    ).join("");
    ul.querySelectorAll("button").forEach((b) => b.addEventListener("click", () => { files.splice(+b.dataset.i, 1); renderFiles(); }));
    const ok = files.length >= MIN_FILES && files.length <= MAX_FILES;
    let c = ul.nextElementSibling;
    if (!c || !c.classList.contains("count")) { c = document.createElement("div"); c.className = "count"; ul.after(c); }
    c.className = "count" + (ok ? " ok" : "");
    c.textContent = `${files.length} of ${MIN_FILES}–${MAX_FILES} statements selected`;
    $("analyze").disabled = !ok;
  }
  renderFiles();

  /* ---------- errors / loading ---------- */
  function showError(msg) { const e = $("error"); e.textContent = msg; e.hidden = false; }
  function hideError() { $("error").hidden = true; }
  let stepTimer = null;
  function startLoading() {
    const steps = ["Reading PDFs", "Extracting transactions", "Matching internal transfers", "Classifying income and expenses", "Calculating income tax"];
    let i = 0;
    $("loadingStep").textContent = steps[0];
    $("loading").hidden = false;
    stepTimer = setInterval(() => { i = Math.min(i + 1, steps.length - 1); $("loadingStep").textContent = steps[i]; }, 6000);
    $("analyze").disabled = true;
  }
  function stopLoading() { clearInterval(stepTimer); $("loading").hidden = true; renderFiles(); }

  async function errorMessage(res) {
    try {
      const j = await res.json();
      if (typeof j.detail === "string") return j.detail;
      if (Array.isArray(j.detail)) return j.detail.map((d) => `${(d.loc || []).slice(1).join(".")}: ${d.msg}`).join("\n");
    } catch { /* fall through */ }
    return `Request failed (${res.status} ${res.statusText}).`;
  }

  /* ---------- API call ---------- */
  $("analyze").addEventListener("click", async () => {
    hideError();
    $("results").hidden = true;
    const fd = new FormData();
    files.forEach((f) => fd.append("files", f, f.name));
    fd.append("taxpayer_category", $("category").value);
    fd.append("tax_already_deducted", String(Math.max(0, parseFloat($("deducted").value) || 0)));
    controller = new AbortController();
    startLoading();
    try {
      const res = await fetch(baseUrl() + ENDPOINT, { method: "POST", body: fd, signal: controller.signal });
      if (!res.ok) throw new Error(await errorMessage(res));
      render(await res.json());
    } catch (e) {
      if (e.name === "AbortError") showError("Analysis cancelled.");
      else if (e instanceof TypeError) showError(`Cannot reach the API at ${baseUrl()}. Is the server running, and is this origin allowed by CORS?`);
      else showError(e.message);
    } finally { stopLoading(); controller = null; checkHealth(); }
  });
  $("cancel").addEventListener("click", () => controller && controller.abort());
  $("demo").addEventListener("click", () => { hideError(); render(SAMPLE); });

  /* ---------- rendering ---------- */
  function donut(items, total) {
    const R = 15.9155; let off = 0;
    const segs = items.map((it, i) => {
      const len = pct(it.amount, total);
      const s = `<circle r="${R}" cx="21" cy="21" fill="none" stroke="${COLORS[i % COLORS.length]}" stroke-width="5.5" stroke-dasharray="${len} ${100 - len}" stroke-dashoffset="${25 - off}"/>`;
      off += len; return s;
    }).join("");
    return `<svg class="donut" viewBox="0 0 42 42" role="img" aria-label="Expense breakdown">
      <circle r="${R}" cx="21" cy="21" fill="none" stroke="#eef1f8" stroke-width="5.5"/>${segs}
      <text x="21" y="20.2" text-anchor="middle" font-size="3" fill="#64748b">Total spent</text>
      <text x="21" y="25" text-anchor="middle" font-size="3.6" font-weight="700" fill="#0f172a">${esc(compact(total))}</text></svg>`;
  }
  const compact = (v) => "৳" + new Intl.NumberFormat("en-BD", { notation: "compact", maximumFractionDigits: 1 }).format(num(v));

  function row(label, value, cls = "") { return `<dt>${esc(label)}</dt><dd class="${cls}">${value}</dd>`; }

  function render(d) {
    lastResult = d;
    const fo = d.financial_overview || {}, tc = d.tax_calculation || {}, ts = d.taxable_income_summary || {};
    const inc = d.income_breakdown || [], exp = [...(d.expense_breakdown || [])].sort((a, b) => b.amount - a.amount);
    const maxInc = Math.max(...inc.map((i) => num(i.amount)), 1);
    const totExp = exp.reduce((s, e) => s + num(e.amount), 0) || num(fo.total_expenses);
    const net = num(fo.net_cash_flow);
    const taxable = num(tc.taxable_income), thr = num(tc.tax_free_threshold);
    const payable = tc.total_income_tax_payable, zero = payable === 0;
    const usedPct = Math.min(100, pct(taxable, thr));
    const slabs = tc.tax_slabs || [];
    const labelOf = { salary: "Salary", house_rent: "House rent", business_income: "Business", agricultural: "Agricultural", other_income: "Other income" };
    const taxRows = Object.entries(ts).filter(([k]) => k !== "total").map(([k, v]) =>
      `<tr><td>${esc(labelOf[k] || k)}</td><td>${money(v.gross_income)}</td><td>${money(v.exempt_amount)}</td><td>${money(v.taxable_amount)}</td></tr>`).join("");
    const tot = ts.total || {};

    $("results").innerHTML = `
      <div class="res-head">
        <div><h2>Analysis report</h2><p>${esc(tc.tax_year ? `Income year ${tc.tax_year} · Assessment year ${tc.assessment_year}` : "Consolidated across all uploaded accounts")} · ${esc(tc.taxpayer_category || "")}</p></div>
        <div class="actions">
          <button class="btn ghost small" id="dlJson" type="button">Download JSON</button>
          <button class="btn ghost small" id="printBtn" type="button">Print / PDF</button>
        </div>
      </div>

      <div class="kpis three">
        <div class="card kpi" style="--c:var(--green)"><div class="label">Total income</div><div class="value">${money(d.total_income)}</div></div>
        <div class="card kpi" style="--c:var(--brand)"><div class="label">Total taxable income</div><div class="value">${money(d.total_taxable_income)}</div></div>
        <div class="card kpi" style="--c:var(--red)"><div class="label">Total tax amount</div><div class="value">${money(d.total_tax_amount)}</div></div>
      </div>

      <div class="kpis">
        <div class="card kpi" style="--c:var(--green)"><div class="label">Total income</div><div class="value">${money(fo.total_income)}</div><div class="note">Excludes transfers &amp; loans</div></div>
        <div class="card kpi" style="--c:var(--red)"><div class="label">Total expenses</div><div class="value">${money(fo.total_expenses)}</div><div class="note">${esc(fo.total_transactions ?? 0)} transactions analysed</div></div>
        <div class="card kpi" style="--c:${net >= 0 ? "var(--green)" : "var(--red)"}"><div class="label">Net cash flow</div><div class="value ${net >= 0 ? "pos" : "neg"}">${net >= 0 ? "" : "−"}${money(Math.abs(net))}</div><div class="note">Income − expenses</div></div>
        <div class="card kpi" style="--c:var(--brand)"><div class="label">Internal transfers</div><div class="value">${money(fo.total_internal_transfers)}</div><div class="note">Between your own accounts</div></div>
      </div>

      <div class="card taxhero">
        <div>
          <span class="badge ${zero ? "zero" : ""}">${zero ? "NO TAX PAYABLE" : esc(humanStatus(tc.calculation_status)).toUpperCase()}</span>
          <div class="label">Estimated income tax payable</div>
          <div class="big">${money(payable)}</div>
          <div class="meter"><span style="width:${usedPct}%"></span></div>
          <div class="meter-cap">${usedPct.toFixed(0)}% of the ${money(thr)} tax-free limit used</div>
        </div>
        <div><div class="label">Taxable income</div><div class="mid">${money(taxable)}</div></div>
        <div><div class="label">Tax already deducted</div><div class="mid">${money(tc.tax_already_deducted)}</div></div>
        <div><div class="label">Minimum tax applied</div><div class="mid">${money(tc.minimum_tax)}</div></div>
      </div>

      <div class="two">
        <div class="card"><h2>Income breakdown</h2><p class="sub">Where your money came from</p>
          <div class="bars">${inc.map((i, k) => `
            <div class="bar-row ${num(i.amount) === 0 ? "zero-row" : ""}"><div class="top"><span>${esc(i.source)}</span><b>${money(i.amount)}</b></div>
            <div class="track"><span style="width:${pct(num(i.amount), maxInc)}%;--col:${COLORS[k % COLORS.length]}"></span></div></div>`).join("")}
          </div></div>
        <div class="card"><h2>Expense breakdown</h2><p class="sub">Where your money went</p>
          <div class="donut-wrap">${donut(exp, totExp)}
            <div class="legend">${exp.map((e, k) => `<div><i style="background:${COLORS[k % COLORS.length]}"></i><span title="${esc(e.category)}">${esc(e.category)}</span><b>${money(e.amount)}</b><em>${pct(num(e.amount), totExp).toFixed(0)}%</em></div>`).join("")}</div>
          </div></div>
      </div>

      <div class="two">
        <div class="card"><h2>Taxable income</h2><p class="sub">Gross income less exemptions, by source</p>
          <div class="scroll"><table><thead><tr><th>Source</th><th>Gross</th><th>Exempt</th><th>Taxable</th></tr></thead><tbody>
          ${taxRows}<tr class="total"><td>Total</td><td>${money(tot.gross_income)}</td><td>${money(tot.exempt_amount)}</td><td>${money(tot.taxable_income)}</td></tr></tbody></table></div></div>
        <div class="card"><h2>Tax computation</h2><p class="sub">Finance Act 2026 · ${esc(tc.currency || "BDT")}</p>
          <dl class="kv">
            ${row("Taxable income", money(taxable))}
            ${row("Tax-free threshold", money(thr))}
            ${row("Income above threshold", money(tc.income_above_threshold))}
            <div class="sep"></div>
            ${row("Gross tax (slabs)", money(tc.gross_tax_payable))}
            ${row("Investment tax rebate", "− " + money(tc.investment_tax_rebate))}
            ${row("Tax after rebate", money(tc.tax_after_rebate))}
            ${row("Minimum tax applied", money(tc.minimum_tax))}
            ${row("Tax already deducted", "− " + money(tc.tax_already_deducted))}
            <div class="sep"></div>
            <dt class="sum"><b>Total income tax payable</b></dt><dd class="sum">${money(payable)}</dd>
          </dl></div>
      </div>

      <div class="card"><h2>Tax slabs</h2><p class="sub">Progressive rates applied to your taxable income</p>
        <div class="scroll"><table><thead><tr><th>Slab</th><th>From</th><th>To</th><th>Rate</th><th>Income in slab</th><th>Tax</th></tr></thead><tbody>
        ${slabs.map((s) => `<tr class="${num(s.applicable_income) > 0 && num(s.tax_amount) > 0 ? "active" : ""}"><td>${esc(String(s.slab).replace(/\d+/, (n) => nf.format(+n)))}</td><td>${money(s.minimum_income)}</td><td>${s.maximum_income == null ? "No limit" : money(s.maximum_income)}</td><td><span class="pill ${num(s.tax_rate) === 0 ? "green" : ""}">${esc(s.tax_rate)}%</span></td><td>${money(s.applicable_income)}</td><td>${money(s.tax_amount)}</td></tr>`).join("")}
        </tbody></table></div></div>`;

    $("results").hidden = false;
    $("dlJson").addEventListener("click", () => {
      const a = document.createElement("a");
      a.href = URL.createObjectURL(new Blob([JSON.stringify(lastResult, null, 2)], { type: "application/json" }));
      a.download = "bank-analysis.json"; a.click(); URL.revokeObjectURL(a.href);
    });
    $("printBtn").addEventListener("click", () => window.print());
    $("results").scrollIntoView({ behavior: "smooth", block: "start" });
  }

  /* ---------- sample (for previewing the UI without the API) ---------- */
  const mk = (slab, lo, hi, rate, inc, tax) => ({ slab, minimum_income: lo, maximum_income: hi, tax_rate: rate, applicable_income: inc, tax_amount: tax });
  const SAMPLE = {
    total_income: 313940, total_taxable_income: 219791.67, total_tax_amount: 0,
    financial_overview: { total_income: 313940, total_expenses: 195980, total_internal_transfers: 60000, net_cash_flow: 117960, total_transactions: 70 },
    income_breakdown: [
      { source: "Salary", amount: 157000 }, { source: "House Rent", amount: 73500 }, { source: "Business Income", amount: 82000 },
      { source: "Agricultural Income", amount: 0 }, { source: "Capital Gain", amount: 0 }, { source: "Financial Assets Income", amount: 975 }, { source: "Other Income", amount: 0 },
    ],
    expense_breakdown: [
      { category: "Food and Groceries", amount: 26030 }, { category: "Cash Withdrawal", amount: 23000 }, { category: "Business Expenses", amount: 30350 },
      { category: "Utility Bills", amount: 11250 }, { category: "Transportation", amount: 8350 }, { category: "Medical and Healthcare", amount: 5900 },
      { category: "Shopping", amount: 9550 }, { category: "Other Expense", amount: 18350 },
    ],
    taxable_income_summary: {
      salary: { gross_income: 157000, exempt_amount: 52333.33, taxable_amount: 104666.67 },
      house_rent: { gross_income: 73500, exempt_amount: 18375, taxable_amount: 55125 },
      business_income: { gross_income: 82000, exempt_amount: 22000, taxable_amount: 60000 },
      agricultural: { gross_income: 0, exempt_amount: 0, taxable_amount: 0 },
      other_income: { gross_income: 0, exempt_amount: 0, taxable_amount: 0 },
      total: { gross_income: 312500, exempt_amount: 92708.33, taxable_income: 219791.67 },
    },
    tax_calculation: {
      tax_year: "2026-2027", assessment_year: "2027-2028", taxpayer_category: "GENERAL", currency: "BDT",
      taxable_income: 219791.67, tax_free_threshold: 400000, income_above_threshold: 0,
      tax_slabs: [mk("First 400000", 0, 400000, 0, 219791.67, 0), mk("Next 300000", 400000, 700000, 10, 0, 0), mk("Next 400000", 700000, 1100000, 15, 0, 0),
        mk("Next 500000", 1100000, 1600000, 20, 0, 0), mk("Next 2000000", 1600000, 3600000, 25, 0, 0), mk("Remaining Income", 3600000, null, 30, 0, 0)],
      gross_tax_payable: 0, investment_tax_rebate: 0, tax_after_rebate: 0, minimum_tax: 0, tax_already_deducted: 0, total_income_tax_payable: 0, calculation_status: "ESTIMATED",
    },
    summary: { total_income: 313940, total_expenses: 195980, total_taxable_income: 219791.67, estimated_tax: 0, net_tax_payable: 0 },
  };
})();
