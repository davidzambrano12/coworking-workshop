let calendarMonth = new Date(new Date().getFullYear(), new Date().getMonth(), 1);
let calendarOrders = [];

function setupStudio() {
    const dashboard = document.getElementById("dashboardSection");
    const banner = dashboard.querySelector(".user-banner");
    const existing = [...dashboard.children].filter(item => item !== banner);
    const tabs = document.createElement("nav");
    tabs.className = "studio-tabs";
    tabs.setAttribute("aria-label", "Secciones del portal");
    const panels = {};
    for (const [id, title] of [["calendar", "Calendario"], ["assistant", "Asistente IA"], ["azure", "Opiniones · Azure"], ["tools", "Pruebas y permisos"], ["observability", "Observabilidad"]]) {
        const button = document.createElement("button");
        button.type = "button";
        button.textContent = title;
        button.setAttribute("aria-selected", String(id === "calendar"));
        const panel = document.createElement("section");
        panel.hidden = id !== "calendar";
        panels[id] = panel;
        button.onclick = () => {
            Object.entries(panels).forEach(([key, value]) => { value.hidden = key !== id; });
            [...tabs.children].forEach(item => item.setAttribute("aria-selected", String(item === button)));
            if (id === "observability") refreshPortalMetrics();
        };
        tabs.append(button);
    }
    for (const item of existing) {
        const target = item.querySelector("#feedbackForm") ? "azure" : item.querySelector("#aiRecommendForm") ? "assistant" : "tools";
        panels[target].append(item);
    }
    document.querySelector("header").append(banner);
    const workspace = document.createElement("div");
    workspace.className = "workspace-layout";
    const content = document.createElement("main");
    content.className = "workspace-content";
    content.append(...Object.values(panels));
    workspace.append(tabs, content);
    dashboard.append(workspace);
    for (const [id, panel] of Object.entries(panels)) panel.classList.add("panel-" + id);
    arrangeAssistantPanel(panels.assistant);
    arrangeFeedbackPanel(panels.azure);
    setupObservability(panels.observability);
    panels.calendar.innerHTML = '<div class="calendar-toolbar"><div><h2 id="calendarMonth"></h2><p class="calendar-note">Última orden de cada día · por fecha de creación</p></div><div><button id="previousMonth" aria-label="Mes anterior">←</button> <button id="currentMonth">Hoy</button> <button id="nextMonth" aria-label="Mes siguiente">→</button> <button id="refreshCalendar">Actualizar</button></div></div><p id="calendarStatus" role="status" class="calendar-note"></p><p class="calendar-mobile-hint">Desliza para ver toda la semana.</p><div class="calendar-scroll"><div id="calendarGrid" class="calendar-grid"></div></div><div id="calendarDetail" class="response-box" hidden></div>';
    document.getElementById("previousMonth").onclick = () => { calendarMonth.setMonth(calendarMonth.getMonth() - 1); renderCalendar(); };
    document.getElementById("nextMonth").onclick = () => { calendarMonth.setMonth(calendarMonth.getMonth() + 1); renderCalendar(); };
    document.getElementById("currentMonth").onclick = () => { calendarMonth = new Date(new Date().getFullYear(), new Date().getMonth(), 1); renderCalendar(); };
    document.getElementById("refreshCalendar").onclick = loadCalendar;
    const layout = document.createElement("div");
    layout.className = "agenda-layout";
    const agenda = document.createElement("div");
    agenda.className = "agenda-main";
    while (panels.calendar.firstChild) agenda.append(panels.calendar.firstChild);
    const assistant = document.createElement("aside");
    assistant.className = "agenda-assistant";
    assistant.innerHTML = '<span class="agenda-eyebrow">OLLAMA · IA LOCAL</span><h2>Encuentra tu espacio</h2><p>Cuéntanos qué necesitas y recibe una recomendación del catálogo.</p><form id="agendaRecommend"><label>¿Para qué lo necesitas?<input name="need" value="Reunión de equipo" maxlength="500" required></label><div class="agenda-fields"><label>Personas<input name="people" type="number" min="1" max="1000" value="5" required></label><label>Horas<input name="hours" type="number" min="1" max="168" value="3" required></label></div><label>Presupuesto total<input name="budget" type="number" min="0" step="0.01" value="150" required></label><button type="submit">Recomendar con IA</button></form><div id="agendaResult" aria-live="polite"></div>';
    layout.append(agenda, assistant);
    panels.calendar.append(layout);
    assistant.querySelector("form").onsubmit = recommendAgendaSpace;
    renderCalendar();
}

