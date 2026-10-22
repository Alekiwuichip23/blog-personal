"use strict";
const view = document.body.dataset.view;
const csrf = document.body.dataset.csrf;
const documentId = document.body.dataset.documentId;
const message = document.querySelector("#message");
const pendingKeys = new Map();

function tell(text, error = false) {
  message.hidden = false;
  message.textContent = text;
  message.classList.toggle("error", error);
  message.setAttribute("role", error ? "alert" : "status");
}
function element(tag, text = "", className = "") {
  const node = document.createElement(tag);
  node.textContent = text;
  node.className = className;
  return node;
}
async function api(path, method = "GET", data) {
  const signature = method + path + JSON.stringify(data);
  const headers = {"X-CSRF-Token": csrf};
  if (method !== "GET") {
    if (!pendingKeys.has(signature)) pendingKeys.set(signature, crypto.randomUUID());
    headers["Idempotency-Key"] = pendingKeys.get(signature);
  }
  if (data !== undefined) headers["Content-Type"] = "application/json";
  const response = await fetch("/api/v1" + path, {method, headers, credentials:"same-origin", body: data === undefined ? undefined : JSON.stringify(data)});
  const result = response.status === 204 ? null : await response.json();
  if (response.status === 401) { window.location.assign("/admin/login"); throw new Error("Sesión caducada."); }
  if (!response.ok) {
    const detail = result.detail;
    throw new Error(Array.isArray(detail) ? detail.map(e => `${e.loc.join(".")}: ${e.msg}`).join("; ") : detail?.message || "No se pudo completar la operación.");
  }
  pendingKeys.delete(signature);
  return result;
}
async function allTemplates() {
  const result = []; let cursor = "";
  do {
    const page = await api("/templates?limit=100" + (cursor ? "&cursor=" + encodeURIComponent(cursor) : ""));
    result.push(...page.items); cursor = page.next_cursor;
  } while (cursor);
  return result;
}
function action(label, callback, className = "secondary") {
  const button = element("button", label, className);
  button.type = "button";
  button.addEventListener("click", async () => {
    button.disabled = true;
    try { await callback(); } catch (error) { tell(error.message, true); }
    finally { button.disabled = false; }
  });
  return button;
}

function lifecycle(doc, container, refresh, before = () => {}) {
  if (["BORRADOR", "EN_REVISION"].includes(doc.status)) {
    if (doc.status === "BORRADOR") container.append(action("Solicitar revisión", async () => {
      before(); await api(`/documents/${doc.document_id}/submit-review`, "POST", {}); await refresh();
    }));
    container.append(action("Publicar versión guardada", async () => {
      before(); const findings = doc.latest_review?.findings || [];
      if (!window.confirm(findings.length ? "Hay observaciones. ¿Confirmas publicar la versión guardada con ellas?" : "¿Publicar la versión guardada y encolar su compilación local? No se desplegará.")) return;
      await api(`/documents/${doc.document_id}/publish`, "POST", {override_review_warnings: findings.length > 0}); await refresh();
    }, ""));
  }
  if (doc.status === "PUBLICADO") container.append(action("Archivar publicación", async () => {
    before(); if (!window.confirm(`¿Archivar «${doc.title}»? Es un estado terminal. Se excluirá de la próxima salida local correcta; docs/ y el sitio desplegado no cambian.`)) return;
    await api(`/documents/${doc.document_id}/archive`, "POST", {}); await refresh();
  }, "danger"));
}

async function serviceStatus() {
  const target = document.querySelector("#service-status"); if (!target) return;
  const status = await api("/services");
  const label = value => value === "CONFIGURED" ? "configurado (se comprueba al usarlo)" : "no configurado";
  target.textContent = `Revisión: ${label(status.review)}. Previsualización: ${label(status.preview)}. Métricas: ${label(status.metrics)}. Compilación: trabajador local separado. Despliegue: no solicitado.`;
}

