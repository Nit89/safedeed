/**
 * SafeDeed — Frontend JavaScript
 *
 * Handles:
 *  - Form submission → POST /api/verify
 *  - SSE connection → /api/verify/{id}/stream
 *  - Live agent status updates
 *  - Report rendering
 */

// ── State ────────────────────────────────────────────────────────────────

let currentReportId = null;
let currentReport = null;
let eventSource = null;
let verifyStartTime = null;
let timerInterval = null;
let totalAgents = 0;
let completedAgents = 0;

// ── DOM Elements ─────────────────────────────────────────────────────────

const stateSelect = document.getElementById("state");
const verifyForm = document.getElementById("verify-form");
const verifyBtn = document.getElementById("btn-verify");
const agentsSection = document.getElementById("agents-section");
const agentGrid = document.getElementById("agent-grid");
const logPanel = document.getElementById("log-panel");
const logContent = document.getElementById("log-content");
const reportSection = document.getElementById("report-section");

// ── Init: Load states ────────────────────────────────────────────────────

async function loadStates() {
    try {
        const resp = await fetch("/api/states");
        const data = await resp.json();
        data.states.forEach((s) => {
            const opt = document.createElement("option");
            opt.value = s.key;
            opt.textContent = s.name;
            stateSelect.appendChild(opt);
        });
    } catch (e) {
        console.error("Failed to load states:", e);
    }
}

loadStates();

// ── Toggle KMC fields based on state selection ───────────────────────────

stateSelect.addEventListener("change", () => {
    const isWB = stateSelect.value === "west_bengal";
    document.getElementById("kmc-fields").style.display = isWB ? "grid" : "none";
    document.getElementById("wb-reg-fields").style.display = isWB ? "grid" : "none";
});

// ── Form Submission ──────────────────────────────────────────────────────

verifyForm.addEventListener("submit", async (e) => {
    e.preventDefault();

    const formData = {
        state: document.getElementById("state").value,
        district: document.getElementById("district").value.trim(),
        city: document.getElementById("city").value.trim(),
        address: document.getElementById("address").value.trim(),
        survey_number: document.getElementById("survey_number").value.trim(),
        owner_name: document.getElementById("owner_name").value.trim(),
        listing_url: document.getElementById("listing_url").value.trim(),
        project_name: document.getElementById("project_name").value.trim(),
        // KMC-specific
        kmc_ward: document.getElementById("kmc_ward").value.trim(),
        kmc_street_name: document.getElementById("kmc_street_name").value.trim(),
        kmc_premises_no: document.getElementById("kmc_premises_no").value.trim(),
        kmc_assessee_no: document.getElementById("kmc_assessee_no").value.trim(),
        // WB Registration-specific
        wb_reg_year: document.getElementById("wb_reg_year").value.trim(),
        wb_thana: document.getElementById("wb_thana").value.trim(),
        wb_localbody: document.getElementById("wb_localbody").value.trim(),
        // CERSAI — disabled for now
        cersai_immovable_category: "",
        plot_number: "",
        house_flat_number: "",
        floor_no: "",
        building_name: "",
        street_name: "",
        pocket: "",
        locality_sector: "",
        pin_code: "",
    };

    if (!formData.state) {
        alert("Please select a state.");
        return;
    }

    if (!formData.owner_name && !formData.survey_number && !formData.listing_url) {
        alert("Please provide at least an owner name, survey number, or listing URL.");
        return;
    }

    // Disable button
    verifyBtn.disabled = true;
    verifyBtn.textContent = "Starting verification...";

    // Clear previous results
    agentGrid.innerHTML = "";
    logContent.innerHTML = "";
    reportSection.classList.remove("active");
    reportSection.innerHTML = "";

    // Reset progress
    totalAgents = 0;
    completedAgents = 0;
    updateProgress();
    startTimer();

    try {
        const resp = await fetch("/api/verify", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(formData),
        });

        const data = await resp.json();
        currentReportId = data.report_id;

        // Show agent section
        agentsSection.classList.add("active");
        logPanel.classList.add("active");

        // Connect SSE
        connectSSE(currentReportId);
    } catch (e) {
        console.error("Failed to start verification:", e);
        verifyBtn.disabled = false;
        verifyBtn.textContent = "Verify Property";
        alert("Failed to start verification. Check console for details.");
    }
});

