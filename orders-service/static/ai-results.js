function renderAIResult(data, output) {
    output.replaceChildren();
    output.classList.add("ai-result-ready");
    function node(tag, text, className) {
        const item = document.createElement(tag);
        item.textContent = text;
        if (className) item.className = className;
        return item;
    }
    function list(title, values) {
        if (!Array.isArray(values) || !values.length) return;
        output.append(node("h4", title));
        const items = document.createElement("ul");
        for (const value of values) items.append(node("li", String(value)));
        output.append(items);
    }
    if ("recommended_space_id" in data) {
        output.append(node("p", "RECOMENDACIÓN", "ai-result-label"));
        output.append(node("h3", data.space?.name || "No hay un espacio que cumpla las condiciones", "ai-result-title"));
        output.append(node("p", data.reasoning, "ai-result-copy"));
        if (data.space) {
            const summary = node("div", "", "ai-price-summary");
            const price = document.createElement("div");
            price.append(node("strong", Number(data.total_price).toLocaleString("es-CO")), node("small", "Total · unidad monetaria del catálogo"));
            const capacity = document.createElement("div");
            capacity.append(node("strong", String(data.space.capacity)), node("small", "Personas de capacidad"));
            summary.append(price, capacity);
            output.append(summary);
        }
        list("Consejos para tu reserva", data.tips);
        if (data.confidence != null) output.append(node("p", "Confianza estimada por el modelo: " + Math.round(data.confidence * 100) + " %. Esta puntuación no es una probabilidad calibrada.", "card-content"));
    } else if (data.description) {
        output.append(node("p", "DESCRIPCIÓN DEL ESPACIO", "ai-result-label"));
        output.append(node("h3", "Espacio #" + data.space_id, "ai-result-title"));
        output.append(node("p", data.description, "ai-result-copy"));
    } else if (data.analysis) {
        output.append(node("p", "ANÁLISIS DE RESERVAS", "ai-result-label"));
        output.append(node("h3", "Uso de los espacios", "ai-result-title"));
        output.append(node("p", data.analysis.demand_outlook, "ai-result-copy"));
        list("Patrones identificados", data.analysis.patterns);
        list("Recomendaciones", data.analysis.recommendations);
        list("Limitaciones de los datos", data.analysis.limitations);
    } else {
        output.append(node("p", "La operación se completó. Consulta los datos en el detalle.", "ai-result-copy"));
    }
    const details = document.createElement("details");
    details.append(node("summary", "Ver datos de la respuesta"), node("pre", JSON.stringify(data, null, 2)));
    output.append(details);
}