async function buildManager() {
  const container = document.querySelector("#builds");
  async function load() {
    const result = await api("/builds"); container.replaceChildren();
    if (!result.items.length) container.append(element("p", "No hay compilaciones encoladas."));
    for (const job of result.items) {
      const card = element("article", "", "card");
      card.append(element("h2", job.status), element("p", `Trabajo ${job.id}`), element("p", `Intentos: ${job.attempts}/3. Despliegue: no solicitado.`));
      if (job.error) card.append(element("p", job.error, "notice error"));
      const detail = element("details", "", "advanced"); detail.append(element("summary", "Identificación de instantánea"), element("p", job.digest)); card.append(detail);
      if (job.status === "FAILED" && job.attempts < 3) card.append(action("Reintentar", async () => { await api(`/builds/${job.id}/retry`, "POST", {}); await load(); }));
      container.append(card);
    }
  }
  document.querySelector("#refresh-builds").addEventListener("click", () => load().catch(e => tell(e.message, true)));
  await load(); await serviceStatus();
}

async function documents() {
  const container = document.querySelector("#documents");
  const more = document.querySelector("#more"); let cursor = "";
  async function load() {
    const page = await api("/documents?limit=20" + (cursor ? "&cursor=" + encodeURIComponent(cursor) : ""));
    if (!cursor) container.replaceChildren();
    if (!page.items.length && !container.children.length) container.append(element("p", "Todavía no hay documentos. Crea tu primer borrador."));
    for (const doc of page.items) {
      const card = element("article", "", "card");
      card.append(element("h2", doc.title), element("p", doc.status, "badge"), element("p", doc.slug));
      const actions = element("div", "", "actions");
      const link = element("a", "Abrir documento", "button secondary"); link.href = `/admin/documents/${doc.document_id}/edit`;
      actions.append(link);
      lifecycle(doc, actions, () => window.location.reload());
      if (["BORRADOR", "EN_REVISION"].includes(doc.status)) actions.append(action("Eliminar", async () => {
        if (!window.confirm(`¿Eliminar definitivamente el borrador «${doc.title}»?`)) return;
        await api(`/documents/${doc.document_id}`, "DELETE"); card.remove(); tell("Borrador eliminado.");
        if (!container.children.length) container.append(element("p", "No hay documentos en esta página. Recarga el listado para comprobar los restantes."));
      }, "danger"));
      card.append(actions); container.append(card);
    }
    cursor = page.next_cursor; more.hidden = !cursor;
  }
  more.addEventListener("click", () => load().catch(e => tell(e.message, true)));
  await load();
}

