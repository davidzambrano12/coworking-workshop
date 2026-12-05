const monitor = {
    panel: null, busy: false, generation: 0, controller: null,
    traces: [], charts: [], detailController: null, detailId: null,
    labBusy: false, catalogState: null, labController: null,
};

function monitorNode(tag, text = "", className = "") {
    const node = document.createElement(tag);
    node.textContent = text;
    if (className) node.className = className;
    return node;
}

function setupObservability(panel) {
    monitor.panel = panel;
    panel.className = "observability-panel";
    panel.innerHTML = `
        <div class="monitor-heading"><div><p class="monitor-eyebrow">MONITOREO EN VIVO</p><h2>El pulso de tu coworking</h2>
        <p class="monitor-description">Estado de los servicios, rendimiento y recorrido de las peticiones.</p></div>
        <div class="monitor-controls"><label>Período<select id="monitorRange"><option value="15">Últimos 15 minutos</option><option value="60">Última hora</option></select></label><button id="monitorRefresh" type="button">Actualizar</button></div></div>
        <div class="monitor-refresh-line"><p id="monitorStatus" role="status">Abre esta sección para consultar los datos.</p><label class="monitor-auto"><input id="monitorAuto" type="checkbox" checked>Actualizar cada 15 s</label></div>
        <section class="monitor-surface monitor-lab">
            <div class="monitor-section-heading"><div><h3>Prueba de caída del catálogo</h3><p>Detén el servicio, envía una consulta y observa el fallo en las métricas y las peticiones.</p></div><span id="catalogLabState" class="monitor-badge">Consultando estado…</span></div>
            <div class="monitor-lab-actions"><button id="catalogStop" type="button" disabled>Detener catálogo</button><button id="catalogStart" type="button" disabled>Reactivar catálogo</button><button id="catalogTest" type="button" disabled>Enviar petición de prueba</button></div>
            <p class="monitor-footnote">Estos controles actúan sobre el contenedor catalog-service de este laboratorio Docker. La prueba puede tardar hasta 18 s por los reintentos. Las métricas se recopilan cada 15 s.</p>
            <p id="catalogLabMessage" role="status" class="monitor-lab-message"></p>
            <div id="catalogTestResult" class="monitor-lab-result" hidden></div>
        </section>
        <div id="monitorWarnings" role="status"></div><div id="monitorTargets" class="monitor-targets"></div><div id="monitorCards" class="monitor-cards"></div>
        <div class="monitor-chart-grid">
            <article class="monitor-surface"><div class="monitor-section-heading"><div><h3>Tráfico y errores</h3><p>Solicitudes por segundo</p></div><div class="monitor-legend"><span>Tráfico</span><span class="error">Errores 5xx</span></div></div><div id="monitorTraffic" class="monitor-chart"></div></article>
            <article class="monitor-surface"><div class="monitor-section-heading"><div><h3>Tiempo de respuesta</h3><p>El 95 % de las peticiones responde en este tiempo o menos</p></div></div><div id="monitorLatency" class="monitor-chart"></div></article>
        </div>
        <section class="monitor-surface monitor-alerts"><div class="monitor-section-heading"><h3>Alertas de los servicios</h3><span class="monitor-source">Prometheus</span></div><div id="monitorAlerts">Cargando alertas…</div></section>
        <section class="monitor-surface"><div class="monitor-section-heading"><div><h3>Peticiones recientes</h3><p>Abre una petición para ver dónde tardó o falló.</p></div><label>Mostrar<select id="monitorFilter"><option value="all">Todas</option><option value="errors">Con error</option><option value="catalog">Consultas al catálogo</option><option value="slow">Más de 1 segundo</option></select></label></div>
        <div id="monitorTraces"></div><p class="monitor-footnote">Peticiones HTTP de orders-service · OpenTelemetry y Jaeger.</p></section>
        <dialog id="monitorDetail" aria-labelledby="monitorDetailTitle"><div class="monitor-detail-top"><div><p class="monitor-eyebrow">RECORRIDO DE LA PETICIÓN</p><h2 id="monitorDetailTitle">Detalle de petición</h2></div><button id="monitorDetailClose" type="button">Cerrar ×</button></div><div id="monitorDetailBody"></div></dialog>`;
    panel.querySelector("#catalogStop").onclick = () => changeCatalogState("stop");
    panel.querySelector("#catalogStart").onclick = () => changeCatalogState("start");
    panel.querySelector("#catalogTest").onclick = testCatalogFromMonitor;
    panel.querySelector("#monitorRefresh").onclick = refreshPortalMetrics;
    panel.querySelector("#monitorRange").onchange = () => {
        monitor.controller?.abort();
        monitor.busy = false;
        refreshPortalMetrics();
    };
    panel.querySelector("#monitorFilter").onchange = () => renderMonitorTraces();
    panel.querySelector("#monitorDetailClose").onclick = () => panel.querySelector("#monitorDetail").close();
    panel.querySelector("#monitorDetail").addEventListener("close", () => {
        monitor.detailId = null;
        monitor.detailController?.abort();
    });
    setInterval(() => {
        if (monitorVisible() && !panel.querySelector("#monitorDetail").open && panel.querySelector("#monitorAuto").checked) refreshPortalMetrics();
    }, 15000);
    new ResizeObserver(() => monitor.charts.forEach(chart => chart.draw())).observe(panel);
    document.addEventListener("visibilitychange", () => {
        if (monitorVisible()) refreshPortalMetrics();
    });
}