async function loadCalendar() {
    if (!document.getElementById("calendarStatus")) return;
    const status = document.getElementById("calendarStatus");
    status.textContent = "Cargando órdenes…";
    try {
        const response = await fetch("/orders", { headers: { Authorization: `Bearer ${currentToken}` } });
        if (!response.ok) throw new Error(`HTTP ${response.status}`);
        calendarOrders = await response.json();
        status.textContent = `${calendarOrders.length} órdenes registradas · se muestra una por día`;
        renderCalendar();
    } catch (error) {
        calendarOrders = [];
        renderCalendar();
        status.textContent = `No se pudieron cargar las órdenes. ${error.message}. Pulsa Actualizar para reintentar.`;
    }
}

function renderCalendar() {
    const grid = document.getElementById("calendarGrid");
    grid.replaceChildren();
    document.getElementById("calendarMonth").textContent = calendarMonth.toLocaleDateString("es-CO", {month:"long",year:"numeric"});
    for (const day of ["Lun","Mar","Mié","Jue","Vie","Sáb","Dom"]) {
        const heading = document.createElement("div");
        heading.className = "calendar-heading";
        heading.textContent = day;
        grid.append(heading);
    }
    const start = new Date(calendarMonth);
    start.setDate(1 - (start.getDay() + 6) % 7);
    const today = new Date().toDateString();
    for (let index = 0; index < 42; index++) {
        const date = new Date(start);
        date.setDate(start.getDate() + index);
        const cell = document.createElement("div");
        cell.className = "calendar-day" + (date.getMonth() !== calendarMonth.getMonth() ? " outside" : "") + (date.toDateString() === today ? " today" : "");
        const label = document.createElement("span");
        label.className = "calendar-date";
        label.textContent = date.getDate();
        cell.append(label);
        cell.tabIndex = 0;
        cell.setAttribute("role", "button");
        cell.setAttribute("aria-label", "Abrir " + date.toLocaleDateString("es-CO"));
        cell.onclick = () => openDay(date);
        cell.onkeydown = event => {
            if (event.key === "Enter" || event.key === " ") {
                event.preventDefault();
                openDay(date);
            }
        };
        for (const order of [...calendarOrders].sort((a, b) => b.id - a.id)) {
            if (!order.created_at) continue;
            const timestamp = /Z$|[+-]\d{2}:\d{2}$/.test(order.created_at) ? order.created_at : order.created_at + "Z";
            const created = new Date(timestamp);
            if (created.toDateString() !== date.toDateString()) continue;
            const button = document.createElement("button");
            button.className = "calendar-order";
            const spaceName = document.createElement("strong");
            spaceName.className = "event-space";
            spaceName.textContent = order.space_name;
            const time = document.createElement("span");
            time.className = "event-time";
            time.textContent = created.toLocaleTimeString("es-CO", {hour:"2-digit",minute:"2-digit"});
            button.title = `${order.space_name} · Orden #${order.id}`;
            button.append(spaceName, time);
            button.onclick = event => { event.stopPropagation(); openDay(date); };
            cell.append(button);
            break;
        }
        grid.append(cell);
    }
}
setupStudio();
if (currentToken) loadCalendar();


function openDay(date) {
    let modal = document.getElementById("dayModal");
    if (!modal) {
        modal = document.createElement("dialog");
        modal.id = "dayModal";
        document.body.append(modal);
    }
    modal.replaceChildren();
    const close = document.createElement("button");
    close.textContent = "Cerrar";
    close.onclick = () => modal.close();
    const title = document.createElement("h2");
    title.textContent = date.toLocaleDateString("es-CO", {day:"numeric",month:"long",year:"numeric"});
    modal.append(close, title);
    const status = document.createElement("p");
    status.setAttribute("role", "status");
    modal.append(status);
    const orders = calendarOrders.filter(order => {
        if (!order.created_at) return false;
        const timestamp = /Z$|[+-]\d{2}:\d{2}$/.test(order.created_at) ? order.created_at : order.created_at + "Z";
        return new Date(timestamp).toDateString() === date.toDateString();
    });
    if (!orders.length) status.textContent = "Sin órdenes registradas este día.";
    for (const order of orders) {
        const card = document.createElement("article");
        card.className = "day-order-card";
        const info = document.createElement("p");
        info.textContent = `Orden #${order.id} · ${order.space_name}
${order.hours} horas · Total ${order.total_price}
${order.status}`;
        const remove = document.createElement("button");
        remove.textContent = "Borrar orden";
        remove.onclick = async () => {
            if (!confirm(`¿Borrar la orden #${order.id}?`)) return;
            remove.disabled = true;
            try {
                const response = await fetch("/orders/" + order.id, {method:"DELETE",headers:{Authorization:`Bearer ${currentToken}`}});
                if (!response.ok) throw new Error((await response.json()).detail || "No fue posible borrar");
                await loadCalendar();
                openDay(date);
            } catch (error) { status.textContent = error.message; remove.disabled = false; }
        };
        card.append(info, remove);
        modal.append(card);
    }
    const form = document.createElement("form");
    form.innerHTML = '<h3>Crear una orden nueva</h3><p>Se registrará con la fecha actual.</p><label>Espacio<select name="space" required><option value="1">Hot Desk A</option><option value="2">Sala de Reuniones B</option></select></label><label>Horas<input name="hours" type="number" min="1" max="168" value="2" required></label><button type="submit">Crear orden</button>';
    form.onsubmit = async event => {
        event.preventDefault();
        const submit = form.querySelector("button");
        submit.disabled = true;
        try {
            const response = await fetch("/orders", {method:"POST",headers:{"Content-Type":"application/json",Authorization:`Bearer ${currentToken}`},body:JSON.stringify({space_id:Number(form.elements.space.value),hours:Number(form.elements.hours.value)})});
            const result = await response.json();
            if (!response.ok) throw new Error(typeof result.detail === "string" ? result.detail : "No fue posible crear la orden");
            calendarMonth = new Date(new Date().getFullYear(), new Date().getMonth(), 1);
            await loadCalendar();
            openDay(new Date());
        } catch (error) { status.textContent = error.message; submit.disabled = false; }
    };
    modal.append(form);
    if (!modal.open) modal.showModal();
}