// ── SSE Connection ───────────────────────────────────────────────────────

function connectSSE(reportId) {
    if (eventSource) eventSource.close();

    eventSource = new EventSource(`/api/verify/${reportId}/stream`);

    eventSource.onmessage = (event) => {
        const msg = JSON.parse(event.data);
        handleEvent(msg);
    };

    eventSource.onerror = () => {
        console.log("SSE connection closed");
        eventSource.close();
    };
}

function handleEvent(msg) {
    switch (msg.type) {
        case "agents_initialized":
            renderAgentCards(msg.data.agents);
            totalAgents = msg.data.agents.length;
            completedAgents = 0;
            updateProgress();
            break;

        case "agent_status":
            updateAgentStatus(msg.data.agent, msg.data.status);
            break;

        case "screenshot":
            updateAgentScreenshot(msg.data.agent, msg.data.image);
            break;

        case "live_preview":
            updateAgentLivePreview(msg.data.agent, msg.data.url);
            break;

        case "agent_log":
            appendLog(msg.data.agent, msg.data.message);
            updateAgentLog(msg.data.agent, msg.data.message);
            break;

        case "agent_complete":
            updateAgentComplete(msg.data.agent, msg.data.status, msg.data.data);
            completedAgents++;
            updateProgress();
            break;

        case "listing_scraped":
            appendLog("scraper", "Listing scraped successfully");
            break;

        case "report_ready":
            stopTimer();
            renderReport(msg.data);
            verifyBtn.disabled = false;
            verifyBtn.textContent = "Verify Another Property";
            if (eventSource) eventSource.close();
            break;

        case "error":
            stopTimer();
            appendLog("system", `Error: ${msg.data.message}`);
            verifyBtn.disabled = false;
            verifyBtn.textContent = "Verify Property";
            break;

        case "heartbeat":
            break;
    }
}

// ── Agent Card Rendering ─────────────────────────────────────────────────

function renderAgentCards(agents) {
    agentGrid.innerHTML = "";
    agents.forEach((agent, i) => {
        const card = document.createElement("div");
        card.className = "agent-card agent-card-enter";
        card.id = `agent-${agent.id}`;
        card.style.animationDelay = `${i * 0.08}s`;
        card.innerHTML = `
            <div class="agent-card-header">
                <h3>${formatCategory(agent.category).split(" ")[0]} ${agent.name}</h3>
                <span class="agent-status status-queued" id="status-${agent.id}">
                    <span class="spinner"></span> Queued
                </span>
            </div>
            <div class="agent-category">${formatCategory(agent.category)}</div>
            <div class="agent-log" id="agentlog-${agent.id}"></div>
            <div class="agent-screenshot" id="screenshot-${agent.id}" style="display:none;"></div>
        `;
        agentGrid.appendChild(card);
    });
}

function updateAgentStatus(agentId, status) {
    const card = document.getElementById(`agent-${agentId}`);
    const statusEl = document.getElementById(`status-${agentId}`);
    if (!card || !statusEl) return;

    // Remove old status classes
    card.classList.remove("running", "extracting", "completed", "failed");
    card.classList.add(status);

    const labels = {
        queued: '<span class="spinner"></span> Queued',
        running: '<span class="spinner"></span> Running',
        extracting: '<span class="spinner"></span> Extracting',
        completed: "✓ Done",
        failed: "✗ Failed",
    };

    statusEl.className = `agent-status status-${status}`;
    statusEl.innerHTML = labels[status] || status;
}

function updateAgentScreenshot(agentId, base64Image) {
    const container = document.getElementById(`screenshot-${agentId}`);
    if (!container) return;
    container.style.display = "block";
    let img = container.querySelector("img");
    if (!img) {
        container.innerHTML = '<img src="" alt="Live browser">';
        img = container.querySelector("img");
    }
    img.src = `data:image/png;base64,${base64Image}`;
}