function monitorVisible() {
    return monitor.panel && !monitor.panel.hidden && !document.hidden && currentToken
        && document.getElementById("dashboardSection").style.display !== "none";
}

function clearObservability() {
    monitor.generation++;
    monitor.controller?.abort();
    monitor.detailController?.abort();
    monitor.labController?.abort();
    monitor.labBusy = false;
    monitor.catalogState = null;
    renderCatalogLab();
    document.getElementById("catalogLabMessage").textContent = "";
    document.getElementById("catalogTestResult").hidden = true;
    monitor.busy = false;
    monitor.traces = [];
    monitor.charts = [];
    monitor.panel.querySelector("#monitorDetail").close();
    for (const id of ["monitorCards", "monitorTargets", "monitorWarnings", "monitorTraffic", "monitorLatency"]) {
        document.getElementById(id).replaceChildren();
    }
    document.getElementById("monitorTraces").textContent = "Inicia sesión para consultar las peticiones.";
    document.getElementById("monitorAlerts").textContent = "Inicia sesión para consultar las alertas.";
}

async function monitorFetch(path, signal) {
    const response = await fetch(path, {headers: {Authorization: "Bearer " + currentToken}, cache: "no-store", signal});
    if (response.status === 401) throw new Error("La sesión venció. Vuelve a iniciar sesión.");
    if (response.status === 403) throw new Error("Esta vista requiere una cuenta administradora.");
    if (response.status === 429) throw new Error("Alcanzaste el límite de solicitudes. Espera un minuto para actualizar.");
    if (!response.ok) throw new Error("No se pudieron consultar los datos (HTTP " + response.status + ").");
    return response.json();
}

async function refreshPortalMetrics() {
    if (!monitorVisible() || monitor.busy) return;
    monitor.busy = true;
    const generation = ++monitor.generation;
    monitor.controller = new AbortController();
    const signal = monitor.controller.signal;
    const button = document.getElementById("monitorRefresh");
    button.disabled = true;
    document.getElementById("monitorStatus").textContent = "Actualizando datos…";
    const minutes = document.getElementById("monitorRange").value;
    const results = await Promise.allSettled([
        monitorFetch("/observability/summary", signal),
        monitorFetch("/observability/history?minutes=" + minutes, signal),
        monitorFetch("/observability/traces?minutes=" + minutes, signal),
        monitorFetch("/observability/lab/catalog", signal),
    ]);
    if (generation !== monitor.generation) return;
    const warnings = [];
    for (const result of results) {
        if (result.status === "fulfilled") warnings.push(...(result.value.warnings || []));
        else if (result.reason.name !== "AbortError") warnings.push(result.reason.message);
    }
    const [summary, history, traces, lab] = results;
    if (!monitor.labBusy) {
        monitor.catalogState = lab.status === "fulfilled" ? lab.value : null;
        renderCatalogLab();
    }
    if (summary.status === "fulfilled") renderMonitorSummary(summary.value);
    else {
        document.getElementById("monitorCards").replaceChildren();
        document.getElementById("monitorTargets").replaceChildren();
        document.getElementById("monitorAlerts").textContent = "Alertas no disponibles.";
    }
    monitor.charts = [];
    if (history.status === "fulfilled") renderMonitorHistory(history.value);
    else for (const id of ["monitorTraffic", "monitorLatency"]) document.getElementById(id).textContent = "Historial no disponible.";
    monitor.traces = traces.status === "fulfilled" ? traces.value.traces : [];
    renderMonitorTraces(traces.status === "rejected" ? "No fue posible consultar Jaeger." : "");
    const warningBox = document.getElementById("monitorWarnings");
    warningBox.replaceChildren();
    for (const message of new Set(warnings)) warningBox.append(monitorNode("p", message, "monitor-warning"));
    document.getElementById("monitorStatus").textContent = "Última consulta " + new Date().toLocaleTimeString("es-CO") + (warnings.length ? " · Hay datos no disponibles" : " · Datos actualizados");
    button.disabled = false;
    monitor.busy = false;
}