async function editor() {
  const form = document.querySelector("#document-form");
  const box = document.querySelector("#blocks");
  const metadataBox = document.querySelector("#metadata-fields");
  const metadataRaw = form.elements.metadata_values;
  const metadataMode = document.querySelector("#metadata-json-mode");
  const saveButton = document.querySelector("#save-document");
  const templates = await allTemplates();
  let blocks = [], metadata = {}, serial = 0, manualSlug = Boolean(documentId), locked = false, dirty = false, currentDoc = null;
  let previewSocket = null, previewSession = null, previewSequence = 0, previewEnabled = false, previewTimer = null, reconnectDelay = 1000;
  const copy = value => structuredClone(value);
  const isObject = value => value !== null && typeof value === "object" && !Array.isArray(value);
  function objectJSON(text, label, nullable = false) {
    let value;
    try { value = JSON.parse(text); } catch { throw new Error(`${label}: revisa el formato JSON en las opciones avanzadas.`); }
    if (!(isObject(value) || (nullable && value === null))) throw new Error(`${label}: debe ser un objeto${nullable ? " o null" : ""}.`);
    return value;
  }
  function field(parent, tag, label, className, value = "") {
    const input = element(tag, "", className); input.id = "editor-field-" + serial++;
    const lab = element("label", label); lab.htmlFor = input.id;
    input.value = value;
    parent.append(lab, input);
    return input;
  }
  function slugFromTitle() {
    return form.elements.title.value.normalize("NFKD").replace(/\p{M}/gu, "").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "");
  }
  form.elements.title.addEventListener("input", () => { if (!manualSlug) form.elements.slug.value = slugFromTitle(); });
  form.elements.slug.addEventListener("input", () => { manualSlug = true; });
  document.querySelector("#generate-slug").addEventListener("click", () => {
    manualSlug = false; form.elements.slug.value = slugFromTitle(); form.elements.slug.focus();
  });

  function readMetadata(rawMode = metadataMode.checked) {
    if (rawMode) return objectJSON(metadataRaw.value, "Metadatos");
    const values = copy(metadata);
    for (const input of metadataBox.querySelectorAll("input")) {
      // Untouched legacy values, including null and unknown types, survive the form.
      if (!input.dataset.dirty) continue;
      if (!input.value.trim()) delete values[input.dataset.key];
      else {
        const number = input.valueAsNumber;
        if (!input.validity.valid || !Number.isSafeInteger(number)) throw new Error(`${input.dataset.key}: escribe un número entero representable sin pérdida de precisión.`);
        Object.defineProperty(values, input.dataset.key, {value: number, enumerable: true, writable: true, configurable: true});
      }
    }
    return values;
  }
  function drawMetadata() {
    metadataBox.replaceChildren(); metadataRaw.value = JSON.stringify(metadata, null, 2);
    const template = templates.find(t => t.template_id === form.elements.template_id.value);
    for (const rule of template?.metadata_contract || []) {
      const wrapper = element("div");
      const title = rule.field_key === "reading_time" ? "Tiempo de lectura (minutos)" : rule.field_key.replaceAll("_", " ");
      const label = title + (rule.is_required ? " · Necesario al publicar" : " · Opcional");
      const value = metadata[rule.field_key];
      if (rule.expected_type === "INT") {
        const input = field(wrapper, "input", label, "metadata-input", Number.isSafeInteger(value) ? value : "");
        input.type = "number"; input.step = "1"; input.dataset.key = rule.field_key;
        input.disabled = metadataMode.checked;
        input.addEventListener("input", () => { input.dataset.dirty = "true"; });
        if (Object.hasOwn(metadata, rule.field_key) && !Number.isSafeInteger(value)) {
          wrapper.append(element("p", "El valor guardado no es un entero compatible con este control. Se conservará si no lo cambias; puedes revisarlo en opciones avanzadas.", "help"));
        }
      } else wrapper.append(element("p", `${label}: este tipo requiere las opciones avanzadas.`, "help"));
      metadataBox.append(wrapper);
    }
    if (!metadataBox.children.length) metadataBox.append(element("p", "No hay campos disponibles para la plantilla seleccionada.", "help"));
  }
  metadataMode.addEventListener("change", () => {
    const requested = metadataMode.checked;
    try {
      metadata = requested ? readMetadata(false) : objectJSON(metadataRaw.value, "Metadatos");
      metadataRaw.disabled = !metadataMode.checked; drawMetadata();
    } catch (error) { metadataMode.checked = !requested; tell(error.message, true); }
  });

  function basicPayload(type) { return type === "CODE" ? {code: "", language: ""} : {text: ""}; }
  function supportedPayload(block) {
    const keys = block.block_type === "CODE" ? ["code", "language"] : ["text"];
    return keys.every(key => !Object.hasOwn(block.content_payload, key) || typeof block.content_payload[key] === "string");
  }
  function readBlock(row, rawMode = row.querySelector(".json-mode").checked) {
    const block = copy(row.editorBlock);
    if (rawMode) block.content_payload = objectJSON(row.querySelector(".payload").value, "Contenido del bloque");
    else {
      // Preserve extra payload keys; only controls actually edited replace values.
      for (const input of row.querySelectorAll(".block-input")) {
        if (input.dataset.dirty) block.content_payload[input.dataset.key] = input.value;
      }
    }
    block.style_config = objectJSON(row.querySelector(".style").value, "Estilos del bloque", true);
    return block;
  }
  function sync() { blocks = [...box.children].map(row => readBlock(row)); }
  function draw() {
    box.replaceChildren();
    blocks.forEach((block, index) => {
      const row = element("section", "", "block"); row.editorBlock = copy(block);
      row.append(element("h3", `Bloque ${index + 1}`));
      const select = field(row, "select", "Tipo de bloque", "block-type");
      for (const [type, label] of [["HEADING", "Encabezado"], ["PARAGRAPH", "Párrafo"], ["CODE", "Código"]]) {
        const option = element("option", label); option.value = type; select.append(option);
      }
      select.value = block.block_type;
      const basic = element("div", "", "block-fields");
      const fields = block.block_type === "CODE" ? [["code", "Código", "textarea"], ["language", "Lenguaje (por ejemplo, python o javascript)", "input"]] : [["text", block.block_type === "PARAGRAPH" ? "Texto del párrafo" : "Texto del encabezado", block.block_type === "PARAGRAPH" ? "textarea" : "input"]];
      for (const [key, label, tag] of fields) {
        const input = field(basic, tag, label, "block-input " + key, typeof block.content_payload[key] === "string" ? block.content_payload[key] : "");
        input.dataset.key = key; if (tag === "textarea") { input.rows = 7; input.spellcheck = key !== "code"; }
        input.addEventListener("input", () => { input.dataset.dirty = "true"; });
      }
      row.append(basic);
      const advanced = element("details", "", "advanced");
      advanced.append(element("summary", "Opciones avanzadas del bloque"));
      const checkLabel = element("label", "", "check");
      const mode = element("input", "", "json-mode"); mode.type = "checkbox";
      checkLabel.append(mode, document.createTextNode("Editar contenido como JSON")); advanced.append(checkLabel);
      const raw = field(advanced, "textarea", "Contenido técnico (objeto JSON)", "payload", JSON.stringify(block.content_payload, null, 2)); raw.rows = 4;
      const style = field(advanced, "textarea", "Estilos opcionales (objeto JSON o null)", "style", JSON.stringify(block.style_config ?? null, null, 2)); style.rows = 3;
      advanced.append(element("p", "Estas opciones son técnicas y no son necesarias para redactar. Los campos adicionales existentes se conservan.", "help"));
      mode.checked = !supportedPayload(block); raw.disabled = !mode.checked;
      basic.querySelectorAll("input,textarea").forEach(input => { input.disabled = mode.checked; });
      if (mode.checked) { advanced.open = true; advanced.prepend(element("p", "Este bloque contiene datos que requieren revisión avanzada. Se conservarán sin convertirlos automáticamente.", "help")); }
      mode.addEventListener("change", () => {
        const requested = mode.checked;
        try {
          if (mode.checked) { const current = readBlock(row, false); raw.value = JSON.stringify(current.content_payload, null, 2); }
          else {
            const payload = objectJSON(raw.value, "Contenido del bloque");
            if (!supportedPayload({...block, content_payload: payload})) throw new Error("Este contenido necesita edición avanzada; los controles de texto no pueden representarlo sin cambiar sus datos.");
            row.editorBlock.content_payload = payload;
            basic.querySelectorAll(".block-input").forEach(input => { input.value = payload[input.dataset.key] ?? ""; delete input.dataset.dirty; });
          }
          raw.disabled = !mode.checked;
          basic.querySelectorAll("input,textarea").forEach(input => { input.disabled = mode.checked; });
        } catch (error) { mode.checked = !requested; tell(error.message, true); }
      });
      row.append(advanced);
      select.addEventListener("change", () => {
        const next = select.value;
        try {
          sync();
          if (JSON.stringify(blocks[index].content_payload) !== JSON.stringify(basicPayload(block.block_type)) && !window.confirm("Cambiar el tipo vaciará el contenido de este bloque. ¿Continuar?")) { select.value = block.block_type; return; }
          blocks[index] = {...blocks[index], block_type: next, content_payload: basicPayload(next)}; dirty = true; draw(); box.children[index].querySelector(".block-type").focus();
        } catch (error) { select.value = block.block_type; tell(error.message, true); }
      });
      const controls = element("div", "", "actions");
      const move = offset => { sync(); const target = index + offset; [blocks[index], blocks[target]] = [blocks[target], blocks[index]]; dirty = true; draw(); box.children[target].querySelector(".block-type").focus(); };
      const up = action("↑ Subir", () => move(-1)), down = action("↓ Bajar", () => move(1));
      up.disabled = index === 0; down.disabled = index === blocks.length - 1;
      controls.append(up, down, action("Quitar bloque", () => {
        if (blocks.length === 1) { tell("El documento necesita al menos un bloque.", true); return; }
        if (!window.confirm(`¿Quitar el bloque ${index + 1}? Sus cambios se guardarán al guardar el borrador.`)) return;
        sync(); blocks.splice(index, 1); dirty = true; draw(); box.children[Math.min(index, blocks.length - 1)].querySelector(".block-type").focus();
      }, "danger"));
      row.append(controls); box.append(row);
    });
    schedulePreview();
  }
  function choices() {
    const previous=form.elements.template_id.value;
    form.elements.template_id.replaceChildren();
    const compatible=templates.filter(t=>t.target_type===form.elements.content_type.value);
    for(const t of compatible){
      const option=element("option",t.name+(t.is_default?" · Predeterminada":""));option.value=t.template_id;form.elements.template_id.append(option);
    }
    if([...form.elements.template_id.options].some(o=>o.value===previous))form.elements.template_id.value=previous;
    else if(compatible.some(t=>t.is_default))form.elements.template_id.value=compatible.find(t=>t.is_default).template_id;
    document.querySelector("#template-help").textContent = compatible.length ? "Plantilla reutilizable; no necesitas crear otra para cada artículo." : "No hay una plantilla compatible con este tipo. Puedes elegir otro tipo o gestionarla en la sección Plantillas.";
  }
  form.elements.content_type.value = "DEV_BLOG"; choices();
  form.elements.content_type.addEventListener("change", () => {
    try { metadata = readMetadata(); choices(); previousTemplate = form.elements.template_id.value; drawMetadata(); }
    catch (error) { form.elements.content_type.value = templates.find(t => t.template_id === form.elements.template_id.value)?.target_type || "DEV_BLOG"; tell(error.message, true); }
  });
  let previousTemplate = form.elements.template_id.value;
  form.elements.template_id.addEventListener("change", () => {
    try { metadata = readMetadata(); previousTemplate = form.elements.template_id.value; drawMetadata(); }
    catch (error) { form.elements.template_id.value = previousTemplate; tell(error.message, true); }
  });
  if(documentId){
    const doc=await api(`/documents/${documentId}`);
    currentDoc = doc;
    form.elements.title.value=doc.title;form.elements.slug.value=doc.slug;form.elements.content_type.value=doc.content_type;choices();
    form.elements.template_id.value=doc.template_id;form.elements.content_type.disabled=true;
    metadata=doc.metadata_values??{};blocks=doc.canvas_blocks;
    document.querySelector("#editor-state").textContent=`Estado: ${doc.status}. Editar EN_REVISION devuelve BORRADOR. Publicar o guardar una publicación editable encola una compilación local, sin despliegue.`;
    locked = doc.status === "ARCHIVADO" || (doc.status === "PUBLICADO" && !doc.frozen_template?.allow_published_edit);
  }else blocks=[{block_type:"HEADING",content_payload:{text:""},style_config:null}];
  previousTemplate = form.elements.template_id.value;
  draw(); drawMetadata();
  document.querySelector("#document-fields").disabled = locked; saveButton.disabled = true;
  if (currentDoc?.status === "PUBLICADO" && !locked) saveButton.textContent = "Guardar cambios y compilar";
  const profile = documentId ? await api(`/documents/${documentId}/presentation`) : {author:"Alessandra Beltrán",description:"",date:new Date().toISOString().slice(0,10),categories:[],image:"",image_alt:""};
  const images = await api("/images");
  for (const image of images.items) { const option = element("option", image.split("/").pop()); option.value = image; form.elements.public_image.append(option); }
  for (const key of ["author","description","date","image","image_alt"]) form.elements["public_" + key].value = profile[key] || "";
  form.elements.public_categories.value = (profile.categories || []).join(", ");
  if (profile.binding) document.querySelector("#presentation-fields").hidden = true;
  if (profile.source_preserved) document.querySelector("#editor-state").textContent += " Fuente Quarto original íntegra conservada. Artículo importado e inmutable; tablas, listas y enlaces permanecen en su fuente original.";
  if (currentDoc?.status === "PUBLICADO") document.querySelectorAll("#presentation-fields input,#presentation-fields select,#presentation-fields textarea").forEach(input => { input.disabled = true; });
  if (currentDoc) {
    lifecycle(currentDoc, document.querySelector("#editor-actions"), () => window.location.reload(), () => { if (dirty) throw new Error("Guarda los cambios del editor antes de esta operación."); });
    const review = document.querySelector("#review-details");
    if (currentDoc.latest_review) {
      review.append(element("h3", "Observaciones recibidas"));
      for (const finding of currentDoc.latest_review.findings) review.append(element("p", finding.issue || JSON.stringify(finding)));
      if (!currentDoc.latest_review.findings.length) review.append(element("p", "El dictamen recibido no contiene observaciones."));
    }
    const task = await api(`/documents/${documentId}/review-status`);
    review.append(element("p", `Solicitud de revisión: ${task.status}. ${task.error || ""}`));
    if (task.status === "FAILED" && task.attempts < 3) review.append(action("Reintentar envío de revisión", async () => { await api(`/documents/${documentId}/retry-review`, "POST", {}); window.location.reload(); }));
  }
  document.querySelector("#metrics-load").addEventListener("click", async () => {
    const result = document.querySelector("#metrics-result");
    if (!documentId) { result.textContent = "Guarda y publica el documento antes de consultar métricas."; return; }
    const params = new URLSearchParams();
    if (document.querySelector("#metrics-from").value) params.set("date_from", document.querySelector("#metrics-from").value);
    if (document.querySelector("#metrics-to").value) params.set("date_to", document.querySelector("#metrics-to").value);
    try { const data = await api(`/documents/${documentId}/metrics?${params}`); result.textContent = `Visitas: ${data.views_total}; visitantes: ${data.unique_visitors}; tiempo medio: ${data.avg_dwell_time_sec} s; rebote: ${data.bounce_rate_bp} puntos base; conversión: ${data.conversion_rate_bp} puntos base; impresiones: ${data.ad_impressions}; ciclo: ${data.post_lifecycle_stage}. Referencia: ${data.metric_reference_id}`; }
    catch (error) { result.textContent = error.message; }
  });
  function schedulePreview() {
    clearTimeout(previewTimer);
    if (!previewEnabled || !previewSession || previewSocket?.readyState !== WebSocket.OPEN) return;
    previewTimer = setTimeout(() => {
      try {
        sync(); previewSocket.send(JSON.stringify({session_id:previewSession,csrf_token:csrf,sequence:++previewSequence,delta_canvas_blocks:blocks.map((b,i)=>({...b,order_index:i+1})),delta_metadata_values:readMetadata()}));
      } catch (error) { document.querySelector("#preview-status").textContent = error.message; }
    }, 350);
  }
  function connectPreview() {
    if (!documentId || locked) { document.querySelector("#preview-status").textContent = "Guarda primero un borrador editable para activar la vista."; return; }
    previewEnabled = true;
    previewSocket = new WebSocket(`${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/api/v1/documents/${documentId}/live-preview`);
    previewSocket.onmessage = event => {
      const data = JSON.parse(event.data);
      if (data.type === "ready") { previewSession = data.session_id; previewSequence = 0; reconnectDelay = 1000; schedulePreview(); }
      else if (data.type === "error") document.querySelector("#preview-status").textContent = data.message;
      else if (data.rendered_preview_payload !== undefined) {
        document.querySelector("#preview-frame").srcdoc = '<!doctype html><html lang="es"><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'"><style>body{font:16px/1.6 system-ui;color:#243831;padding:16px;overflow-wrap:anywhere}h2{color:#006b57}pre{white-space:pre-wrap}</style><body>' + data.rendered_preview_payload + '</body></html>';
        document.querySelector("#preview-status").textContent = "Vista de bloques sincronizada. No es un renderizado de Quarto.";
      }
    };
    previewSocket.onclose = () => {
      previewSession = null;
      if (!previewEnabled) return;
      document.querySelector("#preview-status").textContent = "Conexión interrumpida; se intentará reconectar. El texto permanece en el editor.";
      setTimeout(connectPreview, reconnectDelay); reconnectDelay = Math.min(reconnectDelay*2,10000);
    };
    previewSocket.onerror = () => { document.querySelector("#preview-status").textContent = "No se pudo conectar con la previsualización privada."; };
  }
  document.querySelector("#preview-start").addEventListener("click", () => { if (!previewSocket || previewSocket.readyState === WebSocket.CLOSED) connectPreview(); });
  setInterval(() => { if (previewSession && previewSocket?.readyState === WebSocket.OPEN) previewSocket.send(JSON.stringify({type:"heartbeat",session_id:previewSession,csrf_token:csrf})); },30000);
  window.addEventListener("pagehide", () => { previewEnabled = false; previewSocket?.close(); });
  form.addEventListener("input", () => { dirty = true; schedulePreview(); });
  form.addEventListener("change", () => { dirty = true; schedulePreview(); });
  document.querySelector("#add-block").addEventListener("click",()=>{try{sync();blocks.push({block_type:"PARAGRAPH",content_payload:{text:""},style_config:null});dirty=true;draw();box.lastElementChild.querySelector(".block-type").focus();}catch(e){tell(e.message,true);}});
  form.addEventListener("submit",async event=>{
    event.preventDefault();const button=document.querySelector("#save-document");button.disabled=true;
    try{
      if (locked) return;
      sync(); metadata=readMetadata(); const data={title:form.elements.title.value,slug:form.elements.slug.value,template_id:form.elements.template_id.value,metadata_values:metadata,canvas_blocks:blocks.map((b,i)=>({...b,order_index:i+1}))};
      if(!documentId){data.content_type=form.elements.content_type.value;data.canvas_blocks.forEach(b=>delete b.block_id);}
      const result=await api(documentId?`/documents/${documentId}`:"/documents",documentId?"PUT":"POST",data);
      if (!currentDoc || !["PUBLICADO","ARCHIVADO"].includes(currentDoc.status)) {
        await api(`/documents/${documentId || result.document_id}/presentation`, "PUT", {author:form.elements.public_author.value,description:form.elements.public_description.value,date:form.elements.public_date.value,categories:form.elements.public_categories.value.split(",").map(s=>s.trim()).filter(Boolean),image:form.elements.public_image.value,image_alt:form.elements.public_image_alt.value});
      }
      dirty = false;
      tell(currentDoc?.status === "PUBLICADO" ? "Cambios guardados; compilación local encolada, sin despliegue." : "Borrador guardado. No se ha publicado.");
      if(!documentId)window.location.assign(`/admin/documents/${result.document_id}/edit`);
      else {
        const saved = await api(`/documents/${documentId}`);
        blocks = saved.canvas_blocks; metadata = saved.metadata_values ?? {}; draw(); drawMetadata();
        document.querySelector("#editor-state").textContent = `Estado: ${saved.status}. ${saved.status === "PUBLICADO" ? "Compilación local encolada; despliegue no solicitado." : "El borrador se guardó sin publicar."}`;
      }
    }catch(error){tell(error.message,true);}finally{button.disabled=locked;}
  });
  saveButton.disabled = locked;
}

