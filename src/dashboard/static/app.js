const money = value => `$${Number(value || 0).toLocaleString(undefined,{minimumFractionDigits:2,maximumFractionDigits:2})}`;
const pct = value => `${Number(value || 0).toFixed(2)}%`;
const esc = value => String(value ?? "").replace(/[&<>"']/g, ch => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[ch]));
const inlineMd = value => esc(value)
  .replace(/`([^`]+)`/g, "<code>$1</code>")
  .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
  .replace(/\[([^\]]+)\]\((https?:\/\/[^)\s]+)\)/g, (_, label, url) => `<a href="${url}" target="_blank" rel="noopener noreferrer">${label}</a>`);
const list = values => `<ul>${(values || []).map(value => `<li>${esc(value)}</li>`).join("")}</ul>`;
const pills = values => (values || []).map(value => `<span class="pill">${esc(value)}</span>`).join("");
let availableDates = [];

async function load(selectedDate) {
  const url = selectedDate ? `/api/snapshot?date=${encodeURIComponent(selectedDate)}` : "/api/snapshot";
  const data = await fetch(url).then(response => response.json());
  document.querySelector("#updated").textContent = `Database snapshot refreshed ${new Date().toLocaleString()}`;
  renderDateContext(data.date_context);
  renderSummary(data.summary);
  renderTrade(data.paper_portfolio);
  renderResearch(data.research);
  renderTopStory(data.top_stories);
  renderNarrative(data.narratives);
}
function renderDateContext(context) {
  availableDates = context.available_dates;
  const input = document.querySelector("#dashboard-date");
  input.value = context.selected_date;
  const index = availableDates.indexOf(context.selected_date);
  document.querySelector("#previous-date").disabled = index <= 0;
  document.querySelector("#next-date").disabled = index < 0 || index >= availableDates.length - 1;
  document.querySelector("#date-note").textContent = availableDates.length
    ? `${availableDates.length} daily snapshots available. Narratives, research, and trade plans follow ${context.selected_date}.`
    : `No daily snapshots are stored yet. Showing ${context.selected_date}.`;
}
function renderSummary(s) {
  const metrics = [["Open positions",s.open_positions],["Invested",money(s.invested_market_value)],["Unrealized P&L",money(s.unrealized_pnl)]];
  document.querySelector("#summary").innerHTML = metrics.map(([label,value]) => `<div class="metric"><span class="muted">${label}</span><strong>${value}</strong></div>`).join("");
}
function renderTrade(data) {
  const positions = data.positions || [];
  const pendingBeliefs = data.pending_beliefs || [];
  const active = positions.filter(p => p.status !== "closed");
  const rows = positions.map(p => `<tr><td>${esc(p.symbol)}</td><td>${esc(p.status)}</td><td>${Number(p.qty).toFixed(3)}</td><td>${money(p.avg_entry_price)}</td><td>${money(p.current_price)}</td><td>${money(p.market_value)}</td><td class="${p.unrealized_pnl>=0?"positive":"negative"}">${money(p.unrealized_pnl)} (${pct(p.unrealized_pnl_pct)})</td><td>${money(p.stop_loss_price)} / ${money(p.take_profit_price)}</td><td>${money(p.initial_risk)} / ${money(p.one_r_dollars)}</td></tr>`).join("");
  const activeCards = active.map(renderActiveBeliefCard).join("");
  const pendingCards = pendingBeliefs.map(renderPendingBeliefCard).join("");
  const rawPositions = rows ? `<details class="raw-position-details"><summary>Position numbers</summary>${table(["Symbol","Status","Qty","Entry","Current","Market value","Unrealized P&L","Stop / Target","1R / Total R"],rows,"")}</details>` : "";
  document.querySelector("#portfolio").innerHTML = `<div class="belief-book-head"><div><h2>Belief Book</h2><p class="muted">${active.length} active belief${active.length === 1 ? "" : "s"} · ${pendingBeliefs.length} pending belief${pendingBeliefs.length === 1 ? "" : "s"}</p></div></div><h3 class="belief-section-title">Active Beliefs</h3><div class="belief-grid">${activeCards || '<article class="card"><p class="muted">No active beliefs. Run execute-beliefs with submit mode when a pending belief is ready.</p></article>'}</div><h3 class="belief-section-title">Pending Beliefs</h3><div class="belief-grid">${pendingCards || '<article class="card"><p class="muted">No pending beliefs for this date. Run manage-beliefs after research is complete.</p></article>'}</div>${rawPositions}`;
}
function renderActiveBeliefCard(p) {
  return `<article class="card belief-card active-belief"><div class="decision-head"><h3>${esc(p.symbol)}</h3>${pills([p.status, p.belief_hash ? `belief ${p.belief_hash}` : "belief"])}</div><p class="belief-text">${esc(p.belief || "No belief recorded for this position.")}</p><div class="risk-grid"><span><strong>${money(p.current_price)}</strong><small>Current</small></span><span><strong class="${p.unrealized_pnl>=0?"positive":"negative"}">${money(p.unrealized_pnl)}</strong><small>P&L</small></span><span><strong>${money(p.stop_loss_price)}</strong><small>Stop</small></span><span><strong>${money(p.take_profit_price)}</strong><small>Target</small></span><span><strong>${money(p.initial_risk)}</strong><small>1R / share</small></span><span><strong>${money(p.one_r_dollars)}</strong><small>Total 1R</small></span></div></article>`;
}
function renderPendingBeliefCard(b) {
  const oneR = b.one_r || {};
  const exitPlan = b.exit_plan || {};
  const riskItems = [
    ["Price", money(b.market_price)],
    ["Shares", b.position_size == null ? "" : Number(b.position_size).toLocaleString()],
    ["1R / share", oneR.one_r_per_share == null ? "" : money(oneR.one_r_per_share)],
    ["Total 1R", oneR.one_r_dollars == null ? "" : money(oneR.one_r_dollars)],
    ["Stop", exitPlan.stop_loss_price == null ? "" : money(exitPlan.stop_loss_price)],
    ["Target", exitPlan.take_profit_price == null ? "" : money(exitPlan.take_profit_price)]
  ].filter(([, value]) => value !== "");
  return `<article class="card belief-card pending-belief"><div class="decision-head"><h3>${esc(b.symbol)}</h3>${pills(["pending", b.belief_hash ? `belief ${b.belief_hash}` : "belief"])}</div><p class="belief-text">${esc(b.belief || "No belief text generated for this pending entry.")}</p>${riskItems.length ? `<div class="risk-grid">${riskItems.map(([label, value]) => `<span><strong>${value}</strong><small>${esc(label)}</small></span>`).join("")}</div>` : ""}<p class="weakest-link"><strong>Reasoning</strong><br>${esc(b.reasoning || "")}</p>${b.weakest_link ? `<p class="weakest-link"><strong>Weakest link</strong><br>${esc(b.weakest_link)}</p>` : ""}</article>`;
}
function renderDecisionCard(decision) {
  const rules = {...(decision.rules || {}), ...decision};
  const exitPlan = rules.exit_plan || {};
  const oneR = rules.one_r || {};
  const badges = [decision.action, decision.submitted ? "submitted" : "not submitted"].filter(Boolean);
  const riskItems = [
    ["Price", money(decision.market_price)],
    ["Shares", rules.position_size == null ? "" : Number(rules.position_size).toLocaleString()],
    ["1R / share", oneR.one_r_per_share == null ? "" : money(oneR.one_r_per_share)],
    ["Total 1R", oneR.one_r_dollars == null ? "" : money(oneR.one_r_dollars)],
    ["Stop", exitPlan.stop_loss_price == null ? "" : money(exitPlan.stop_loss_price)],
    ["Target", exitPlan.take_profit_price == null ? "" : money(exitPlan.take_profit_price)]
  ].filter(([, value]) => value !== "");
  return `<article class="card decision-card ${esc(decision.action || "")}"><div class="decision-head"><h3>${esc(decision.symbol || "Decision")}</h3>${pills(badges)}</div><p>${esc(decision.reasoning || "")}</p>${riskItems.length ? `<div class="risk-grid">${riskItems.map(([label, value]) => `<span><strong>${value}</strong><small>${esc(label)}</small></span>`).join("")}</div>` : ""}${rules.belief ? `<details><summary>Belief</summary><p class="belief-text">${esc(rules.belief)}</p></details>` : ""}${rules.weakest_link ? `<p class="weakest-link"><strong>Weakest link</strong><br>${esc(rules.weakest_link)}</p>` : ""}${decision.error ? `<p class="warn">${esc(decision.error)}</p>` : ""}</article>`;
}
function renderResearch(data) {
  if (!data.reports.length) {
    document.querySelector("#research").innerHTML = `<h2>Research Reports</h2><p class="muted">No completed research reports yet.</p>`;
    return;
  }
  const tabs = data.reports.map((r, index) => (
    `<button class="report-tab ${index === 0 ? "active" : ""}" data-report-index="${index}" title="${esc(reportTitle(r, index))}">${esc(reportTitle(r, index))}</button>`
  )).join("");
  const cards = data.reports.map((r, index) => {
    const markdown = r.markdown_report ? renderMarkdown(r.markdown_report) : `<p class="muted">No full report is stored for this research entry.</p>`;
    return `<article class="card report-card report-panel ${index === 0 ? "active" : ""}" data-report-index="${index}"><span class="pill">${esc(r.report_date)}</span><span class="pill">${esc(r.generated_at)}</span><div class="markdown-preview">${markdown}</div></article>`;
  }).join("");
  document.querySelector("#research").innerHTML = `<h2>Research Reports</h2><div class="report-tabs" role="tablist" aria-label="Research reports">${tabs}</div><div class="story-list">${cards}</div>`;
}
function reportTitle(report, index) {
  const heading = String(report.markdown_report || "").split(/\r?\n/).find(line => /^#\s+/.test(line));
  return heading ? heading.replace(/^#\s+/, "").replace(/^Research Report:\s*/i, "").trim() : `Report ${index + 1}`;
}
function renderMarkdown(markdown) {
  const lines = String(markdown || "").replace(/\r\n?/g, "\n").split("\n");
  const blocks = [];
  for (let i = 0; i < lines.length;) {
    const line = lines[i];
    if (!line.trim()) { i++; continue; }
    const heading = /^(#{1,6})\s+(.+)$/.exec(line);
    if (heading) {
      const level = Math.min(heading[1].length, 4);
      blocks.push(`<h${level}>${inlineMd(heading[2])}</h${level}>`);
      i++;
      continue;
    }
    if (/^\|.+\|$/.test(line.trim()) && i + 1 < lines.length && /^\|?[\s:-]+\|[\s|:-]+$/.test(lines[i + 1].trim())) {
      const headers = splitMarkdownRow(line);
      i += 2;
      const rows = [];
      while (i < lines.length && /^\|.+\|$/.test(lines[i].trim())) {
        rows.push(splitMarkdownRow(lines[i]));
        i++;
      }
      blocks.push(`<table><thead><tr>${headers.map(cell => `<th>${inlineMd(cell)}</th>`).join("")}</tr></thead><tbody>${rows.map(row => `<tr>${row.map(cell => `<td>${inlineMd(cell)}</td>`).join("")}</tr>`).join("")}</tbody></table>`);
      continue;
    }
    if (/^\s*[-*]\s+/.test(line)) {
      const items = [];
      while (i < lines.length && /^\s*[-*]\s+/.test(lines[i])) {
        items.push(lines[i].replace(/^\s*[-*]\s+/, ""));
        i++;
      }
      blocks.push(`<ul>${items.map(item => `<li>${inlineMd(item)}</li>`).join("")}</ul>`);
      continue;
    }
    if (/^\s*\d+\.\s+/.test(line)) {
      const items = [];
      while (i < lines.length && /^\s*\d+\.\s+/.test(lines[i])) {
        items.push(lines[i].replace(/^\s*\d+\.\s+/, ""));
        i++;
      }
      blocks.push(`<ol>${items.map(item => `<li>${inlineMd(item)}</li>`).join("")}</ol>`);
      continue;
    }
    const paragraph = [];
    while (i < lines.length && lines[i].trim() && !/^(#{1,6})\s+/.test(lines[i]) && !/^\s*[-*]\s+/.test(lines[i]) && !/^\s*\d+\.\s+/.test(lines[i]) && !/^\|.+\|$/.test(lines[i].trim())) {
      paragraph.push(lines[i].trim());
      i++;
    }
    blocks.push(`<p>${inlineMd(paragraph.join(" "))}</p>`);
  }
  return blocks.join("");
}
function splitMarkdownRow(line) {
  return line.trim().replace(/^\|/, "").replace(/\|$/, "").split("|").map(cell => cell.trim());
}
function renderTopStory(data) {
  const batch = data.batches[0];
  const cards = data.ranked_narratives.map(n => `<article class="card top-story-card"><div class="story-rank">#${n.rank}</div><div><span class="pill">${n.source_narrative_ids.length} source ${n.source_narrative_ids.length === 1 ? "story" : "stories"}</span><h3>${esc(n.title)}</h3><p>${esc(n.story_body)}</p><p class="selection-reason"><strong>Why it made the cut</strong><br>${esc(n.ranking_reason)}</p></div></article>`).join("");
  const batchSummary = batch ? `<article class="card ranker-summary"><span class="pill">${esc(batch.status)}</span><span class="pill">${esc(batch.ranker_model)}</span><p><strong>${batch.ranked_count || 0}</strong> top stories selected from <strong>${batch.candidate_count}</strong> candidates.</p><p class="muted">Source window: ${esc(batch.filter_since_date || "open")} to ${esc(batch.filter_until_date || "open")}</p></article>` : "";
  document.querySelector("#top-story").innerHTML = `<h2>Top Stories</h2><p class="section-intro muted">Merged and ranked market narratives chosen for deeper research.</p>${batchSummary}<div class="story-list">${cards || '<article class="card"><p class="muted">No ranked top stories for this date. Run the narrative ranker and import its result to populate this view.</p></article>'}</div>`;
}
function renderNarrative(data) {
  const cards = data.narratives.map(n => `<article class="card"><span class="pill">${esc(n.narrative_date)}</span><span class="pill">${esc(n.ranking_status)}</span><span class="pill">${esc(n.research_status)}</span><h3>${esc(n.title)}</h3><p>${esc(n.story_body)}</p></article>`).join("");
  const episodes = data.episodes.map(e => `<tr><td>${esc(e.channel_name)}</td><td><a href="${esc(e.source_url)}">${esc(e.title)}</a></td><td>${esc(e.published_at)}</td><td>${Number(e.source_age_hours_at_processing || 0).toFixed(1)}h</td></tr>`).join("");
  document.querySelector("#narrative").innerHTML = `<h2>Episodes</h2>${table(["Channel","Episode","Published","Delay at processing"],episodes,"No episodes yet.")}<h2>Narrative Leads</h2><div class="grid">${cards}</div>`;
}
function table(headers, rows, empty) {
  return `<table><thead><tr>${headers.map(h=>`<th>${h}</th>`).join("")}</tr></thead><tbody>${rows || `<tr><td colspan="${headers.length}" class="muted">${empty}</td></tr>`}</tbody></table>`;
}
document.querySelectorAll(".tab").forEach(button => button.addEventListener("click", () => {
  document.querySelectorAll(".tab,.panel").forEach(item => item.classList.remove("active"));
  button.classList.add("active"); document.querySelector(`#${button.dataset.tab}`).classList.add("active");
}));
document.querySelector("#research").addEventListener("click", event => {
  const button = event.target.closest(".report-tab");
  if (!button) return;
  const index = button.dataset.reportIndex;
  document.querySelectorAll("#research .report-tab,#research .report-panel").forEach(item => {
    item.classList.toggle("active", item.dataset.reportIndex === index);
  });
});
document.querySelector("#refresh").addEventListener("click", () => load(document.querySelector("#dashboard-date").value));
document.querySelector("#dashboard-date").addEventListener("change", event => load(event.target.value));
document.querySelector("#previous-date").addEventListener("click", () => moveDate(-1));
document.querySelector("#next-date").addEventListener("click", () => moveDate(1));
function moveDate(offset) {
  const index = availableDates.indexOf(document.querySelector("#dashboard-date").value);
  if (availableDates[index + offset]) load(availableDates[index + offset]);
}
load().catch(error => document.querySelector("#updated").textContent = `Failed to load dashboard: ${error.message}`);