function updateAgentLivePreview(agentId, previewUrl) {
    const container = document.getElementById(`screenshot-${agentId}`);
    if (!container || !previewUrl) return;

    container.style.display = "block";
    const safeUrl = escapeHtml(previewUrl);
    container.innerHTML = `
        <div class="live-preview-wrap">
            <div class="live-preview-header">
                <span class="live-badge">🔴 LIVE</span>
                <a href="${safeUrl}" target="_blank" rel="noopener" class="preview-link">Open in new tab ↗</a>
            </div>
            <iframe
                src="${safeUrl}"
                title="TinyFish live preview"
                allow="clipboard-read; clipboard-write"
                sandbox="allow-scripts allow-same-origin allow-forms allow-popups"
                style="width:100%; height:320px; border:0; border-radius:0 0 12px 12px; background:#111827;"
                loading="eager">
            </iframe>
        </div>
    `;
    // Scroll the card into view so user sees the live preview
    const card = document.getElementById(`agent-${agentId}`);
    if (card) card.scrollIntoView({ behavior: "smooth", block: "nearest" });
}

function updateAgentLog(agentId, message) {
    const logEl = document.getElementById(`agentlog-${agentId}`);
    if (!logEl) return;
    const entry = document.createElement("div");
    entry.className = "log-entry";
    entry.textContent = message;
    logEl.appendChild(entry);
    logEl.scrollTop = logEl.scrollHeight;
}

function updateAgentComplete(agentId, status, data) {
    updateAgentStatus(agentId, status);
}

// ── Global Log Panel ─────────────────────────────────────────────────────

function appendLog(agentId, message) {
    const line = document.createElement("div");
    line.className = "log-line";
    line.innerHTML = `<span class="agent-label">[${agentId}]</span> ${escapeHtml(message)}`;
    logContent.appendChild(line);
    logPanel.scrollTop = logPanel.scrollHeight;
}

// ── Report Rendering ─────────────────────────────────────────────────────

