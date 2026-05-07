const form = document.getElementById("search-form");
const queryInput = document.getElementById("query");
const submitBtn = document.getElementById("submit-btn");
const meta = document.getElementById("meta");
const resultsEl = document.getElementById("results");

form.addEventListener("submit", async (e) => {
  e.preventDefault();
  const query = queryInput.value.trim();
  const target = document.querySelector('input[name="target"]:checked').value;
  if (!query) return;

  submitBtn.disabled = true;
  submitBtn.textContent = "Searching…";
  resultsEl.innerHTML = "";
  meta.classList.add("hidden");

  try {
    const res = await fetch("/api/search", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ query, target_country: target, top_k: 5 }),
    });
    const body = await res.json();
    if (!res.ok) {
      const msg = body?.error?.message || `HTTP ${res.status}`;
      resultsEl.innerHTML = `<div class="error">${escapeHtml(msg)}</div>`;
      return;
    }
    renderMeta(body);
    renderResults(body.results);
  } catch (err) {
    resultsEl.innerHTML = `<div class="error">Request failed: ${escapeHtml(err.message)}</div>`;
  } finally {
    submitBtn.disabled = false;
    submitBtn.textContent = "Search";
  }
});

function renderMeta(body) {
  const q = body.query;
  meta.classList.remove("hidden");
  meta.innerHTML = `
    Query interpreted as <strong>${escapeHtml(q.type)}</strong>
    ${q.hs_anchor ? `· HS6 anchor <code>${escapeHtml(q.hs_anchor)}</code>` : "· no HS6 anchor"}
    · target <strong>${escapeHtml(body.target_country)}</strong>
    · ${body.results.length} result${body.results.length === 1 ? "" : "s"}
    · ${body.elapsed_ms} ms
  `;
}

function renderResults(results) {
  if (!results || results.length === 0) {
    resultsEl.innerHTML = `<div class="empty">No results.</div>`;
    return;
  }
  resultsEl.innerHTML = results.map(renderCard).join("");
}

function renderCard(r) {
  const total = Number(r.score?.total ?? 0);
  const fillClass = total >= 80 ? "high" : total >= 60 ? "med" : total >= 40 ? "low" : "veryLow";
  const labelClass = ({
    "Exact Match": "label-exact",
    "Likely Match": "label-likely",
    "Partial Match": "label-partial",
    "Manual Review Required": "label-manual",
  }[r.label]) || "label-manual";

  const tariffNote = r.tariff?.notes ? ` · ${escapeHtml(r.tariff.notes)}` : "";
  const tariffLine = r.tariff?.rate != null
    ? `<span>Tariff: <strong>${r.tariff.rate}%</strong> (${escapeHtml(r.tariff.type || "n/a")})${tariffNote}</span>`
    : `<span>Tariff: n/a</span>`;

  const refs = (r.references || []).map(ref =>
    ref.url
      ? `<a href="${escapeHtml(ref.url)}" target="_blank" rel="noopener">${escapeHtml(ref.title)}</a>`
      : escapeHtml(ref.title)
  ).join(" · ") || '<span class="caveat">no source</span>';

  const elems = r.declaration_elements || [];
  const elemBlock = elems.length
    ? `<details class="elements">
         <summary>📋 Customs declaration elements (${elems.length}) — required when filing CN customs</summary>
         <ul>
           ${elems.map(e => `
             <li>
               <span class="elem-name">${escapeHtml(e.name)}</span>
               ${e.name !== e.name_zh ? `<span class="elem-zh">(${escapeHtml(e.name_zh)})</span>` : ""}
               ${e.required ? '<span class="elem-req">required</span>' : '<span class="elem-opt">optional</span>'}
             </li>`).join("")}
         </ul>
       </details>`
    : "";

  const tariffExtras = [
    r.tariff?.vat_rate != null ? `VAT ${r.tariff.vat_rate}%` : null,
    r.tariff?.general_rate != null ? `General ${r.tariff.general_rate}%` : null,
    r.tariff?.applied_rate_partner != null ? `Applied (CN↔ID) ${r.tariff.applied_rate_partner}%` : null,
  ].filter(Boolean).join(" · ");
  const tariffExtraLine = tariffExtras
    ? `<div class="tariff"><span>${escapeHtml(tariffExtras)}</span></div>`
    : "";

  const bases = (r.explanation?.basis || []).map(b =>
    `<span class="basis-tag">${escapeHtml(b)}</span>`
  ).join("");

  const divergence = r.explanation?.divergence
    ? `<div class="divergence">⚠ ${escapeHtml(r.explanation.divergence)}</div>` : "";

  return `
    <article class="card">
      <div class="card-head">
        <div>
          <div class="code">${escapeHtml(r.code || "—")}</div>
          <div class="desc-local">HS6 ${escapeHtml(r.hs6 || "")} · ${escapeHtml(r.country || "")}</div>
        </div>
        <span class="label-badge ${labelClass}">${escapeHtml(r.label)}</span>
      </div>

      <div class="desc">${escapeHtml(r.description || "")}</div>
      ${r.description_local ? `<div class="desc-local">${escapeHtml(r.description_local)}</div>` : ""}

      <div class="tariff">${tariffLine}</div>
      ${tariffExtraLine}
      ${elemBlock}

      <div class="score-bar">
        <div class="score-fill ${fillClass}" style="width:${total}%"></div>
        <div class="score-text">Confidence ${total.toFixed(0)}/100</div>
      </div>

      <div class="subscores">
        ${subscore("HS prefix", r.score?.hs_prefix, 40)}
        ${subscore("Semantic", r.score?.semantic, 30)}
        ${subscore("Structure", r.score?.structure, 20)}
        ${subscore("Heuristic", r.score?.heuristic, 10)}
      </div>

      <div class="explanation">
        <p class="summary">${escapeHtml(r.explanation?.summary || "")}</p>
        <div class="basis">${bases}</div>
        ${divergence}
        <div class="caveat">${escapeHtml(r.explanation?.caveat || "")}</div>
      </div>

      <div class="refs">📚 ${refs}</div>
    </article>
  `;
}

function subscore(label, val, max) {
  const v = Number(val ?? 0);
  return `
    <div class="subscore">
      <div class="subscore-label">${escapeHtml(label)}</div>
      <div class="subscore-value">${v.toFixed(1)} / ${max}</div>
    </div>
  `;
}

function escapeHtml(s) {
  if (s == null) return "";
  return String(s)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}