function monitorNumber(value, digits = 0) {
    return value === null || value === undefined || !Number.isFinite(Number(value)) ? "—" : Number(value).toLocaleString("es-CO", {maximumFractionDigits: digits});
}

function monitorDuration(milliseconds) {
    return milliseconds >= 1000 ? monitorNumber(milliseconds / 1000, 2) + " s" : monitorNumber(milliseconds, 1) + " ms";
}

function renderMonitorSummary(data) {
    const targetBox = document.getElementById("monitorTargets");
    targetBox.replaceChildren();
    for (const target of data.targets || []) {
        const card = monitorNode("div", "", "monitor-target");
        const up = target.health === "up";
        const known = up || target.health === "down";
        card.append(monitorNode("span", "", "monitor-dot " + (up ? "healthy" : "unhealthy")));
        card.append(monitorNode("strong", ({"orders-service": "API de órdenes", postgres: "PostgreSQL Exporter", "catalog-service": "Catálogo (HTTP)"})[target.name] || target.name));
        card.append(monitorNode("span", up ? "Disponible" : known ? "Sin respuesta" : "Sin datos", "monitor-badge " + (up ? "healthy" : "unhealthy")));
        targetBox.append(card);
    }
    if (!targetBox.children.length) targetBox.append(monitorNode("p", "Estado de objetivos no disponible.", "monitor-empty"));
    const cards = data.cards || {};
    const box = document.getElementById("monitorCards");
    box.replaceChildren();
    const items = [
        ["Órdenes pendientes", monitorNumber(cards.active_orders), "Registradas en PostgreSQL"],
        ["Órdenes creadas", monitorNumber(cards.created_orders), "Desde el inicio de la API"],
        ["Solicitudes recibidas", monitorNumber(cards.requests_total), "Desde el inicio de la API"],
        ["Respuestas con error", cards.error_rate == null ? "—" : monitorNumber(cards.error_rate * 100, 1) + " %", "Errores 5xx · últimos 5 min"],
        ["Tiempo de respuesta p95", cards.p95_seconds == null ? "—" : monitorDuration(cards.p95_seconds * 1000), "Últimos 5 min"],
        ["Llamadas al catálogo", monitorNumber(cards.catalog_calls_total), "Incluye los reintentos"],
    ];
    for (const [label, value, note] of items) {
        const card = monitorNode("article", "", "monitor-metric");
        card.append(monitorNode("p", label), monitorNode("strong", value), monitorNode("small", note));
        box.append(card);
    }
    const alerts = document.getElementById("monitorAlerts");
    alerts.replaceChildren();
    const active = (data.alerts || []).filter(alert => alert.state !== "inactive");
    if (!active.length) alerts.append(monitorNode("p", (data.warnings || []).length ? "No hay alertas activas en los datos disponibles." : "Sin alertas activas en Prometheus.", "monitor-empty"));
    for (const alert of active) {
        const row = monitorNode("article", "", "monitor-alert");
        row.append(monitorNode("span", alert.state === "firing" ? "Activa" : "En evaluación", "monitor-badge unhealthy"));
        const text = monitorNode("div");
        text.append(monitorNode("strong", alert.summary || alert.name), monitorNode("p", alert.name));
        row.append(text);
        alerts.append(row);
    }
}