function renderReport(report) {
    currentReport = report;
    reportSection.classList.add("active");

    const riskClass = `risk-${report.overall_risk}`;
    const riskIcon  = { safe: "✓", caution: "⚠", danger: "✗", unknown: "?" };
    const riskLabel = {
        safe:    "✓  SAFE — Low Risk",
        caution: "⚠  CAUTION — Review Needed",
        danger:  "✗  DANGER — High Risk",
        unknown: "?  UNKNOWN — Insufficient Data",
    };

    const generatedAt = new Date().toLocaleString("en-IN", {
        day: "2-digit", month: "long", year: "numeric",
        hour: "2-digit", minute: "2-digit",
    });

    // ── Risk flags — separate cross-verification from portal flags ─────
    let portalFlagsHtml = "";
    let crossFlagsHtml = "";
    if (report.risk_flags && report.risk_flags.length) {
        report.risk_flags.forEach((flag) => {
            const html = `
                <div class="flag-card">
                    <div class="flag-icon ${flag.level}">${riskIcon[flag.level] || "?"}</div>
                    <div class="flag-content">
                        <h4>${escapeHtml(flag.title)}</h4>
                        <p>${escapeHtml(flag.detail)}</p>
                        <div class="flag-source">Source: ${escapeHtml(flag.source)}</div>
                    </div>
                </div>`;
            if (flag.source === "Cross-Portal Analysis" || flag.category === "Cross-Verification") {
                crossFlagsHtml += html;
            } else {
                portalFlagsHtml += html;
            }
        });
    }
    if (!portalFlagsHtml) portalFlagsHtml = '<p class="no-data-text">No portal-specific risk flags.</p>';
    if (!crossFlagsHtml) crossFlagsHtml = '<p class="no-data-text">Insufficient data for cross-verification.</p>';

    // ── Per-agent portal findings ────────────────────────────────────────
    let agentFindingsHtml = "";
    if (report.agents) {
        Object.values(report.agents).forEach((agent) => {
            const st = agent.status || "unknown";
            const stIcon  = st === "completed" ? "✓" : st === "failed" ? "✗" : "–";
            const stClass = st === "completed" ? "af-ok" : st === "failed" ? "af-fail" : "af-skip";
            const data = agent.structured_data || {};

            let dataInner = "";
            if (data.__raw__) {
                dataInner = `<div class="finding-note">Raw data captured (LLM normalization pending)</div>`;
            } else if (data.error) {
                dataInner = `<div class="finding-note finding-error">Error: ${escapeHtml(String(data.error))}</div>`;
            } else {
                const entries = Object.entries(data).filter(([k]) => k !== "raw_preview");
                if (entries.length) {
                    const rows = entries.map(([k, v]) => {
                        const label = k.replace(/_/g, " ");
                        let val = v;
                        if (Array.isArray(v)) {
                            val = v.length
                                ? v.map(item => typeof item === "object" ? JSON.stringify(item) : String(item)).join("; ")
                                : "None";
                        } else if (typeof v === "object" && v !== null) {
                            val = JSON.stringify(v);
                        } else {
                            val = String(v ?? "—");
                        }
                        return `<tr>
                            <td class="ft-label">${escapeHtml(label)}</td>
                            <td class="ft-value">${escapeHtml(val)}</td>
                        </tr>`;
                    }).join("");
                    dataInner = `<table class="finding-table">${rows}</table>`;
                } else {
                    dataInner = `<div class="finding-note">No data extracted from this portal.</div>`;
                }
            }

            agentFindingsHtml += `
                <div class="agent-finding-card">
                    <div class="agent-finding-header">
                        <span class="af-status-icon ${stClass}">${stIcon}</span>
                        <div class="af-title-block">
                            <div class="af-name">${escapeHtml(agent.name)}</div>
                            <div class="af-cat">${formatCategory(agent.category)}</div>
                        </div>
                        <span class="af-status-badge status-${st}">${st}</span>
                    </div>
                    <div class="af-body">${dataInner}</div>
                </div>`;
        });
    }

    // ── Build confidence bar ─────────────────────────────────────────────
    const confidence = report.confidence_score || 0;
    const confColor = confidence >= 70 ? "var(--green)" : confidence >= 40 ? "var(--yellow)" : "var(--red)";
    const confHtml = `
        <div class="confidence-meter">
            <div class="conf-header">
                <span class="conf-label">Data Confidence</span>
                <span class="conf-value" style="color:${confColor}">${confidence}%</span>
            </div>
            <div class="conf-bar-wrap">
                <div class="conf-bar-fill" style="width:${confidence}%;background:${confColor}"></div>
            </div>
            <div class="conf-hint">${confidence >= 70 ? "High confidence — multiple portals verified" : confidence >= 40 ? "Moderate — some portals returned data" : "Low — most portals failed or returned no data"}</div>
        </div>`;

    // ── Build narrative summary ───────────────────────────────────────────
    const narrativeHtml = report.narrative_summary
        ? `<div class="narrative-summary">
               <div class="narrative-icon">📝</div>
               <div class="narrative-text">${escapeHtml(report.narrative_summary)}</div>
           </div>`
        : "";

    // ── Assemble full report ─────────────────────────────────────────────
    reportSection.innerHTML = `
        <!-- Download bar (hidden when printing) -->
        <div class="pdf-download-bar no-print">
            <div class="pdf-bar-info">
                <span class="pdf-bar-status ${riskClass}-text">
                    ${riskLabel[report.overall_risk] || "UNKNOWN"}
                </span>
                <span class="pdf-bar-hint">Report ready — save a local copy</span>
            </div>
            <button class="btn-download-pdf" onclick="window.print()">
                ↓&nbsp;&nbsp;Download PDF
            </button>
        </div>

        <!-- Printable report area -->
        <div id="pdf-report">

            <!-- Letterhead (shown only when printing) -->
            <div class="pdf-letterhead pdf-only">
                <div class="pdf-lh-brand">🛡️ SafeDeed</div>
                <div class="pdf-lh-sub">AI-Powered Property Verification Report</div>
                <div class="pdf-lh-date">Generated: ${generatedAt}</div>
            </div>

            <!-- Report header -->
            <div class="report-header">
                <div class="report-header-left">
                    <h2>Verification Report</h2>
                    <table class="prop-summary-table">
                        <tr>
                            <td>Address</td>
                            <td>${escapeHtml(report.property.address || "—")}</td>
                        </tr>
                        <tr>
                            <td>District / City</td>
                            <td>${escapeHtml([report.property.district, report.property.city].filter(Boolean).join(", ") || "—")}</td>
                        </tr>
                        <tr>
                            <td>Owner / Seller</td>
                            <td>${escapeHtml(report.property.owner_name || "—")}</td>
                        </tr>
                        <tr>
                            <td>Survey / Plot No</td>
                            <td>${escapeHtml(report.property.survey_number || "—")}</td>
                        </tr>
                        <tr>
                            <td>Report ID</td>
                            <td class="report-id-mono">${escapeHtml(report.report_id)}</td>
                        </tr>
                        <tr>
                            <td>Generated</td>
                            <td>${generatedAt}</td>
                        </tr>
                    </table>
                </div>
                <div class="report-header-right">
                    <div class="overall-risk ${riskClass}">
                        ${riskLabel[report.overall_risk] || "UNKNOWN"}
                    </div>
                    ${buildScoreRing(report)}
                    ${confHtml}
                </div>
            </div>

            <!-- Narrative summary -->
            ${narrativeHtml}

            <!-- Risk flags section -->
            <div class="report-section-title">Risk Assessment</div>
            <div class="flags-grid">${portalFlagsHtml}</div>

            <!-- Cross-verification section -->
            <div class="report-section-title">🔗 Cross-Portal Verification</div>
            <div class="cross-verify-hint">Data compared across multiple government portals for consistency</div>
            <div class="flags-grid">${crossFlagsHtml}</div>

            <!-- Portal findings section -->
            <div class="report-section-title">Portal-wise Findings</div>
            <div class="agent-findings-grid">${agentFindingsHtml || '<p class="no-data-text">No agent findings available.</p>'}</div>

            <!-- Disclaimer -->
            <div class="pdf-disclaimer">
                <strong>Disclaimer:</strong> This report is generated by AI agents that extract data from publicly available government portals.
                It is intended as a preliminary due-diligence tool only and does not constitute legal advice.
                Always verify with a licensed property lawyer before completing any real estate transaction.
                SafeDeed and TinyFish are not responsible for the accuracy or completeness of data shown.
            </div>

        </div>
    `;

    reportSection.scrollIntoView({ behavior: "smooth" });
}

