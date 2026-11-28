function renderFeedback(data, output, elapsed) {
    output.replaceChildren();
    output.classList.add("feedback-results");
    const names = {positive:"Positivo",negative:"Negativo",neutral:"Neutral",mixed:"Mixto"};
    function element(tag, text, className) {
        const node = document.createElement(tag);
        node.textContent = text;
        if (className) node.className = className;
        return node;
    }
    const analysis = data.sentiment || {};
    const summary = element("div", "", "feedback-summary");
    const general = element("div", "");
    general.append(element("p", "Sentimiento general", "feedback-label"));
    const headlines = {positive:"El comentario es favorable", negative:"El comentario expresa insatisfacción", mixed:"Hay elogios y críticas", neutral:"El comentario es neutral"};
    general.append(element("h3", headlines[analysis.sentiment] || "Sin clasificación"));
    const positive = (analysis.aspects || []).filter(item => item.sentiment === "positive").map(item => item.aspect);
    const negative = (analysis.aspects || []).filter(item => item.sentiment === "negative").map(item => item.aspect);
    if (positive.length) general.append(element("p", "Lo que gustó: " + positive.join(", ") + ".", "feedback-positive-text"));
    if (negative.length) general.append(element("p", "A mejorar: " + negative.join(", ") + ".", "feedback-negative-text"));
    const language = element("div", "");
    language.append(element("p", "Idioma detectado", "feedback-label"));
    const code = data.language?.iso6391_name;
    let languageName = data.language?.name || "Sin identificar";
    try { if (code) languageName = new Intl.DisplayNames(["es"], {type:"language"}).of(code); } catch {}
    language.append(element("h3", languageName));
    summary.append(general, language);
    output.append(summary);
    const confidence = document.createElement("details");
    confidence.className = "feedback-confidence";
    confidence.append(element("summary", "¿Qué confianza tiene el análisis?"));
    for (const key of ["positive", "neutral", "negative"]) {
        const score = Math.max(0, Math.min(1, Number(analysis.confidence?.[key]) || 0));
        const row = element("div", "", "feedback-score");
        row.append(element("span", names[key]), element("span", Math.round(score * 100) + "%"));
        const bar = document.createElement("progress");
        bar.max = 1;
        bar.value = score;
        bar.setAttribute("aria-label", "Confianza " + names[key]);
        row.append(bar);
        confidence.append(row);
    }
    confidence.append(element("p", "Son puntuaciones del modelo para el comentario completo.", "feedback-help"));
    output.append(confidence);
    output.append(element("h4", "Lo que dice el usuario"));
    const aspects = element("div", "", "feedback-aspects");
    for (const aspect of analysis.aspects || []) {
        const card = element("article", "", "feedback-aspect " + aspect.sentiment);
        card.append(element("strong", aspect.aspect));
        card.append(element("span", ({positive:"✓ Le gustó",negative:"! Necesita mejorar",neutral:"Sin valoración",mixed:"Opiniones variadas"})[aspect.sentiment] || aspect.sentiment, "feedback-tag"));
        for (const item of aspect.assessments || []) {
            card.append(element("p", `“${item.text}” · ${names[item.sentiment] || item.sentiment}${item.is_negated ? " · expresión con negación" : ""}`));
        }
        aspects.append(card);
    }
    if (!aspects.children.length) aspects.append(element("p", "No se identificaron opiniones sobre aspectos específicos."));
    output.append(aspects, element("h4", "Temas mencionados"));
    const phrases = element("div", "", "feedback-phrases");
    for (const phrase of data.key_phrases || []) phrases.append(element("span", phrase, "feedback-tag"));
    if (!phrases.children.length) phrases.append(element("p", "No se identificaron frases clave."));
    output.append(phrases);
    const details = document.createElement("details");
    details.append(element("summary", `Ver respuesta técnica · ${(elapsed / 1000).toFixed(1)} s`));
    details.append(element("pre", JSON.stringify(data, null, 2)));
    output.append(details);
}