function renderMonitorHistory(data) {
    monitor.charts.push(drawMonitorChart(document.getElementById("monitorTraffic"), data.series.filter(item => item.key !== "latency"), false));
    monitor.charts.push(drawMonitorChart(document.getElementById("monitorLatency"), data.series.filter(item => item.key === "latency"), true));
}

function drawMonitorChart(container, series, isLatency) {
    container.replaceChildren();
    const valid = series.flatMap(item => item.points || []).filter(point => point.value !== null && Number.isFinite(Number(point.value)));
    if (!valid.length) {
        container.append(monitorNode("p", "Todavía no hay muestras. Genera peticiones y espera dos consultas de Prometheus (unos 30 s).", "monitor-empty"));
        return {draw() {}};
    }
    const canvas = document.createElement("canvas");
    canvas.setAttribute("role", "img");
    canvas.setAttribute("aria-label", isLatency ? "Historial del tiempo de respuesta p95" : "Historial de solicitudes y errores por segundo");
    const caption = monitorNode("p", "Mueve el cursor sobre la gráfica para consultar una muestra.", "monitor-chart-caption");
    container.append(canvas, caption);
    const left = 56, right = 12, top = 14, bottom = 32;
    const max = Math.max(...valid.map(point => Number(point.value)), isLatency ? 0.001 : 0.01) * 1.15;
    const times = valid.map(point => Number(point.time));
    const start = Math.min(...times), end = Math.max(...times);
    let hover = null;
    function draw() {
        const width = Math.max(280, container.clientWidth), height = 210;
        const ratio = window.devicePixelRatio || 1;
        canvas.width = width * ratio;
        canvas.height = height * ratio;
        canvas.style.width = "100%";
        canvas.style.height = height + "px";
        const context = canvas.getContext("2d");
        context.scale(ratio, ratio);
        const x = time => left + (time - start) / (end - start || 1) * (width - left - right);
        const y = value => height - bottom - Number(value) / max * (height - top - bottom);
        context.font = "11px system-ui";
        for (let i = 0; i < 4; i++) {
            const value = max * i / 3, position = y(value);
            context.strokeStyle = "#e5ebf4";
            context.beginPath(); context.moveTo(left, position); context.lineTo(width - right, position); context.stroke();
            context.fillStyle = "#8190a6";
            context.textAlign = "right";
            context.fillText(isLatency ? monitorDuration(value * 1000) : monitorNumber(value, 2), left - 7, position + 4);
        }
        context.fillStyle = "#8190a6";
        context.textAlign = "left";
        context.fillText(new Date(start * 1000).toLocaleTimeString("es-CO", {hour: "2-digit", minute: "2-digit"}), left, height - 7);
        context.textAlign = "right";
        context.fillText(new Date(end * 1000).toLocaleTimeString("es-CO", {hour: "2-digit", minute: "2-digit"}), width - right, height - 7);
        for (const item of series) {
            context.strokeStyle = item.key.includes("error") ? "#e58d73" : "#4387e6";
            context.lineWidth = 2;
            context.beginPath();
            let connected = false;
            for (const point of item.points || []) {
                if (point.value === null || !Number.isFinite(Number(point.value))) { connected = false; continue; }
                const px = x(Number(point.time)), py = y(point.value);
                if (connected) context.lineTo(px, py); else context.moveTo(px, py);
                connected = true;
            }
            context.stroke();
        }
        if (hover !== null) {
            context.strokeStyle = "#a0b9dc";
            context.beginPath(); context.moveTo(x(hover), top); context.lineTo(x(hover), height - bottom); context.stroke();
        }
    }
    canvas.onmousemove = event => {
        const bounds = canvas.getBoundingClientRect();
        const fraction = Math.max(0, Math.min(1, (event.clientX - bounds.left - left) / (bounds.width - left - right)));
        hover = start + fraction * (end - start);
        const parts = [];
        for (const item of series) {
            const points = (item.points || []).filter(point => point.value !== null);
            const closest = points.reduce((a, b) => Math.abs(b.time - hover) < Math.abs(a.time - hover) ? b : a, points[0]);
            if (closest) parts.push(item.label + ": " + (isLatency ? monitorDuration(closest.value * 1000) : monitorNumber(closest.value, 3) + " /s"));
        }
        caption.textContent = new Date(hover * 1000).toLocaleTimeString("es-CO") + " · " + parts.join(" · ");
        draw();
    };
    canvas.onmouseleave = () => { hover = null; draw(); };
    draw();
    return {draw};
}

