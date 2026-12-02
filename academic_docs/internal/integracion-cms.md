> Actualización 2026-10-28: RICH_TEXT y medios privados son extensiones locales adicionales. Véase [editor-visual.md](editor-visual.md); las referencias posteriores a imágenes solo en assets/ describen la etapa anterior.

# Integración local CMS y Quarto

## Fuentes y alcance

Se revisaron nuevamente los cuatro PDF disponibles. CMS Core (11 páginas) es normativo. FastAPI orienta la implementación; REST y GraphQL son comparativos. Las tablas siguen truncadas en pp. 4–6; los otros materiales no completan el enumerador ni los payloads. No se incorpora GraphQL ni `/api/v1/articulos`.

Simbología: `!` obligatorio, `?` opcional, `#` generado o solo lectura, `@` inmutable. Las entidades y campos normativos están en contrato-cms.md (pp. 2–5 del PDF).

## Extensiones locales explícitas

- **PARAGRAPH provisional**, autorizado por la instrucción actual: `block_type ! = PARAGRAPH`, `content_payload ! = {text !: string}`. Sin otras claves, sin coerción de números a texto. Normaliza CRLF/CR a LF y conserva párrafos separados por líneas vacías. Implementación aislada en block_extensions.py; OpenAPI incluye la condición sobre el payload. No se atribuye al PDF.
- HEADING conserva `text`, convención local previa. No se añade `level`. CODE utiliza `code`/`language` del ejemplo de p. 5. No se amplían otros enums ni los tipos de metadatos: sigue INT.
- Presentation es información local de exportación, **no** un nuevo expected_type ni una ampliación del metadata_contract: author, description, date editorial, categories, image e image_alt. Se almacena aparte. GET/PUT `/api/v1/documents/{id}/presentation` y GET `/images` están protegidos. Se fija al publicar. Las imágenes deben existir dentro de assets/images.
- GET `/documents`, `/builds`, `/services`, `/images`, `/documents/{id}/review-status`, POST `/builds/{id}/retry` y `/documents/{id}/retry-review` son extensiones operativas locales.
- Compilación: QUEUED, RUNNING, SUCCEEDED, FAILED. Despliegue: NOT_REQUESTED. Estos estados no sustituyen los cuatro estados editoriales.

## Operaciones implementadas y referencias

| Operación | Regla o resultado | Referencia |
|---|---|---|
| Plantillas POST/GET/PUT/DELETE | Invariantes de una predeterminada y mínimo una; eliminación asociada sigue bloqueada por ambigüedad | pp. 2–3, 6–7 |
| Documentos POST/GET/PUT/DELETE | Creación BORRADOR, validaciones, permisos; nunca asignación libre de status | pp. 7–8, 10 |
| POST publish | BORRADOR o EN_REVISION, metadatos completos, confirmación de observaciones, frozen_template y published_at; 202 y trabajo persistido | pp. 3, 9, 11 |
| PUT PUBLICADO editable | Valida contra plantilla congelada; sigue PUBLICADO y encola otra instantánea. No permite cambiar su plantilla | pp. 3, 8 |
| POST archive | Solo PUBLICADO, terminal, conserva registro; encola salida sin ese documento | pp. 3, 9 |
| POST submit-review | Solo BORRADOR con texto; configuración técnica necesaria; EN_REVISION + outbox, 202 | pp. 8–9, 11 |
| POST review-report | Agente técnico autenticado, EN_REVISION, correlación de solicitud/revisión; rechaza callback obsoleto | p. 9 |
| WebSocket live-preview | Sesión administrativa, origen y CSRF, estado editable, session_id, secuencia, heartbeat 30 s y reconexión del panel | pp. 8, 10–11 |
| GET metrics | PUBLICADO/ARCHIVADO, fechas, HTTP externo, timeout 15 s, validación, sin persistencia ni cálculo local | pp. 10–11 |

Las mutaciones administrativas requieren cookie de sesión, rol, CSRF e Idempotency-Key. La publicación y el encolado se confirman en una transacción SQLite. La API responde 202 cuando el compilador continuará fuera de la solicitud: no afirma que el artefacto exista ni que esté desplegado. La auditoría no se convierte en requisito obligatorio. Con findings no vacíos hace falta override_review_warnings=true; de lo contrario, 409 sin cambiar datos.

Idempotencia persistente 24 h para operaciones de estado; submit-review utiliza 1 h. Callback técnico utiliza 24 h con actor técnico y cabecera X-Review-Request. El body no determina la identidad del agente. Editar EN_REVISION devuelve BORRADOR e invalida tareas antiguas.

## Instantáneas y trabajador

builds contiene snapshot JSON autorizado, SHA-256, estado, intentos, lease, error y artefacto. La instantánea incluye solo publicaciones, su plantilla congelada, presentación y fuentes originales importadas verificadas. La unicidad del digest y la idempotencia impiden duplicar trabajos por reintentos.

`python -m apps.backend.worker` es un proceso independiente: reclama un trabajo transaccionalmente, exporta a var/builds/ID/INTENTO/source, ejecuta Quarto con --no-execute y timeout 180 s, escribe render.log y manifest.json privados y conserva el artefacto en source/_site. La API nunca invoca Quarto. Un lease de 240 s detecta interrupciones; los fallos se reintentan manualmente, máximo tres intentos, conservando el mismo ID de trabajo y la misma instantánea.

