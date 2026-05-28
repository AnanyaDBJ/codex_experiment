const root = document.querySelector(".detail-shell");

if (root) {
  const runId = root.dataset.runId;
  const stepList = document.getElementById("step-list");
  const workflowGraph = document.getElementById("workflow-graph");
  const summaryCard = document.getElementById("summary-card");
  const runStatus = document.getElementById("run-status");
  const artifactCard = document.getElementById("artifact-card");
  const mapCaption = document.getElementById("map-caption");
  const savingsPill = document.getElementById("savings-pill");
  const trendChip = document.getElementById("trend-chip");
  const telemetryChart = document.getElementById("telemetry-chart");
  const changeChip = document.getElementById("change-chip");
  const changeList = document.getElementById("change-list");
  const escalationCount = document.getElementById("escalation-count");
  const escalationList = document.getElementById("escalation-list");
  const notificationCount = document.getElementById("notification-count");
  const notificationList = document.getElementById("notification-list");
  const ticketPoint = document.getElementById("ticket-point");
  const ticketPulse = document.getElementById("ticket-pulse");
  const graphSequence = [
    ["ingest", "Intake"],
    ["correlation", "Issue Correlation"],
    ["network", "Network Assessment"],
    ["history", "Telemetry Trend"],
    ["change", "Change Calendar"],
    ["impact", "Customer Impact"],
    ["decision", "Disposition"],
    ["codex", "Codex Artifact"],
    ["notify", "Ops Actions"],
  ];

  const projectPoint = () => {
    const lat = Number(root.dataset.lat);
    const lng = Number(root.dataset.lng);
    const x = 210 + (lng - 151.0) * 220;
    const y = 140 - (lat + 33.85) * 260;
    ticketPoint.setAttribute("cx", String(Math.max(60, Math.min(360, x))));
    ticketPoint.setAttribute("cy", String(Math.max(60, Math.min(220, y))));
    ticketPulse.setAttribute("cx", ticketPoint.getAttribute("cx"));
    ticketPulse.setAttribute("cy", ticketPoint.getAttribute("cy"));
  };

  const renderStep = (step) => {
    const payload = step.payload && Object.keys(step.payload).length
      ? `<pre>${JSON.stringify(step.payload, null, 2)}</pre>`
      : "";
    return `
      <article class="step-card">
        <header>
          <strong>${step.label}</strong>
          <span class="status-pill ${step.status}">${step.status}</span>
        </header>
        <p>${step.detail || ""}</p>
        ${payload}
      </article>
    `;
  };

  const renderArtifact = (artifact) => `
    <article class="artifact-item">
      <header>
        <strong>${artifact.title}</strong>
        <span class="chip">${artifact.artifact_type.replaceAll("_", " ")}</span>
      </header>
      <p>${artifact.rationale}</p>
      <pre>${artifact.content}</pre>
    </article>
  `;

  const renderEscalation = (item) => `
    <article class="action-card">
      <header>
        <strong>${item.external_id}</strong>
        <span class="status-pill completed">${item.status}</span>
      </header>
      <div class="action-meta">${item.team} · ${item.severity}</div>
      <p>${item.summary}</p>
    </article>
  `;

  const renderNotification = (item) => `
    <article class="action-card">
      <header>
        <strong>${item.subject}</strong>
        <span class="status-pill completed">${item.status}</span>
      </header>
      <div class="action-meta">${item.channel} → ${item.recipient}</div>
      <p>${item.body}</p>
    </article>
  `;

  const renderChange = (item) => `
    <article class="action-card">
      <header>
        <strong>${item.change_id}</strong>
        <span class="status-pill completed">${item.status}</span>
      </header>
      <div class="action-meta">${item.window} · ${item.service_type}</div>
      <p>${item.summary}</p>
    </article>
  `;

  const renderHistory = (history) => {
    if (!history || history.length === 0) {
      telemetryChart.innerHTML = '<div class="artifact-placeholder">Historical network evidence will appear here.</div>';
      return;
    }
    const maxLatency = Math.max(...history.map((point) => point.latency_ms));
    const width = 360;
    const height = 140;
    const stepX = width / Math.max(1, history.length - 1);
    const points = history.map((point, index) => {
      const x = index * stepX;
      const y = height - (point.latency_ms / maxLatency) * 110 - 12;
      return `${x},${y}`;
    }).join(" ");
    const labels = history.map((point) => `<span>${point.time}<strong>${point.packet_loss_pct}% loss</strong></span>`).join("");
    trendChip.textContent = `${history[history.length - 1].latency_ms} ms latest`;
    telemetryChart.innerHTML = `
      <svg viewBox="0 0 360 160" class="history-svg">
        <rect x="0" y="0" width="360" height="160" rx="18" class="history-bg"></rect>
        <polyline fill="none" stroke="#7bc0ff" stroke-width="4" points="${points}"></polyline>
      </svg>
      <div class="history-labels">${labels}</div>
    `;
  };

  const renderGraph = (steps) => {
    const states = new Map(steps.map((step) => [step.step_key, step.status]));
    workflowGraph.innerHTML = graphSequence.map(([key, label], index) => {
      const state = states.get(key) || "queued";
      const connector = index < graphSequence.length - 1 ? '<span class="workflow-arrow">→</span>' : "";
      return `
        <div class="workflow-node ${state}">
          <span class="workflow-label">${label}</span>
          <span class="workflow-state">${state}</span>
        </div>
        ${connector}
      `;
    }).join("");
  };

  const refresh = async () => {
    const resp = await fetch(`/api/runs/${runId}`);
    if (!resp.ok) return;
    const data = await resp.json();
    runStatus.textContent = data.run.status;
    runStatus.className = `status-pill ${data.run.status}`;
    renderGraph(data.steps);
    stepList.innerHTML = data.steps.map(renderStep).join("");

    if (data.run.executive_summary) {
      summaryCard.classList.remove("hidden");
      summaryCard.textContent = data.run.executive_summary;
    }

    const networkStep = data.steps.find((step) => step.step_key === "network" && step.payload);
    const historyStep = data.steps.find((step) => step.step_key === "history" && step.payload);
    const changeStep = data.steps.find((step) => step.step_key === "change" && step.payload);
    if (networkStep && networkStep.payload.latency_ms) {
      mapCaption.textContent = `Latency ${networkStep.payload.latency_ms} ms · Packet loss ${networkStep.payload.packet_loss_pct}% · Cells ${networkStep.payload.impacted_cells.join(", ")}`;
    }
    if (historyStep && historyStep.payload.history) {
      renderHistory(historyStep.payload.history);
    }
    if (changeStep) {
      changeChip.textContent = changeStep.payload.change_related ? "Change linked" : "No strong link";
      changeList.innerHTML = changeStep.payload.changes && changeStep.payload.changes.length
        ? changeStep.payload.changes.map(renderChange).join("")
        : `<div class="artifact-placeholder">${changeStep.detail}</div>`;
    }

    if (data.run.savings_minutes) {
      savingsPill.textContent = `${data.run.savings_minutes} min saved`;
    }

    if (data.artifacts.length > 0) {
      artifactCard.innerHTML = data.artifacts.map(renderArtifact).join("");
    }

    escalationCount.textContent = `${data.escalations.length} actions`;
    escalationList.innerHTML = data.escalations.length
      ? data.escalations.map(renderEscalation).join("")
      : '<div class="artifact-placeholder">Escalations will appear once the workflow commits operations.</div>';

    notificationCount.textContent = `${data.notifications.length} messages`;
    notificationList.innerHTML = data.notifications.length
      ? data.notifications.map(renderNotification).join("")
      : '<div class="artifact-placeholder">Notifications will appear once the workflow commits operations.</div>';

    if (data.run.status !== "completed") {
      setTimeout(refresh, 1200);
    }
  };

  projectPoint();
  refresh();
}