function renderMonitorTraces(failure = "") {
    const container = document.getElementById("monitorTraces");
    container.replaceChildren();
    const filter = document.getElementById("monitorFilter").value;
    const traces = monitor.traces.filter(trace => {
        if (filter === "catalog") return trace.operation.includes("/catalog/spaces");
        if (filter === "errors") return trace.error || trace.status_code >= 400;
        return filter === "all" || trace.duration_ms > 1000;
    });
    if (failure || !traces.length) {
        container.append(monitorNode("p", failure || "No hay peticiones que coincidan. Realiza una operación en el portal y actualiza esta vista.", "monitor-empty"));
        return;
    }
    const scroll = monitorNode("div", "", "monitor-table-scroll");
    const table = document.createElement("table"), head = document.createElement("thead"), headings = document.createElement("tr");
    for (const label of ["Petición", "Hora", "Duración", "Respuesta", ""]) headings.append(monitorNode("th", label));
    head.append(headings);
    const body = document.createElement("tbody");
    for (const trace of traces) {
        const row = document.createElement("tr");
        row.append(monitorNode("td", trace.operation, "monitor-operation"), monitorNode("td", new Date(trace.start_time * 1000).toLocaleTimeString("es-CO")), monitorNode("td", monitorDuration(trace.duration_ms)));
        const status = document.createElement("td");
        status.append(monitorNode("span", trace.status_code ? "HTTP " + trace.status_code : trace.error ? "Error" : "Completada", "monitor-badge " + (trace.error || trace.status_code >= 400 ? "unhealthy" : "healthy")));
        row.append(status);
        const action = document.createElement("td");
        const button = monitorNode("button", "Ver recorrido →", "monitor-link");
        button.onclick = () => openMonitorTrace(trace.trace_id);
        action.append(button); row.append(action); body.append(row);
    }
    table.append(head, body); scroll.append(table); container.append(scroll);
}

async function openMonitorTrace(traceId) {
    monitor.detailController?.abort();
    monitor.detailController = new AbortController();
    monitor.detailId = traceId;
    const dialog = document.getElementById("monitorDetail"), body = document.getElementById("monitorDetailBody");
    body.textContent = "Cargando recorrido…";
    document.getElementById("monitorDetailTitle").textContent = "Detalle de petición";
    if (!dialog.open) dialog.showModal();
    try {
        const trace = await monitorFetch("/observability/traces/" + encodeURIComponent(traceId), monitor.detailController.signal);
        if (monitor.detailId !== traceId) return;
        document.getElementById("monitorDetailTitle").textContent = trace.operation;
        body.replaceChildren();
        body.append(monitorNode("p", monitorDuration(trace.duration_ms) + " · " + new Date(trace.start_time * 1000).toLocaleString("es-CO") + " · " + (trace.status_code ? "HTTP " + trace.status_code : "Estado HTTP no disponible"), "monitor-description"));
        const failed = trace.spans.filter(span => span.error);
        body.append(monitorNode("p", failed.length ? failed.length + " operaciones registraron errores. Revisa las filas resaltadas para localizar el fallo." : "Esta petición no registró errores en sus operaciones.", failed.length ? "monitor-warning" : "monitor-success"));
        const timeline = monitorNode("div", "", "monitor-waterfall");
        for (const span of trace.spans) {
            const row = monitorNode("div", "", "monitor-span " + (span.error ? "has-error" : ""));
            const info = monitorNode("div", "", "monitor-span-info");
            info.append(monitorNode("strong", span.operation), monitorNode("small", [span.service, span.error_type, span.target].filter(Boolean).join(" · ")));
            const track = monitorNode("div", "", "monitor-span-track"), bar = monitorNode("span", "", "monitor-span-bar");
            bar.style.marginLeft = Math.max(0, Math.min(100, span.start_ms / (trace.duration_ms || 1) * 100)) + "%";
            bar.style.width = Math.max(0.5, Math.min(100, span.duration_ms / (trace.duration_ms || 1) * 100)) + "%";
            track.append(bar);
            row.append(info, track, monitorNode("span", monitorDuration(span.duration_ms), "monitor-span-time"));
            timeline.append(row);
        }
        body.append(timeline, monitorNode("p", "ID de traza " + trace.trace_id, "monitor-footnote"));
    } catch (error) {
        if (error.name !== "AbortError") body.textContent = error.message;
    }
}