Cada intento usa una carpeta nueva. Un fallo no sobrescribe el último resultado correcto. El servidor de artefactos escoge el SUCCEEDED de ID más reciente, no el último intento finalizado; un trabajo viejo no reemplaza una salida más nueva. No hay despliegue implementado ni modificación de docs/.

La exportación copia únicamente index.qmd, blog/index.qmd, styles.scss, .nojekyll y los directorios públicos assets, templates, proyectos y posts. No copia el repositorio entero, docs, _site, backend, var, .env, pruebas o materiales. Rechaza rutas fuera del árbol, enlaces simbólicos y extensiones privadas. Las rutas CMS solo pueden escribir páginas index.qmd en posts o paginas dentro de la exportación.

Los bloques nuevos se generan como HTML escapado dentro de una cerca de longitud segura, evitando HTML editorial activo, shortcodes, cierres de cerca e inyección YAML. CODE nunca se ejecuta. La configuración exportada es una copia del proyecto confiable, con ejecución desactivada. style_config y layout_structure editoriales no se ejecutan como CSS, Jinja, Python ni filtros Quarto; la presentación pública sigue en las plantillas EJS existentes.

## Migración conservadora de contenido

`apps.backend.import_content --dry-run` no inicializa ni modifica la base real. Detecta correspondencias y conflictos. `--apply` crea primero una copia SQLite mediante backup online, vuelve a simular y aplica todo en una transacción; si hay conflictos no aplica artículos. No hay migraciones destructivas: las tablas nuevas son aditivas y review_tasks incorpora lease si falta.

Correspondencia única: imports.source → document_id, digest y original completo. La reejecución devuelve UNCHANGED; un archivo alterado después de importarse requiere conciliación, sin sobrescritura silenciosa. Los slugs ocupados por otro documento son conflicto.

Los ocho artículos contienen tablas, listas, Markdown, imágenes con atributos y HTML de navegación cuyo esquema de bloque completo no está definido. **No se afirma convertir esas estructuras a bloques editables sin pérdida.** Se conserva el original íntegro en imports.original, se valida su hash y se utiliza literalmente al exportar la publicación inmutable. Los bloques forman un índice de lectura de encabezados, texto Markdown y código; el original conserva la representación exacta. El informe avisa de esta estrategia para cada artículo y el panel identifica la fuente preservada. Esto evita importación parcial silenciosa y no inventa bloques para tablas, listas o imágenes.

La migración histórica es una operación local separada: crea PUBLICADO con plantilla congelada no editable y sin dictamen ficticio. published_at usa la fecha editorial original a las 00:00:00Z como convención de migración, **no como hora histórica verificada**. La fecha editorial original se conserva en la fuente y presentación; imported_at registra la importación por separado. La fecha actual no reemplaza las fechas de los artículos.

## Inicio, perfil y proyectos

LANDING_CV existe en el contrato. Se vinculan dos documentos de texto, cada uno con un único PARAGRAPH, a la descripción de portada y a la biografía de Sobre mí. Su plantilla permite edición publicada; cada guardado encola compilación sin regresar a BORRADOR. El trabajador sustituye solo el texto en una copia de index.qmd, con comprobación de coincidencia única. Títulos, fotografía, logotipo, tarjetas, enlaces, navegación y disposición siguen en Quarto. No se inventan bloques visuales ni un editor visual de toda la portada.

Otros LANDING_CV se exportan como páginas de texto en paginas/SLUG/index.qmd, sin agregarlas automáticamente al menú. Archivar una vinculación no borra una sección de diseño estático: conserva el texto original de reserva del sitio. Es una limitación deliberada de esta vinculación textual, no un borrado de la landing completa.

No existe tipo PROJECT confirmado ni esquema para las tarjetas de portafolio: los tres proyectos no se importan como un tipo inventado. Se copian y siguen disponibles en la salida.

## Servicios externos

- **Agente:** adaptador HTTP con token de envío; callback exige otro token y X-Review-Request. Outbox persistente, timeout 10 s, errores y reintentos visibles. Sin configuración: 503 sin cambiar estado. `apps.backend.test_agent` es únicamente un doble de prueba: cada finding dice SERVICIO DE PRUEBA. No es una revisión experta real.
- **Previsualización:** apps.backend.preview_service es un proceso separado sin persistencia; autentica su petición técnica y renderiza bloques escapados. El WebSocket de la API transmite al adaptador y al panel. El iframe no permite scripts ni acceso al mismo origen; utiliza CSP restrictiva. La secuencia local envía el lienzo completo como delta de reemplazo (decisión local porque el PDF no define el algoritmo de deltas). No persiste texto no guardado y no representa Quarto con exactitud.
- **Métricas:** adaptador HTTP autenticado; sin proveedor devuelve «Servicio de métricas no configurado». Los datos de pruebas son fixtures identificadas, no números reales. El enum de post_lifecycle_stage sigue truncado: se conserva como texto externo y se documenta que falta confirmar su catálogo; no se inventan valores adicionales.
- **Alojamiento/despliegue:** no configurado ni ejecutado. GitHub Pages solo conserva el sitio estático actual.

## Pendientes concretos

Confirmar PARAGRAPH con el profesor, completar esquemas y límites truncados, acordar reasignación entre tipos al borrar plantillas, conectar un agente real y proveedor analítico si se requieren, y definir el despliegue futuro con aprobación independiente. La compilación y los servicios locales funcionan sin credenciales comerciales.
