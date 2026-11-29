"use strict";
const EDITOR_REVISION = "2026-10-28-preview-3";
const view = document.body.dataset.view;
const csrf = document.body.dataset.csrf;
let documentId = document.body.dataset.documentId;
const message = document.querySelector("#message");
const pendingKeys = new Map();

function tell(text, error = false) {
  message.hidden = false;
  message.textContent = text;
  message.classList.toggle("error", error);
  message.setAttribute("role", error ? "alert" : "status");
  if (error && view === "editor") message.scrollIntoView({block:"center"});
}
function revealControl(control) {
  if (!control) return;
  let parent = control.parentElement;
  while (parent) { if (parent.tagName === "DETAILS") parent.open = true; parent = parent.parentElement; }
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
  let response;
  try { response = await fetch("/api/v1" + path, {method, headers, credentials:"same-origin", body: data === undefined ? undefined : JSON.stringify(data)}); }
  catch { throw new Error('No se pudo conectar con el CMS. Comprueba que la API esté iniciada y vuelve a intentar.'); }
  const result = response.status === 204 ? null : await response.json().catch(()=>null);
  if (response.status === 401) { window.location.assign("/admin/login"); throw new Error("Sesión caducada."); }
  if (!response.ok) {
    const detail = result?.detail;
    if (view === "editor" && Array.isArray(detail)) {
      const controls = {title:"title",slug:"slug",template_id:"template_id",content_type:"content_type",author:"public_author",date:"public_date",description:"public_description",categories:"public_categories",image:"public_image",image_alt:"public_image_alt"};
      const labels = {title:"Título",slug:"Dirección del artículo",template_id:"Plantilla",content_type:"Tipo de documento",author:"Autora",date:"Fecha de publicación",description:"Resumen",categories:"Categorías",image:"Portada",image_alt:"Descripción de portada",metadata_values:"Detalles de la publicación",canvas_blocks:"Contenido del artículo"};
      throw new Error(detail.map(error => {
        const key = error.loc[1], control = document.querySelector("#document-form")?.elements[controls[key]];
        revealControl(control);
        const hints = {missing:"Completa este campo.",int_type:"Escribe un número entero.",string_pattern_mismatch:"Usa minúsculas, números y guiones."};
        const hint = error.type === "string_too_short" && key === "title" ? "Escribe al menos cinco caracteres." : hints[error.type] || error.msg;
        return `${labels[key] || "Artículo"}: ${hint}`;
      }).join(" "));
    }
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

function lifecycle(doc, container, refresh, before = () => {}, tools = {}) {
  if (["BORRADOR", "EN_REVISION"].includes(doc.status)) {
    if (doc.status === "BORRADOR") (tools.review || container).append(action("Solicitar revisión", async () => {
      before(); await api(`/documents/${doc.document_id}/submit-review`, "POST", {}); await refresh();
    }));
    container.append(action("Publicar", async () => {
      before(); const findings = doc.latest_review?.findings || [];
      if (!window.confirm(findings.length ? "Hay observaciones. ¿Confirmas publicar la versión guardada con ellas?" : "¿Publicar la versión guardada? El sitio en línea no cambiará todavía.")) return;
      await api(`/documents/${doc.document_id}/publish`, "POST", {override_review_warnings: findings.length > 0}); await refresh();
    }, ""));
  }
  if (doc.status === "PUBLICADO") (tools.archive || container).append(action("Archivar publicación", async () => {
    before(); if (!window.confirm(`¿Archivar «${doc.title}»? Es definitivo: se quitará de la próxima versión local. El sitio en línea no cambia.`)) return;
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
      card.append(element("h2", ({SUCCEEDED:"Compilado localmente",FAILED:"No se pudo compilar",RUNNING:"Compilando localmente",QUEUED:"En espera del trabajador"})[job.status] || job.status), element("p", `Trabajo ${job.id}`), element("p", `Intentos: ${job.attempts}/3. Despliegue: no solicitado.`));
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
    const page = await api("/documents?content_type=" + (new URLSearchParams(location.search).get("type") === "LANDING_CV" ? "LANDING_CV" : "DEV_BLOG") + "&limit=20" + (cursor ? "&cursor=" + encodeURIComponent(cursor) : ""));
    if (!cursor) container.replaceChildren();
    if (!page.items.length && !container.children.length) container.append(element("p", "Todavía no hay documentos. Crea tu primer borrador."));
    document.querySelector(".heading h1").textContent = new URLSearchParams(location.search).get("type") === "LANDING_CV" ? "Mi presentaci\u00f3n" : "Art\u00edculos";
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
  const metadataRaw = {value:""};
  const metadataMode = {checked:false,addEventListener:()=>{}};
  const saveButton = document.querySelector("#save-document");
  document.querySelector("#retry-editor").onclick = () => location.reload();
  await verifyEditorVersion();
  const loadedDoc = documentId ? await api(`/documents/${documentId}`) : null;
  const isReadOnly = loadedDoc?.status === "ARCHIVADO" || (loadedDoc?.status === "PUBLICADO" && (loadedDoc.content_type === "DEV_BLOG" || !loadedDoc.frozen_template?.allow_published_edit));
  const [profile, categoryData, originalSource, templates] = await Promise.all([
    documentId ? api(`/documents/${documentId}/presentation`) : Promise.resolve({author:"Alessandra Beltr\u00e1n",description:"",date:new Date().toLocaleDateString("en-CA"),categories:[],image:"",image_alt:""}),
    api("/categories"),
    isReadOnly ? api(`/documents/${documentId}/original`) : Promise.resolve(null),
    isReadOnly ? Promise.resolve([]) : allTemplates()
  ]);
  if (profile.source_preserved && !originalSource?.original && isReadOnly) throw new Error("No se pudo recuperar la fuente original. No se mostrar\u00e1 una conversi\u00f3n incompleta.");
  if ((!isReadOnly && !window.tinymce) || !window.DOMPurify || !window.markdownit) throw new Error("No se pudieron cargar las herramientas del editor. Reinicia la API del CMS y vuelve a intentar.");
  let rendering = false, loaded = false;
  let blocks = [], metadata = {}, serial = 0, manualSlug = Boolean(documentId), locked = false, dirty = false, currentDoc = null;
  let previewSocket = null, previewSession = null, previewSequence = 0, previewEnabled = false, previewTimer = null;
  const copy = value => structuredClone(value);
  const isObject = value => value !== null && typeof value === "object" && !Array.isArray(value);
  const typeLabels = {HEADING:"Encabezado",PARAGRAPH:"Párrafo",CODE:"Código"};
  const statusLabels = {BORRADOR:"Borrador",EN_REVISION:"En revisión",PUBLICADO:"Publicado",ARCHIVADO:"Archivado"};
  form.addEventListener("invalid", event => { revealControl(event.target); }, true);
  function renderEditorialActions() {
    for (const id of ["editor-actions","review-actions","archive-actions"]) document.querySelector("#"+id).replaceChildren();
    lifecycle(currentDoc, document.querySelector("#editor-actions"), () => window.location.reload(), () => { if (dirty) throw new Error("Guarda los cambios del editor antes de esta operación."); }, {review:document.querySelector("#review-actions"),archive:document.querySelector("#archive-actions")});
    document.querySelector("#metrics-section").hidden = !["PUBLICADO","ARCHIVADO"].includes(currentDoc.status);
  }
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
    const template = currentDoc?.status === "PUBLICADO" ? currentDoc.frozen_template : templates.find(t => t.template_id === form.elements.template_id.value);
    for (const rule of template?.metadata_contract || []) {
      const wrapper = element("div");
      const title = rule.field_key === "reading_time" ? "Tiempo de lectura (minutos)" : rule.field_key.replaceAll("_", " ");
      const label = title + (rule.is_required ? " · Necesario al publicar" : " · Opcional");
      if (rule.is_required) document.querySelector("#publication-details").open = true;
      const value = metadata[rule.field_key];
      if (rule.expected_type === "INT") {
        const input = field(wrapper, "input", label, "metadata-input", Number.isSafeInteger(value) ? value : "");
        input.type = "number"; input.step = "1"; input.dataset.key = rule.field_key;
        input.disabled = metadataMode.checked;
        input.addEventListener("input", () => { input.dataset.dirty = "true"; });
        if (Object.hasOwn(metadata, rule.field_key) && !Number.isSafeInteger(value)) {
          wrapper.append(element("p", "El valor guardado no es un entero compatible con este control. Se conservará si no lo cambias; puedes revisarlo en opciones avanzadas.", "help"));
        }
      } else wrapper.append(element("p", `${label}: este tipo no tiene un control compatible; se conserva sin cambios.`, "help"));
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
  function readBlock(row) {
    const block = copy(row.editorBlock);
    if (row.querySelector(".rich-target") && !row.richEditor) throw new Error("Espera a que el editor termine de cargar.");
    if (row.richEditor) {
      const value = row.richEditor.getContent();
      if (value !== row.initialRich) { block.block_type = "RICH_TEXT"; block.content_payload = {html: canonicalImages(value)}; }
    } else for (const input of row.querySelectorAll(".block-input")) {
      if (input.dataset.dirty) block.content_payload[input.dataset.key] = input.value;
    }
    return block;
  }
  function sync() { if (rendering) throw new Error("El editor est\u00e1 preparando el contenido. Espera un momento."); blocks = [...box.children].map(readBlock); }
  async function draw(focusLast = false) {
    rendering = true;
    const editors = [];
    for (const row of box.children) row.richEditor?.remove();
    box.replaceChildren();
    blocks.forEach((block,index) => {
      const row=element("section","","block"); row.editorBlock=copy(block);
      row.append(element("h3", `Parte ${index+1}`));
      if (block.block_type === "CODE" || block.block_type === "HEADING" || form.elements.content_type.value === "LANDING_CV") {
        for (const key of block.block_type === "CODE" ? ["code","language"] : ["text"]) {
          const input=field(row,key === "code" || block.block_type === "PARAGRAPH" ? "textarea":"input",key === "code" ? "C\u00f3digo (no se ejecuta)" : key === "language" ? "Lenguaje":"Encabezado","block-input",block.content_payload[key] || "");
          input.dataset.key=key; input.addEventListener("input",()=>input.dataset.dirty="true");
        }
      } else {
        const target=element("textarea","","rich-target"); target.id="rich-"+serial++; target.style.visibility="hidden"; row.append(target);
        const content=block.block_type === "RICH_TEXT" ? block.content_payload.html : "<p>"+escapeHTML(block.content_payload.text || "").replaceAll("\n","<br>")+"</p>";
        target.value=displayImages(content);
        editors.push(tinymce.init({target,license_key:"gpl",base_url:"/admin/assets/vendor/tinymce",suffix:".min",menubar:false,promotion:false,branding:false,statusbar:false,height:350,
          plugins:"lists link table image",toolbar:"undo redo | blocks | bold italic | bullist numlist | link table | articleimage image",
          block_formats:"P\u00e1rrafo=p; Encabezado=h2; Subencabezado=h3",convert_urls:false,readonly:locked,
          image_dimensions:false,image_description:true,automatic_uploads:false,paste_data_images:false,
          setup: ed=>{
            ed.ui.registry.addButton("articleimage",{text:"Elegir imagen",onAction:()=>chooseImage((path,alt)=>{ed.insertContent('<img src="'+displayURL(path)+'" alt="'+escapeHTML(alt)+'">'); dirty=true; schedulePreview();})});
            ed.on("init",()=>{row.richEditor=ed;row.initialRich=ed.getContent();});
            ed.on("input change",()=>{dirty=true;schedulePreview();});
          }
        }));
      }
      const controls=element("div","","actions");
      for (const [label,offset] of [["Subir",-1],["Bajar",1]]) {
        const button=action(label,()=>{sync();[blocks[index],blocks[index+offset]]=[blocks[index+offset],blocks[index]];dirty=true;return draw();});
        button.disabled=locked || index+offset<0 || index+offset>=blocks.length; controls.append(button);
      }
      const remove=action("Quitar",()=>{if(blocks.length===1)return;sync();blocks.splice(index,1);dirty=true;return draw();});remove.disabled=locked;controls.append(remove);
      row.append(controls);box.append(row);
    });
    try {
      await Promise.all(editors);
      if (focusLast) {
        const row = box.lastElementChild;
        row.scrollIntoView({block:"center"});
        if (row.richEditor) row.richEditor.focus(); else row.querySelector(".block-input")?.focus();
      }
    } finally { rendering = false; }
    schedulePreview();
  }
  function choices() {
    const previous=form.elements.template_id.value;
    form.elements.template_id.replaceChildren();
    // Las plantillas históricas creadas por import_content no son una elección
    // automática de redacción. Al editar se conservan todas, incluida la actual.
    const compatible=templates.filter(t=>t.target_type===form.elements.content_type.value && (documentId || !/^Migraci[oó]n Quarto\s*·/iu.test(t.name)));
    for(const t of compatible){
      const option=element("option",t.name+(t.is_default?" · Predeterminada":""));option.value=t.template_id;form.elements.template_id.append(option);
    }
    if([...form.elements.template_id.options].some(o=>o.value===previous))form.elements.template_id.value=previous;
    else if(compatible.some(t=>t.is_default))form.elements.template_id.value=compatible.find(t=>t.is_default).template_id;
    document.querySelector("#template-help").textContent = compatible.length ? "Puedes reutilizar esta plantilla en varios artículos." : "No hay una plantilla compatible para redactar. Elige otro tipo o revisa Plantillas.";
    if (!compatible.length) document.querySelector("#article-settings").open = true;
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
    const doc=loadedDoc;
    currentDoc = doc;
    form.elements.title.value=doc.title;form.elements.slug.value=doc.slug;form.elements.content_type.value=doc.content_type;choices();
    if (![...form.elements.template_id.options].some(option => option.value === doc.template_id)) {
      const option = element("option", "Plantilla conservada del documento"); option.value = doc.template_id; form.elements.template_id.append(option);
    }
    form.elements.template_id.value=doc.template_id;form.elements.content_type.disabled=true;
    metadata=doc.metadata_values??{};blocks=doc.canvas_blocks;
    locked = doc.status === "ARCHIVADO" || (doc.status === "PUBLICADO" && (doc.content_type === "DEV_BLOG" || !doc.frozen_template?.allow_published_edit));
    document.querySelector("#editor-state").textContent = `Estado: ${statusLabels[doc.status]}.${locked ? " Este artículo no admite cambios." : " Guarda tus cambios antes de publicar."}`;
  }else blocks=[{block_type:"PARAGRAPH",content_payload:{text:""},style_config:null}];
  previousTemplate = form.elements.template_id.value;
  if (!locked) { form.hidden=false; await draw(); }
  drawMetadata();
  document.querySelector("#document-fields").disabled = locked;
  if (currentDoc?.status === "PUBLICADO" && !locked) saveButton.textContent = "Guardar cambios";
  for (const key of ["author","description","date","image","image_alt"]) form.elements["public_" + key].value = profile[key] || "";
  const selectedCategories = new Set(profile.categories || []);
  const options = document.querySelector("#category-options");
  for (const name of [...new Set([...categoryData.items,...selectedCategories])]) {
    const label=element("label","","check");const check=element("input");check.type="checkbox";check.name="public_categories";check.value=name;check.checked=selectedCategories.has(name);label.append(check,document.createTextNode(name));options.append(label);
  }
  const coverPreview=document.querySelector("#cover-preview"),coverStatus=document.querySelector("#cover-status");
  function coverURL(){
    const path=form.elements.public_image.value;
    coverPreview.hidden=!path;
    if(path)coverPreview.src=displayURL(path);else coverPreview.removeAttribute("src");
    coverPreview.alt=form.elements.public_image_alt.value || "Portada del art\u00edculo";
    coverStatus.textContent=path ? "Portada seleccionada. Se conserva al guardar." : "Este art\u00edculo no tiene portada.";
  }
  function selectCover(path,alt){form.elements.public_image.value=path;form.elements.public_image_alt.value=alt;coverURL();dirty=true;}
  const coverActions=document.querySelector("#cover-actions");
  coverActions.append(action("Subir imagen",()=>chooseImage(selectCover,true,{path:form.elements.public_image.value,alt:form.elements.public_image_alt.value})),action("Elegir de la biblioteca",()=>chooseImage(selectCover,false,{path:form.elements.public_image.value,alt:form.elements.public_image_alt.value})),action("Quitar portada",()=>{selectCover("","");}));
  form.elements.public_image_alt.addEventListener("input",()=>{coverPreview.alt=form.elements.public_image_alt.value;});
  coverPreview.onerror=()=>{coverStatus.textContent="No se pudo cargar la vista previa. La portada guardada se conserva; comprueba la conexión y reintenta.";};
  coverURL();
  if(locked) renderReadOnly(loadedDoc,profile,originalSource);
  if (profile.binding) document.querySelectorAll("[data-presentation-section]").forEach(section => { section.hidden = true; });
  if (profile.source_preserved) document.querySelector("#editor-state").textContent += " Se conserva el artículo original importado.";
  for (const name of ["public_author","public_date"]) {
    form.elements[name].required = !profile.binding;
    if (!profile.binding && !form.elements[name].value && !locked) document.querySelector("#publication-details").open = true;
  }
  if (currentDoc?.status === "PUBLICADO") {
    document.querySelectorAll(".publication-field,#category-options input").forEach(input => { input.disabled = true; });
    coverActions.hidden=true;
    coverStatus.textContent=profile.image ? 'La portada quedó fijada al publicar.' : 'Esta publicación no tiene portada.';
  }
  document.querySelector("#metrics-section").hidden = !currentDoc || !["PUBLICADO","ARCHIVADO"].includes(currentDoc.status);
  if (currentDoc) {
    renderEditorialActions();
    const review = document.querySelector("#review-details");
    if (currentDoc.latest_review) {
      review.append(element("h3", "Observaciones recibidas"));
      for (const finding of currentDoc.latest_review.findings) review.append(element("p", finding.issue || JSON.stringify(finding)));
      if (!currentDoc.latest_review.findings.length) review.append(element("p", "El dictamen recibido no contiene observaciones."));
    }
    const task = await api(`/documents/${documentId}/review-status`).catch(()=>({status:"UNAVAILABLE"}));
    const reviewLabels = {NOT_REQUESTED:"Sin revisión solicitada",QUEUED:"Revisión pendiente de envío",SENDING:"Enviando a revisión",SENT:"Esperando respuesta",FAILED:"No se pudo enviar la revisión",DONE:"Revisión recibida",STALE:"Revisión anterior"};
    review.append(element("p", `${reviewLabels[task.status] || task.status}. ${task.error || ""}`));
    if (task.status === "FAILED" && task.attempts < 3) review.append(action("Reintentar envío de revisión", async () => { await api(`/documents/${documentId}/retry-review`, "POST", {}); window.location.reload(); }));
  } else document.querySelector("#review-details").append(element("p", "Guarda el artículo para solicitar una revisión."));
  document.querySelector("#metrics-load").addEventListener("click", async () => {
    const result = document.querySelector("#metrics-result");
    if (!documentId) { result.textContent = "Guarda y publica el documento antes de consultar métricas."; return; }
    const params = new URLSearchParams();
    if (document.querySelector("#metrics-from").value) params.set("date_from", document.querySelector("#metrics-from").value);
    if (document.querySelector("#metrics-to").value) params.set("date_to", document.querySelector("#metrics-to").value);
    try { const data = await api(`/documents/${documentId}/metrics?${params}`); result.textContent = `Visitas: ${data.views_total}; visitantes: ${data.unique_visitors}; tiempo medio: ${data.avg_dwell_time_sec} s; rebote: ${data.bounce_rate_bp} puntos base; conversión: ${data.conversion_rate_bp} puntos base; impresiones: ${data.ad_impressions}; ciclo: ${data.post_lifecycle_stage}. Referencia: ${data.metric_reference_id}`; }
    catch (error) { result.textContent = error.message; }
  });
  const previewDialog=document.querySelector("#preview-dialog"), previewFrame=document.querySelector("#preview-frame"), previewStatus=document.querySelector("#preview-status");
  const previewRetry=document.querySelector("#preview-retry"), previewLogin=document.querySelector("#preview-login");
  let previewAttempt=0, retryCount=0, responseTimer=null;
  function stopPreview(){
    previewEnabled=false;previewAttempt++;clearTimeout(previewTimer);clearTimeout(responseTimer);
    const socket=previewSocket;previewSocket=null;previewSession=null;socket?.close();
  }
  function previewError(text,login=false){
    clearTimeout(responseTimer);previewFrame.hidden=true;previewFrame.removeAttribute("srcdoc");
    previewStatus.textContent=text;previewRetry.hidden=login;previewLogin.hidden=!login;
  }
  function schedulePreview() {
    if(!document.querySelector('#preview-dialog')?.open)return;
    if(dirty){stopPreview();previewError("Guarda el borrador para actualizar la vista previa");return;}
    if(!previewEnabled || !previewSession || previewSocket?.readyState!==WebSocket.OPEN)return;
    clearTimeout(previewTimer);
    previewTimer=setTimeout(()=>{
      if(dirty || !previewDialog.open)return;
      previewFrame.hidden=true;previewFrame.removeAttribute("srcdoc");
      previewStatus.textContent="Cargando la versi\u00f3n guardada...";
      previewSocket.send(JSON.stringify({session_id:previewSession,csrf_token:csrf,sequence:++previewSequence,delta_canvas_blocks:currentDoc.canvas_blocks,delta_metadata_values:currentDoc.metadata_values || {}}));
      clearTimeout(responseTimer);
      responseTimer=setTimeout(()=>{stopPreview();previewError("El servicio no respondi\u00f3. Comprueba su terminal y pulsa Reintentar.");},15000);
    },100);
  }
  async function previewGet(path){
    let response;
    try{response=await fetch('/api/v1'+path,{credentials:'same-origin',cache:'no-store'});}catch{throw new Error("No se pudo conectar con la API. Comprueba su terminal y pulsa Reintentar.");}
    if(response.status===401){const error=new Error("La sesi\u00f3n ha vencido. Vuelve a iniciar sesi\u00f3n.");error.login=true;throw error;}
    if(response.status===403)throw new Error("No tienes permiso para consultar este borrador.");
    if(response.status===404)throw new Error("No se encontr\u00f3 el borrador o la API usa una versi\u00f3n anterior. Comprueba el art\u00edculo y reinicia la API si la actualizaste.");
    if(!response.ok)throw new Error("La API no pudo preparar la vista previa. Pulsa Reintentar.");
    return response.json();
  }
  async function connectPreview(){
    stopPreview();
    previewRetry.hidden=true;previewLogin.hidden=true;previewFrame.hidden=true;previewFrame.removeAttribute('srcdoc');
    if(!documentId || dirty){previewError("Guarda el borrador para actualizar la vista previa");return;}
    previewStatus.textContent="Conectando con el servicio de vista previa...";
    const attempt=previewAttempt;
    try{
      const doc=await previewGet(`/documents/${documentId}`);
      if(attempt!==previewAttempt || !previewDialog.open)return;
      if(doc.status==='ARCHIVADO' || (doc.status==='PUBLICADO' && (doc.content_type==='DEV_BLOG' || !doc.frozen_template?.allow_published_edit)))throw new Error("Este art\u00edculo ya est\u00e1 publicado y no admite cambios. Vuelve al listado para consultarlo.");
      const services=await previewGet('/services');
      if(attempt!==previewAttempt || !previewDialog.open)return;
      if(services.preview!=='CONFIGURED')throw new Error("La vista previa no est\u00e1 configurada. Configura la direcci\u00f3n y el token compartido, reinicia la API e inicia el servicio en el puerto 8001. Despu\u00e9s pulsa Reintentar.");
      currentDoc=doc;
      previewEnabled=true;
      const socket=new WebSocket(`${location.protocol==='https:'?'wss':'ws'}://${location.host}/api/v1/documents/${documentId}/live-preview`);
      previewSocket=socket;
      socket.onmessage=event=>{
        if(attempt!==previewAttempt || !previewDialog.open)return;
        let data;try{data=JSON.parse(event.data);}catch{stopPreview();previewError("La API devolvi\u00f3 una respuesta incompatible. Rein\u00edciala y pulsa Reintentar.");return;}
        if(data.type==='ready'){
          if(data.protocol_version!==2){stopPreview();previewError("La API usa una versi\u00f3n anterior de vista previa. Reinicia la API y el servicio y pulsa Reintentar.");return;}
          previewSession=data.session_id;previewSequence=0;retryCount=0;schedulePreview();
        }else if(data.type==='error'){
          const login=data.code==='PREVIEW_AUTH' || data.code==='PREVIEW_CSRF';
          stopPreview();previewError(data.message || "El servicio no pudo generar la vista previa. Pulsa Reintentar.",login);
        }else if(data.rendered_preview_payload!==undefined && data.sequence===previewSequence && !dirty){
          if(data.protocol_version!==2){stopPreview();previewError("Reinicia la API y el servicio para actualizar la vista previa.");return;}
          clearTimeout(responseTimer);
          const content=DOMPurify.sanitize(displayImages(data.rendered_preview_payload));
          previewFrame.srcdoc='<!doctype html><html lang="es"><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'; img-src '+location.origin+'"><style>body{font:16px/1.7 system-ui;color:#243831;padding:16px;overflow-wrap:anywhere}h2,h3{color:#006b57}img{max-width:100%;max-height:360px;object-fit:contain}pre{white-space:pre-wrap;background:#edf8f2;padding:12px}table{border-collapse:collapse;width:100%}td,th{border:1px solid #b3d6c5;padding:8px}a{color:#006b57}</style><body>'+content+'</body></html>';
          previewFrame.hidden=false;
          previewStatus.textContent="Versi\u00f3n guardada del borrador. Vista previa del contenido. El dise\u00f1o final puede variar.";
          previewRetry.hidden=true;
        }
      };
      socket.onerror=()=>{if(attempt===previewAttempt)previewError("No se pudo abrir la conexi\u00f3n privada. Comprueba la API y pulsa Reintentar.");};
      socket.onclose=event=>{
        if(attempt!==previewAttempt || !previewEnabled || !previewDialog.open)return;
        previewSession=null;
        if(event.code===1008){stopPreview();previewError("La sesi\u00f3n ha vencido o no tienes permiso. Vuelve a iniciar sesi\u00f3n.",true);return;}
        previewError("Conexi\u00f3n interrumpida. El contenido del editor se conserva. Se intentar\u00e1 reconectar; tambi\u00e9n puedes pulsar Reintentar.");
        if(retryCount++<3)previewTimer=setTimeout(connectPreview,Math.min(1000*2**retryCount,8000));
      };
    }catch(error){if(attempt===previewAttempt)previewError(error.message,Boolean(error.login));}
  }
  document.querySelector('#preview-start').addEventListener('click',()=>{previewDialog.showModal();retryCount=0;connectPreview();});
  previewRetry.addEventListener('click',()=>{retryCount=0;connectPreview();});
  document.querySelector('#preview-back').addEventListener('click',()=>previewDialog.close());
  previewDialog.addEventListener('close',()=>{stopPreview();previewFrame.hidden=true;previewFrame.removeAttribute('srcdoc');document.querySelector('#preview-start').focus();});
  setInterval(()=>{if(previewEnabled && previewSession && previewSocket?.readyState===WebSocket.OPEN)previewSocket.send(JSON.stringify({type:'heartbeat',session_id:previewSession,csrf_token:csrf}));},30000);
  window.addEventListener('pagehide',stopPreview);
  form.addEventListener("input", () => { dirty = true; schedulePreview(); });
  form.addEventListener("change", () => { dirty = true; schedulePreview(); });
  async function addContent(type) {
    if (locked || !loaded) return;
    try { sync(); blocks.push({block_type:type,content_payload:basicPayload(type),style_config:null}); dirty=true; await draw(true); }
    catch (error) { tell(error.message,true); }
  }
  for (const [id,type] of [["add-block","PARAGRAPH"],["add-heading","HEADING"],["add-code","CODE"]]) document.querySelector("#"+id).addEventListener("click",()=>addContent(type));
  form.addEventListener("submit",async event=>{
    event.preventDefault();const button=document.querySelector("#save-document");button.disabled=true;
    try{
      if (locked || !loaded || rendering) return;
      document.querySelector("#save-status").textContent="Guardando art\u00edculo...";
      sync(); metadata=readMetadata(); const data={title:form.elements.title.value,slug:form.elements.slug.value,template_id:form.elements.template_id.value,metadata_values:metadata,canvas_blocks:blocks.map((b,i)=>({...b,order_index:i+1}))};
      if(!documentId){data.content_type=form.elements.content_type.value;data.canvas_blocks.forEach(b=>delete b.block_id);}
      const wasNew=!documentId;
      const result=await api(documentId?`/documents/${documentId}`:"/documents",documentId?"PUT":"POST",data);
      if (wasNew) { documentId=result.document_id; history.replaceState(null,"",`/admin/documents/${documentId}/edit`); blocks=(await api(`/documents/${documentId}`)).canvas_blocks; await draw(); }
      if (!currentDoc || !["PUBLICADO","ARCHIVADO"].includes(currentDoc.status)) {
        await api(`/documents/${documentId || result.document_id}/presentation`, "PUT", {author:form.elements.public_author.value,description:form.elements.public_description.value,date:form.elements.public_date.value,categories:[...options.querySelectorAll("input:checked")].map(input=>input.value),image:form.elements.public_image.value,image_alt:form.elements.public_image_alt.value});
      }
      dirty = false;
      document.querySelector("#save-status").textContent="Art\u00edculo guardado. El sitio en internet no ha cambiado.";
      tell(currentDoc?.status === "PUBLICADO" ? "Cambios guardados para la próxima versión local." : "Borrador guardado. No se ha publicado.");
      if(wasNew)window.location.assign(`/admin/documents/${result.document_id}/edit`);
      else {
        const saved = await api(`/documents/${documentId}`);
        currentDoc = saved; blocks = saved.canvas_blocks; metadata = saved.metadata_values ?? {}; await draw(); drawMetadata(); renderEditorialActions();
        document.querySelector("#editor-state").textContent = `Estado: ${statusLabels[saved.status]}. ${saved.status === "PUBLICADO" ? "Cambios guardados. El sitio en línea no ha cambiado." : "Borrador guardado."}`;
      }
    }catch(error){tell(error.message,true);document.querySelector("#save-status").textContent=error.message;}finally{button.disabled=locked;}
  });
  loaded=true;
  saveButton.disabled = locked;
  form.hidden=locked;
  document.querySelector("#editor-heading").textContent=locked ? "Consultar art\u00edculo" : documentId ? "Editar art\u00edculo" : "Escribir art\u00edculo";
  if(locked) document.querySelector("#editor-state").textContent = currentDoc.status === "ARCHIVADO" ? "Art\u00edculo archivado: este estado es definitivo y no admite cambios." : "Este art\u00edculo ya est\u00e1 publicado y no admite cambios.";
  else if(!documentId)document.querySelector("#editor-state").textContent="Escribe y guarda para continuar despu\u00e9s.";
  document.querySelector("#preview-tool").hidden=locked;
  document.querySelector("#review-tool").hidden=false;
  window.addEventListener("beforeunload",event=>{if(dirty){event.preventDefault();event.returnValue="";}});
}

async function templateManager(){
 const form=document.querySelector("#template-form"),container=document.querySelector("#templates"),rulesBox=document.querySelector("#template-rules");let editing=null,layout={regions:["header","main_canvas","footer"]};
 function addRule(rule={field_key:"",expected_type:"INT",is_required:false}){
  const row=element("div","","card"); const key=element("input");key.value=rule.field_key;key.required=true;key.setAttribute("aria-label","Nombre del campo");
  const label=element("label","Obligatorio al publicar");const required=element("input");required.type="checkbox";required.checked=rule.is_required;label.prepend(required);
  row.append(key,element("p","Tipo: n\u00famero entero"),label,action("Quitar campo",()=>row.remove()));rulesBox.append(row);
 }
 function reset(){editing=null;layout={regions:["header","main_canvas","footer"]};form.reset();form.elements.target_type.disabled=false;form.elements.allow_published_edit.disabled=false;rulesBox.replaceChildren();addRule({field_key:"reading_time",is_required:false});}
 async function load(){container.replaceChildren();for(const t of await allTemplates()){
  const card=element("article","","card");card.append(element("h2",t.name),element("p",t.target_type));
  card.append(action("Editar",()=>{editing=t.template_id;layout=structuredClone(t.layout_structure);for(const key of ["name","target_type"])form.elements[key].value=t[key];for(const key of ["is_default","allow_published_edit"])form.elements[key].checked=t[key];form.elements.target_type.disabled=true;form.elements.allow_published_edit.disabled=true;rulesBox.replaceChildren();t.metadata_contract.forEach(addRule);form.scrollIntoView();}));
  card.append(action("Eliminar",async()=>{if(!confirm("Eliminar esta plantilla? Si tiene documentos asociados se conserva la restriccion existente."))return;await api(`/templates/${t.template_id}`,"DELETE");reset();await load();}));container.append(card);
 }}
 document.querySelector("#add-rule").onclick=()=>addRule();document.querySelector("#reset-template").onclick=reset;
 form.onsubmit=async event=>{event.preventDefault();try{
  const data={name:form.elements.name.value,is_default:form.elements.is_default.checked,layout_structure:layout,metadata_contract:[...rulesBox.children].map(row=>({field_key:row.querySelector("input").value,expected_type:"INT",is_required:row.querySelector('[type=checkbox]').checked}))};
  if(!editing){data.target_type=form.elements.target_type.value;data.allow_published_edit=form.elements.allow_published_edit.checked;}
  await api(editing?`/templates/${editing}`:"/templates",editing?"PUT":"POST",data);reset();await load();tell("Plantilla guardada.");
 }catch(error){tell(error.message,true);}};reset();await load();
}
const initialize={documents,editor,templates:templateManager,builds:buildManager,dashboard:serviceStatus}[view];
if(initialize)initialize().catch(error=>view === "editor" ? editorLoadFailure(error) : tell(error.message,true));

function escapeHTML(value){const node=document.createElement("div");node.textContent=value;return node.innerHTML.replaceAll('"','&quot;');}
function displayURL(path){return path.startsWith("/media/")?"/admin"+path:path.startsWith("/assets/images/")?"/admin/image/"+path.split("/").pop():path;}
function displayImages(value){return value.replace(/src="(\/media\/[^" ]+|\/assets\/images\/[^" ]+)"/g,(_,path)=>'src="'+displayURL(path)+'"');}
function canonicalImages(value){return value.replaceAll('/admin/media/','/media/').replaceAll('/admin/image/','/assets/images/');}

async function verifyEditorVersion() {
  const response = await fetch('/admin/editor-status', {credentials:'same-origin',cache:'no-store'});
  if (response.status === 401 || response.redirected) { location.assign('/admin/login'); throw new Error('Inicia sesión de nuevo.'); }
  if (!response.ok) throw new Error('El servidor activo usa una versión anterior del CMS. Reinicia la API y pulsa Reintentar. Tus artículos no han cambiado.');
  const status = await response.json();
  if (status.revision !== EDITOR_REVISION || document.body.dataset.editorVersion !== EDITOR_REVISION || !status.assets_current) {
    throw new Error('Los archivos del editor y la API pertenecen a versiones distintas. Reinicia la API y pulsa Reintentar.');
  }
}

function editorLoadFailure(error) {
  document.querySelector('#document-form').hidden=true;
  document.querySelector('#document-fields').disabled=true;
  document.querySelector('#save-document').disabled=true;
  document.querySelector('#article-reader').hidden=true;
  document.querySelectorAll('.editor-tool').forEach(section=>section.hidden=true);
  document.querySelector('#editor-state').textContent='No se ha podido abrir el artículo. El guardado está bloqueado para proteger su contenido.';
  document.querySelector('#editor-load-message').textContent=error.message || 'No se pudo conectar con el CMS. Comprueba que la API esté iniciada.';
  document.querySelector('#editor-load-error').hidden=false;
  document.querySelector('#retry-editor').onclick=()=>location.reload();
}

function importedReading(source) {
  let fence=null;
  const body=source.original.replace(/^---\s*\r?\n[\s\S]*?\r?\n---\s*/, '').split('\n').map(line=>{
    const marker=line.match(/^\s*(`{3,}|~{3,})/);
    if(marker){if(!fence)fence=marker[1];else if(marker[1][0]===fence[0] && marker[1].length>=fence.length)fence=null;return line;}
    if(fence)return line;
    return line.replace(/!\[([^\]]*)\]\(([^)]*)\)\{([^}]*)\}/g,(_,alt,path,attrs)=>{
      const description=attrs.match(/fig-alt="([^"]*)"/);
      return '!['+(alt || description?.[1] || '').replaceAll(']','\\]')+']('+path+')';
    });
  }).join('\n');
  const markdown=markdownit({html:true,linkify:false});
  const originalFence=markdown.renderer.rules.fence;
  markdown.renderer.rules.fence=(tokens,index,...args)=>tokens[index].info.trim()==='{=html}' ? tokens[index].content : originalFence(tokens,index,...args);
  const reading=element('div','','imported-reading');
  reading.innerHTML=DOMPurify.sanitize(markdown.render(body));
  reading.querySelectorAll('img').forEach(img=>{
    const path=new URL(img.getAttribute('src'),location.origin+'/'+source.path).pathname;
    if(path.startsWith('/assets/images/'))img.src=displayURL(path);else img.remove();
  });
  reading.querySelectorAll('.back-to-blog').forEach(link=>link.remove());
  return reading;
}

function renderReadOnly(doc, profile, source) {
  const reader=document.querySelector('#article-reader');reader.replaceChildren();
  reader.append(element('h2',doc.title));
  if(profile.description)reader.append(element('p',profile.description,'article-summary'));
  reader.append(element('h3','Contenido del artículo'));
  const content=source?.original ? importedReading(source) : element('div','','imported-reading');
  if(!source?.original){
    for(const block of doc.canvas_blocks){
      const payload=block.content_payload;
      if(block.block_type==='RICH_TEXT'){const part=element('div');part.innerHTML=DOMPurify.sanitize(displayImages(payload.html));content.append(part);}
      else if(block.block_type==='CODE'){const pre=element('pre');pre.append(element('code',payload.code || ''));content.append(pre);}
      else content.append(element(block.block_type==='HEADING'?'h3':'p',payload.text || ''));
    }
  }
  reader.append(content);
  reader.append(element('h3','Portada'));
  if(profile.image){
    // La portada se muestra una sola vez, también cuando figuraba en la fuente importada.
    content.querySelectorAll('img').forEach(img=>{if(img.getAttribute('src')===displayURL(profile.image))img.remove();});
    const image=element('img','','reader-cover');image.src=displayURL(profile.image);image.alt=profile.image_alt || 'Portada del artículo';reader.append(image);
  }else reader.append(element('p','Este artículo no tiene portada.'));
  reader.append(element('h3','Categorías'));
  const categories=element('div','','category-options');
  for(const name of profile.categories || [])categories.append(element('span',name,'badge'));
  if(!categories.children.length)categories.append(element('p','Sin categorías.'));
  reader.append(categories,element('h3','Detalles de publicación'),element('p',[profile.author,profile.date].filter(Boolean).join(' · ')));
  const back=element('a','Volver a artículos','button secondary');back.href='/admin/documents';reader.append(back);reader.hidden=false;
}

async function chooseImage(selected,uploadNow=false,current={}){
 const opener=document.activeElement;
 const dialog=element('dialog','','media-dialog');dialog.setAttribute('aria-labelledby','media-heading');
 const heading=element('h2','Biblioteca de im\u00e1genes');heading.id='media-heading';
 const close=action('Cerrar',()=>dialog.close());close.setAttribute('aria-label','Cerrar biblioteca de im\u00e1genes');
 const top=element('div','','dialog-heading');top.append(heading,close);
 const grid=element('div','','media-grid');grid.setAttribute('role','listbox');grid.setAttribute('aria-label','Im\u00e1genes disponibles');
 const upload=element('input');upload.type='file';upload.accept='image/jpeg,image/png,image/webp';upload.hidden=true;
 const alt=element('input');alt.id='media-alt';alt.value=current.alt || '';
 const altLabel=element('label','Descripci\u00f3n accesible');altLabel.htmlFor=alt.id;
 const status=element('p');status.setAttribute('role','status');status.setAttribute('aria-live','polite');
 const selectedPreview=element('img');selectedPreview.hidden=true;
 const selectedName=element('p','Selecciona una miniatura para verla aqu\u00ed.');
 const aside=element('section','','media-selected');aside.setAttribute('aria-label','Imagen seleccionada');aside.append(selectedPreview,selectedName,altLabel,alt);
 let uploadTouched=false;
 let selectedPath=current.path || '';
 const use=action('Usar imagen seleccionada',()=>{
   if(!selectedPath)return;
   if(!alt.value.trim()){status.textContent='Escribe una descripci\u00f3n accesible antes de usar la imagen.';alt.focus();return;}
   selected(selectedPath,alt.value.trim());dialog.close();
 });use.id='media-use';use.disabled=!selectedPath;
 function select(path,moveFocus=false){
   selectedPath=path;use.disabled=false;selectedPreview.src=displayURL(path);selectedPreview.alt=alt.value || 'Vista previa de la imagen seleccionada';selectedPreview.hidden=false;
   selectedName.textContent=path.split('/').pop();
   for(const button of grid.children){const active=button.dataset.path===path;button.setAttribute('aria-selected',String(active));button.tabIndex=active?0:-1;if(active && moveFocus){button.focus();button.scrollIntoView({block:'nearest'});}}
 }
 function item(path,first=false){
   const existing=[...grid.children].find(button=>button.dataset.path===path);
   if(existing){if(first)grid.prepend(existing);return existing;}
   const button=element('button','','media-option');button.type='button';button.dataset.path=path;button.setAttribute('role','option');button.setAttribute('aria-selected',String(path===selectedPath));button.tabIndex=!grid.children.length || path===selectedPath?0:-1;
   const img=element('img');img.src=displayURL(path);img.alt='';img.loading='lazy';
   button.append(img,element('span',path.split('/').pop()));button.addEventListener('click',()=>select(path));
   if(first)grid.prepend(button);else grid.append(button);
   return button;
 }
 grid.addEventListener('keydown',event=>{
   const options=[...grid.children],index=options.indexOf(document.activeElement);if(index<0)return;
   const next=event.key==='Home'?0:event.key==='End'?options.length-1:['ArrowRight','ArrowDown'].includes(event.key)?Math.min(index+1,options.length-1):['ArrowLeft','ArrowUp'].includes(event.key)?Math.max(index-1,0):null;
   if(next!==null){event.preventDefault();select(options[next].dataset.path,true);}
 });
 alt.addEventListener('input',()=>{selectedPreview.alt=alt.value || 'Vista previa de la imagen seleccionada';});
 const uploadButton=action('Subir imagen',()=>upload.click());
 const retry=action('Reintentar biblioteca',load);retry.hidden=true;
 async function load(){
   uploadTouched=false;retry.hidden=true;status.textContent='Cargando biblioteca...';
   try{const result=await api('/images');result.items.forEach(path=>item(path));if(selectedPath)select(selectedPath);if(!uploadTouched)status.textContent='Selecciona una miniatura y pulsa Usar imagen seleccionada.';}
   catch{if(!uploadTouched)status.textContent='No se pudo cargar la biblioteca. La selecci\u00f3n del art\u00edculo se conserva. Pulsa Reintentar biblioteca.';retry.hidden=false;}
 }
 upload.onchange=async()=>{
   if(!upload.files[0])return;
   uploadTouched=true;uploadButton.disabled=true;status.textContent='Subiendo imagen...';
   try{
     const data=new FormData();data.append('file',upload.files[0]);
     const response=await fetch('/api/v1/media',{method:'POST',headers:{'X-CSRF-Token':csrf},credentials:'same-origin',body:data});
     const result=await response.json().catch(()=>null);
     if(!response.ok)throw new Error(response.status===401?'La sesi\u00f3n ha vencido. Vuelve a iniciar sesi\u00f3n.':result?.detail?.message || 'No se pudo subir la imagen. La selecci\u00f3n anterior se conserva.');
     item(result.path,true);select(result.path,true);dialog.dataset.uploaded=result.path;
     status.textContent='Imagen guardada en la biblioteca. Describe la imagen y pulsa Usar imagen seleccionada.';
   }catch(error){status.textContent=error.message || 'No se pudo subir la imagen. Reintenta; la selecci\u00f3n del art\u00edculo se conserva.';}
   finally{uploadButton.disabled=false;upload.value='';}
 };
 const layout=element('div','','media-layout');layout.append(grid,aside);
 const footer=element('div','','media-footer');footer.append(use,action('Cancelar',()=>dialog.close()));
 dialog.append(top,uploadButton,upload,status,retry,layout,footer);
 dialog.addEventListener('close',()=>{dialog.remove();if(opener?.isConnected)opener.focus();});
 document.body.append(dialog);dialog.showModal();close.focus();if(selectedPath)select(selectedPath);load();if(uploadNow)upload.click();
}