async function recommendAgendaSpace(event) {
    event.preventDefault();
    const form = event.currentTarget;
    const output = document.getElementById("agendaResult");
    const submit = form.querySelector("button");
    const hours = Number(form.elements.hours.value);
    submit.disabled = true;
    output.textContent = "Ollama está evaluando los espacios…";
    try {
        const response = await fetch("/ai/recommend", {
            method: "POST",
            headers: {"Content-Type":"application/json", Authorization:`Bearer ${currentToken}`},
            body: JSON.stringify({need:form.elements.need.value, people:Number(form.elements.people.value), hours, budget:Number(form.elements.budget.value), notes:""})
        });
        const data = await response.json();
        if (!response.ok) throw new Error(typeof data.detail === "string" ? data.detail : "No se pudo obtener la recomendación.");
        output.replaceChildren();
        const title = document.createElement("h3");
        title.textContent = data.space ? data.space.name : "Sin coincidencias";
        const reason = document.createElement("p");
        reason.textContent = data.reasoning;
        output.append(title, reason);
        if (data.space) {
            const price = document.createElement("p");
            price.className = "agenda-price";
            price.textContent = `Total: ${data.total_price} · ${hours} horas`;
            const create = document.createElement("button");
            create.textContent = "Crear orden de este espacio";
            create.onclick = async () => {
                create.disabled = true;
                try {
                    const result = await fetch("/orders", {method:"POST",headers:{"Content-Type":"application/json",Authorization:`Bearer ${currentToken}`},body:JSON.stringify({space_id:data.space.id,hours})});
                    const order = await result.json();
                    if (!result.ok) throw new Error(typeof order.detail === "string" ? order.detail : "No se pudo crear la orden");
                    await loadCalendar();
                    create.textContent = `Orden #${order.id} creada`;
                } catch (error) { price.textContent = error.message; create.disabled = false; }
            };
            output.append(price, create);
        }
    } catch (error) { output.textContent = error.message; }
    finally { submit.disabled = false; }
}


function arrangeAssistantPanel(panel) {
    const card = panel.querySelector(".card");
    card.classList.add("assistant-section");
    const form = card.querySelector("#aiRecommendForm");
    const output = card.querySelector("#aiResponse");
    const admin = card.querySelector("#aiAdminTools");
    const workspace = document.createElement("div");
    workspace.className = "ai-workspace";
    const editor = document.createElement("div");
    editor.className = "ai-editor";
    editor.append(form);
    const help = [...card.querySelectorAll(".card-content")].find(node => node.textContent.includes("La confianza"));
    if (help) editor.append(help);
    const result = document.createElement("div");
    result.className = "ai-result-panel";
    const heading = document.createElement("h4");
    heading.textContent = "Tu recomendación";
    result.append(heading, output);
    workspace.append(editor, result);
    card.insertBefore(workspace, admin);
    admin.classList.add("ai-admin-tools");
}

function arrangeFeedbackPanel(panel) {
    const card = panel.querySelector(".card");
    card.classList.add("feedback-section");
    const workspace = document.createElement("div");
    workspace.className = "feedback-workspace";
    workspace.append(card.querySelector("#feedbackForm"), card.querySelector("#feedbackResponse"));
    card.append(workspace);
}