async function templateManager(){
  const form=document.querySelector("#template-form"),container=document.querySelector("#templates");let editing=null;
  function reset(){editing=null;form.reset();form.elements.target_type.disabled=false;form.elements.allow_published_edit.disabled=false;document.querySelector("#template-heading").textContent="Crear plantilla";}
  async function load(){
    const items=await allTemplates();container.replaceChildren();
    for(const t of items){
      const card=element("article","","card");card.append(element("h2",t.name),element("p",t.target_type),element("p",t.is_default?"Predeterminada":"Plantilla disponible","badge"));
      const controls=element("div","","actions");
      controls.append(action("Editar",()=>{editing=t.template_id;form.elements.name.value=t.name;form.elements.target_type.value=t.target_type;form.elements.is_default.checked=t.is_default;form.elements.allow_published_edit.checked=t.allow_published_edit;form.elements.metadata_contract.value=JSON.stringify(t.metadata_contract,null,2);form.elements.layout_structure.value=JSON.stringify(t.layout_structure,null,2);form.elements.target_type.disabled=true;form.elements.allow_published_edit.disabled=true;document.querySelector("#template-heading").textContent="Editar plantilla";form.scrollIntoView({behavior:"smooth"});form.elements.name.focus();}));
      if(items.length>1)controls.append(action("Eliminar",async()=>{
        if(!window.confirm(`¿Eliminar «${t.name}»? Si tiene documentos asociados, la operación se bloqueará sin modificarlos.`))return;
        await api(`/templates/${t.template_id}`,"DELETE");reset();await load();tell("Plantilla eliminada; las invariantes se conservaron.");
      },"danger"));
      card.append(controls);container.append(card);
    }
  }
  document.querySelector("#reset-template").addEventListener("click",reset);
  form.addEventListener("submit",async event=>{
    event.preventDefault();const button=form.querySelector("button[type=submit]");button.disabled=true;
    try{
      const data={name:form.elements.name.value,is_default:form.elements.is_default.checked,metadata_contract:JSON.parse(form.elements.metadata_contract.value),layout_structure:JSON.parse(form.elements.layout_structure.value)};
      if(!editing){data.target_type=form.elements.target_type.value;data.allow_published_edit=form.elements.allow_published_edit.checked;}
      await api(editing?`/templates/${editing}`:"/templates",editing?"PUT":"POST",data);reset();await load();tell("Plantilla guardada.");
    }catch(error){tell(error.message,true);}finally{button.disabled=false;}
  });
  await load();
}
const initialize={documents,editor,templates:templateManager,builds:buildManager,dashboard:serviceStatus}[view];
if(initialize)initialize().catch(error=>tell(error.message,true));