// ── Helpers ──────────────────────────────────────────────────────────────

// ── Progress Tracker + Timer ─────────────────────────────────────────────

function updateProgress() {
    const fill = document.getElementById("progress-bar-fill");
    const text = document.getElementById("progress-text");
    if (!fill || !text) return;
    const pct = totalAgents > 0 ? Math.round((completedAgents / totalAgents) * 100) : 0;
    fill.style.width = pct + "%";
    text.textContent = `${completedAgents} / ${totalAgents} agents complete`;
}

function startTimer() {
    verifyStartTime = Date.now();
    if (timerInterval) clearInterval(timerInterval);
    timerInterval = setInterval(() => {
        const el = document.getElementById("progress-timer");
        if (el) el.textContent = `⏱ ${Math.floor((Date.now() - verifyStartTime) / 1000)}s`;
    }, 1000);
}

function stopTimer() {
    if (timerInterval) { clearInterval(timerInterval); timerInterval = null; }
    const el = document.getElementById("progress-timer");
    if (el && verifyStartTime) {
        const secs = Math.floor((Date.now() - verifyStartTime) / 1000);
        el.textContent = `✓ ${secs}s total`;
        el.classList.add("timer-done");
    }
}

// ── Score Ring SVG Builder ───────────────────────────────────────────────

