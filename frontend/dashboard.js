/* Dashboard rendering. Every figure comes from GET /dashboard/api/summary. */

function showDeanView(view) {
    document.querySelectorAll("#dashboardScreen .dd-view").forEach(el => {
        el.hidden = el.dataset.view !== view;
    });
    // "Unit Outlines" and "Courses" share a view; highlight only the first.
    const active = document.querySelector(`#dashboardScreen .dd-link[data-view="${view}"]`);
    document.querySelectorAll("#dashboardScreen .dd-link").forEach(el => {
        el.classList.toggle("active", el === active);
    });
    window.scrollTo(0, 0);
}

function deanDate(iso, withTime) {
    if (!iso) return "—";
    const options = { day: "numeric", month: "short", year: "numeric" };
    if (withTime) Object.assign(options, { hour: "2-digit", minute: "2-digit" });
    return new Date(iso).toLocaleString("en-AU", options);
}

function renderDeanDashboard(courses, summary) {
    const user = getCurrentUser() || {};
    const units = (summary && summary.unitStatus) || {};
    const requests = (summary && summary.requests) || [];
    const pending = requests.filter(r => r.status === "Pending");
    const set = (id, value) => { document.getElementById(id).textContent = value; };
    const show = value => (summary ? value : "—");

    set("dashboardWelcome", `Welcome, ${user.name || "SPI Staff"}`);
    set("metricUnits", show(units.total));
    set("metricApproved", show(units.approved));
    set("metricPending", show(pending.length));
    set("metricStaff", show(summary && summary.curriculumCounts.staff));
    document.querySelectorAll("[data-pending-badge]").forEach(el => {
        el.textContent = pending.length;
        el.hidden = !pending.length;
    });

    renderDeanOverview(units);

    const isAdmin = user.role === "academic_dean";  // may approve or reject
    const empty = text => `<tr><td colspan="5" class="dd-empty">${escapeHtml(text)}</td></tr>`;
    document.getElementById("pendingRows").innerHTML = !summary ? empty("Could not load requests.")
        : pending.length ? pending.slice(0, 3).map(r => deanRequestRow(r, isAdmin)).join("")
        : empty("No requests are waiting for approval.");
    document.getElementById("allRequestRows").innerHTML = !summary ? empty("Could not load requests.")
        : requests.length ? requests.map(r => deanRequestRow(r, isAdmin, true)).join("")
        : empty("No change requests have been submitted.");

    const activities = (summary && summary.activities) || [];
    document.getElementById("dashboardActivity").innerHTML = activities.length
        ? activities.slice(0, 4).map(a => `
            <li><time>${escapeHtml(deanDate(a.date, true))}</time><span>–</span>
            <p>${escapeHtml(a.title)}: <strong>${escapeHtml(a.detail)}</strong></p></li>`).join("")
        : `<li class="dd-empty">No activity recorded yet.</li>`;

    const system = (summary && summary.system) || {};
    set("sysBranch", system.branch || "—");
    set("sysVersion", system.version ? `v${system.version}` : "—");
    set("sysUpdated", deanDate(activities.length && activities[0].date, true));
    const db = document.getElementById("sysDatabase");
    db.textContent = summary ? "Connected" : "Not connected";
    db.className = summary ? "dd-online" : "dd-offline";
}

function renderDeanOverview(units) {
    const total = units.total || 0;
    const parts = [
        ["Approved", units.approved || 0, "#1a73f0"],
        ["Pending", units.pending || 0, "#1f9d55"],
        ["Rejected", units.rejected || 0, "#ff8a3d"],
        ["No request", units.none || 0, "#c9d3e3"],
    ];
    let start = 0;
    const stops = parts.filter(p => p[1]).map(([, count, colour]) => {
        const end = start + (count / total) * 100;
        const stop = `${colour} ${start}% ${end}%`;
        start = end;
        return stop;
    });
    document.getElementById("overviewDonut").style.background =
        stops.length ? `conic-gradient(${stops.join(",")})` : "#e8edf4";
    document.getElementById("overviewTotal").textContent = total;
    document.getElementById("overviewLegend").innerHTML = parts.map(([label, count, colour]) => `
        <li><i style="background:${colour}"></i>${label}<br>
        (${total ? Math.round((count / total) * 100) : 0}%)</li>`).join("");
}

function deanRequestRow(r, isAdmin, full) {
    const changes = (r.items || []).map(item =>
        `<li><strong>${escapeHtml(item.section)}:</strong> ${escapeHtml(item.details)}${
            item.reason ? ` <em>(${escapeHtml(item.reason)})</em>` : ""}</li>`).join("");
    const details = changes
        ? `<details><summary>${r.items.length} change${r.items.length > 1 ? "s" : ""}</summary><ul>${changes}</ul></details>`
        : "";
    let action = `<span class="dd-status ${escapeHtml(String(r.status).toLowerCase())}">${escapeHtml(r.status)}</span>`;
    if (r.status === "Pending" && isAdmin) {
        action = `<div class="dd-actions">
            <button type="button" class="dd-approve" onclick="decideRequest(${Number(r.id)},'Approved')">Approve</button>
            <button type="button" class="dd-reject" onclick="decideRequest(${Number(r.id)},'Rejected')">Reject</button></div>`;
    }
    const reason = full && r.reason ? `<div class="dd-reason">${escapeHtml(r.reason)}</div>` : "";
    return `<tr><td>${escapeHtml(r.unitCode)}</td>
        <td>${escapeHtml(r.title || "Unknown unit")}${details}</td>
        <td>${escapeHtml(r.requestedBy || "—")}</td>
        <td class="dd-nowrap">${escapeHtml(deanDate(r.createdAt))}</td>
        <td>${action}${reason}</td></tr>`;
}

async function decideRequest(id, status) {
    let reason = "";
    if (status === "Rejected") {
        const answer = prompt("Why is this request being rejected?");
        if (answer === null) return;
        reason = answer.trim();
        if (!reason) { showToast("A reason is required to reject a request", "error"); return; }
    } else if (!confirm("Approve this change request?")) {
        return;
    }
    try {
        const response = await fetch(`/dashboard/api/approvals/${id}/decision`, {
            method: "POST",
            credentials: "same-origin",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ status, reason }),
        });
        const data = await response.json();
        if (!response.ok) throw new Error(data.error || `Server responded ${response.status}`);
        showToast(`Request ${status.toLowerCase()}`);
    } catch (err) {
        showToast(err.message, "error");
    }
    await loadDashboard();   // stays on the current view
}