function renderCatalogLab() {
    const state = monitor.catalogState?.state || "unavailable";
    const labels = {running:"Catálogo en ejecución", stopped:"Catálogo detenido", restarting:"Reiniciando", unavailable:"Control no disponible"};
    const badge = document.getElementById("catalogLabState");
    badge.textContent = labels[state] || "Estado desconocido";
    badge.className = "monitor-badge " + (state === "running" ? "healthy" : "unhealthy");
    const allowed = monitor.catalogState?.can_control === true && !monitor.labBusy;
    document.getElementById("catalogStop").disabled = !allowed || state === "stopped";
    document.getElementById("catalogStart").disabled = !allowed || state === "running" || state === "restarting";
    document.getElementById("catalogTest").disabled = !allowed;
}

async function changeCatalogState(action) {
    if (monitor.labBusy) return;
    monitor.labBusy = true;
    monitor.labController = new AbortController();
    const signal = monitor.labController.signal;
    const message = document.getElementById("catalogLabMessage");
    message.textContent = action === "stop" ? "Deteniendo el catálogo…" : "Reactivando el catálogo…";
    document.getElementById("catalogTestResult").hidden = true;
    renderCatalogLab();
    try {
        const response = await fetch("/observability/lab/catalog/" + action, {
            method:"POST", headers:{Authorization:"Bearer " + currentToken}, signal
        });
        const data = await response.json();
        if (!response.ok) throw new Error(typeof data.detail === "string" ? data.detail : "No se pudo cambiar el estado del catálogo.");
        if (signal.aborted) return;
        monitor.catalogState = data;
        message.textContent = action === "stop"
            ? "Catálogo detenido. Pulsa Enviar petición de prueba para registrar el fallo."
            : data.api_ready === false
                ? "El contenedor se inició y su API todavía está arrancando. Espera unos segundos antes de probar."
                : "Catálogo reactivado. Pulsa Enviar petición de prueba para comprobar la recuperación.";
    } catch (error) {
        if (error.name !== "AbortError") message.textContent = error.message;
    } finally {
        if (!signal.aborted) {
            monitor.labBusy = false;
            renderCatalogLab();
            refreshPortalMetrics();
        }
    }
}

async function testCatalogFromMonitor() {
    if (monitor.labBusy) return;
    monitor.labBusy = true;
    monitor.labController = new AbortController();
    const signal = monitor.labController.signal;
    const output = document.getElementById("catalogTestResult");
    const started = performance.now();
    output.hidden = false;
    output.className = "monitor-lab-result";
    output.textContent = "Enviando GET /catalog/spaces/1…";
    document.getElementById("catalogLabMessage").textContent = "La consulta usa el Circuit Breaker y los reintentos del proyecto.";
    renderCatalogLab();
    try {
        const response = await fetch("/catalog/spaces/1", {headers:{Authorization:"Bearer " + currentToken}, signal});
        const data = await response.json();
        if (signal.aborted) return;
        output.replaceChildren();
        output.classList.add(response.ok ? "success" : "failure");
        output.append(monitorNode("strong", "HTTP " + response.status + " · " + monitorDuration(performance.now() - started)));
        output.append(monitorNode("p", response.ok ? "El catálogo respondió correctamente." : typeof data.detail === "string" ? data.detail : "El catálogo no pudo completar la consulta."));
        document.getElementById("monitorFilter").value = "catalog";
        document.getElementById("catalogLabMessage").textContent = "Revisa Consultas al catálogo en las peticiones recientes. Las trazas y las métricas pueden tardar unos segundos en aparecer.";
        setTimeout(() => { if (monitorVisible()) refreshPortalMetrics(); }, 6500);
    } catch (error) {
        if (error.name !== "AbortError") output.textContent = error.message;
    } finally {
        if (!signal.aborted) {
            monitor.labBusy = false;
            renderCatalogLab();
            refreshPortalMetrics();
        }
    }
}