function buildScoreRing(report) {
    const flags = report.risk_flags || [];
    const safe    = flags.filter(f => f.level === "safe").length;
    const caution = flags.filter(f => f.level === "caution").length;
    const danger  = flags.filter(f => f.level === "danger").length;
    const total   = flags.length || 1;
    const score   = Math.max(0, Math.round(((safe * 1.0 + caution * 0.4) / total) * 100));

    const riskColor = report.overall_risk === "safe" ? "var(--green)"
        : report.overall_risk === "caution" ? "var(--yellow)"
        : report.overall_risk === "danger" ? "var(--red)" : "var(--text-dim)";

    const circumference = 2 * Math.PI * 54;
    const offset = circumference - (score / 100) * circumference;

    return `
    <div class="score-ring-wrap">
        <svg class="score-ring" viewBox="0 0 120 120">
            <circle cx="60" cy="60" r="54" fill="none" stroke="var(--border)" stroke-width="8"/>
            <circle cx="60" cy="60" r="54" fill="none" stroke="${riskColor}" stroke-width="8"
                stroke-dasharray="${circumference}" stroke-dashoffset="${offset}"
                stroke-linecap="round" transform="rotate(-90 60 60)"
                class="score-ring-arc"/>
        </svg>
        <div class="score-ring-label">
            <div class="score-ring-num" style="color:${riskColor}">${score}</div>
            <div class="score-ring-sub">/ 100</div>
        </div>
    </div>
    <div class="score-ring-legend">
        <span class="srl-item"><span class="srl-dot" style="background:var(--green)"></span>${safe} safe</span>
        <span class="srl-item"><span class="srl-dot" style="background:var(--yellow)"></span>${caution} caution</span>
        <span class="srl-item"><span class="srl-dot" style="background:var(--red)"></span>${danger} danger</span>
    </div>`;
}

// ── Main helpers ─────────────────────────────────────────────────────────

function formatCategory(cat) {
    const labels = {
        land_records: "📋 Land Records",
        registration: "📝 Registration / Deed",
        encumbrance: "🔒 Encumbrance Certificate",
        market_value: "💲 Market Value",
        property_tax: "💰 Property Tax",
        cersai: "🏦 CERSAI — Lien Check",
        ecourts: "⚖️ Court Records",
        rera: "🏗️ RERA Verification",
    };
    return labels[cat] || cat;
}

function escapeHtml(text) {
    const div = document.createElement("div");
    div.textContent = text;
    return div.innerHTML;
}

// ── Report History ───────────────────────────────────────────────────────

async function loadReportHistory() {
    const container = document.getElementById("report-history");
    if (!container) return;
    try {
        const resp = await fetch("/api/reports");
        const data = await resp.json();
        if (!data.reports || data.reports.length === 0) {
            container.style.display = "none";
            return;
        }
        container.style.display = "block";
        const list = container.querySelector(".history-list");
        list.innerHTML = "";
        data.reports.forEach((r) => {
            const riskBadge = {
                safe: '<span class="hist-badge hist-safe">SAFE</span>',
                caution: '<span class="hist-badge hist-caution">CAUTION</span>',
                danger: '<span class="hist-badge hist-danger">DANGER</span>',
                unknown: '<span class="hist-badge hist-unknown">UNKNOWN</span>',
            };
            const date = new Date(r.created_at).toLocaleDateString("en-IN", {
                day: "2-digit", month: "short", year: "numeric",
            });
            const item = document.createElement("div");
            item.className = "history-item";
            item.innerHTML = `
                <div class="hist-info">
                    <div class="hist-addr">${escapeHtml(r.address)}</div>
                    <div class="hist-meta">${escapeHtml(r.owner_name)} · ${date}</div>
                </div>
                ${riskBadge[r.overall_risk] || riskBadge.unknown}
            `;
            item.addEventListener("click", () => loadExistingReport(r.report_id));
            list.appendChild(item);
        });
    } catch (e) {
        console.error("Failed to load report history:", e);
    }
}

async function loadExistingReport(reportId) {
    try {
        const resp = await fetch(`/api/verify/${reportId}`);
        const data = await resp.json();
        renderReport(data);
        reportSection.scrollIntoView({ behavior: "smooth" });
    } catch (e) {
        console.error("Failed to load report:", e);
    }
}

// Load history on page load
loadReportHistory();
