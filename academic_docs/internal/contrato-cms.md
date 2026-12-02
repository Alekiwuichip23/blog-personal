# CMS Core: contrato revisado y alcance de la etapa 2

**Registro histórico de las etapas 2 y mejora inicial del editor.** Las restricciones de integración y de párrafos descritas aquí correspondían a esas etapas. El estado actual, las extensiones autorizadas, los protocolos adicionales y la migración están documentados en [integracion-cms.md](integracion-cms.md), que prevalece para la implementación actual. Las referencias y reglas normativas del PDF se conservan.

Documento interno; no se genera con Quarto ni se copia a `docs/`.

## Fuentes consultadas

Se leyeron los cuatro PDF de `academic_docs/materiales-profesor/`:

- **Especificacion_API_CMS_Core_v1.pdf**, 11 páginas: fuente normativa del dominio y las operaciones. Las referencias siguientes usan la numeración física del PDF.
- **fastapi_material (1).pdf**, 7 páginas: entorno virtual y Uvicorn (pp. 1–2), parámetros (pp. 3–5), modelos de entrada/salida y filtrado (pp. 5–6), HTTP y OpenAPI (p. 7).
- **API_REST_INFORMACION.pdf**, 6 páginas: recursos e identificadores (pp. 1–2), madurez y CRUD (p. 3), idempotencia, seguridad y caché (p. 4), compromisos y protocolos complementarios (pp. 5–6).
- **GRAPHQL_INFORMACION.pdf**, 5 páginas: selección de datos (pp. 1–2), esquemas, resolutores y operaciones (p. 3), ventajas y riesgos (pp. 4–5). Es material comparativo; no se implementa GraphQL.

REST y GraphQL no tenían texto extraíble: se revisaron las páginas renderizadas. Se comprobó visualmente también que las elipsis del diccionario CMS Core en pp. 4–6 están en el PDF, no son solo un defecto de extracción.

## Simbología

- `!`: obligatorio.
- `?`: opcional.
- `#`: generado por el sistema o de solo lectura.
- `@`: inmutable tras su creación.

## Entidades y relaciones normativas

CMS Core pp. 1–3: Template define reglas de metadatos y diseño; Document contiene un lienzo ordenado de CanvasBlock y utiliza una plantilla. Al publicar se congela parte de esa plantilla en Document. ReviewReport es un dictamen externo; PreviewSession identifica el canal; MetricSnapshot procede del servicio analítico y no se persiste en la base del CMS.

| Entidad | Campo | Tipo y marcas |
|---|---|---|
| Template | template_id | `!#` UUIDv7 |
| | name | `!` string |
| | target_type | `!@` enum |
| | is_default | `!` boolean |
| | allow_published_edit | `!@` boolean |
| | metadata_contract | `!` lista de 1..N reglas |
| Regla de metadato | field_key | `!` string |
| | expected_type | `!` enum |
| | is_required | `!` boolean |
| Template | layout_structure | `!` objeto JSON |
| | created_at | `!#@` timestamp |
| Document | document_id | `!#` UUIDv7 |
| | slug, title | `!` string |
| | content_type | `!@` enum |
| | status | `!#` enum |
| | template_id | `!` UUIDv7 |
| | frozen_template | `?#` objeto |
| | metadata_values | `?` objeto |
| | canvas_blocks | `!` lista de 1..N bloques |
| CanvasBlock | block_id | `!#` UUIDv7 |
| | block_type | `!` enum |
| | order_index | `!` entero positivo secuencial |
| | content_payload | `!` objeto JSON |
| | style_config | `?` objeto JSON |
| Document | latest_review | `?#` objeto |
| ReviewReport | report_id | `!#` UUIDv7 |
| | findings | `!` lista de 0..N hallazgos |
| | audited_at | `!#@` timestamp |
| Document | updated_at | `!#` timestamp |
| | published_at | `?#` timestamp |
| PreviewSession | session_id | UUIDv7; el flujo completo queda pendiente |
| MetricSnapshot | metric_reference_id | Identificador externo; tipo no detallado en el glosario |

Las marcas de obligatoriedad describen la entidad. Los campos `#` se devuelven, no se aceptan como asignación libre en las altas. El editor puede devolver un block_id que ya pertenezca al documento para conservar su identidad; los nuevos bloques reciben otro UUIDv7.

## Estados e invariantes (pp. 2–3)

Template tiene estado conceptual ACTIVA; el contrato no define un campo `status` de Template entre sus atributos y no se añade uno.

Debe existir al menos una plantilla y exactamente una predeterminada. Se inicializa una plantilla de trabajo DEV_BLOG sin contenido importado. Promover otra predeterminada desmarca la anterior dentro de la misma transacción.

Document: BORRADOR → EN_REVISION → PUBLICADO → ARCHIVADO; EN_REVISION puede volver a BORRADOR al editar. Además, el endpoint de publicación admite explícitamente BORRADOR o EN_REVISION (p. 9).

- PUBLICADO nunca vuelve a BORRADOR ni EN_REVISION.
- ARCHIVADO es terminal y totalmente inmutable.
- PUBLICADO y ARCHIVADO nunca se eliminan físicamente.
- Al publicar se copian layout_structure, metadata_contract y allow_published_edit en frozen_template.
- PUBLICADO bloquea edición si frozen_template.allow_published_edit=false.
- Si esa bandera es true, editar requiere validar contra la instantánea y disparar compilación externa.
- Las observaciones del revisor no son por sí solas un veto, pero los metadatos obligatorios deben estar completos antes de publicar.

## Operaciones del PDF y estado local

| Operación | Éxito y errores normativos destacados | Página | Etapa 2 |
|---|---|---|---|
| POST /api/v1/templates | 201; 409 nombre repetido; 422 contrato vacío; idempotencia 24h | 6 | Implementado |
| GET /api/v1/templates | 200 items y next_cursor; target_type/cursor/limit | 6 | Implementado |
| PUT /api/v1/templates/{template_id} | 200; 409 atributos @; 422 retirar única predeterminada | 7 | Implementado |
| DELETE /api/v1/templates/{template_id} | 200 IDs y conteo; 409 última; 422 fallback inexistente; reasignación híbrida | 7 | Parcial, restricciones conservadoras abajo |
| POST /api/v1/documents | 201 BORRADOR; 409 slug; 422 plantilla inexistente/incompatible; idempotencia 24h | 7 | Implementado |
| GET /api/v1/documents/{document_id} | 200 representación; 404 inexistente | 7–8 | Implementado |
| PUT /api/v1/documents/{document_id} | 200/202; 409 bloqueos; 422 metadatos de publicado; EN_REVISION→BORRADOR | 8 | Borradores y correcciones implementados; PUBLICADO editable devuelve 503 sin cambiarlo |
| GET /api/v1/documents/{document_id}/live-preview | Upgrade WebSocket 101; restricciones; heartbeat 30s; reconexión | 8 | No registrado; necesita servidor externo y contrato de deltas |
| POST /api/v1/documents/{document_id}/submit-review | 200/202; 409 estado; 422 sin texto; idempotencia 1h | 8–9 | Precondiciones y 503 explícito; no cambia estado |
| POST /api/v1/documents/{document_id}/review-report | 200; 409 fuera EN_REVISION; idempotencia 24h | 9 | No registrado: identidad de agente y callback pendientes |
| POST /api/v1/documents/{document_id}/publish | 200/202 PUBLICADO; 409 estado; 422 metadatos; idempotencia 24h | 9 | Precondiciones y 503 explícito; no publica |
| POST /api/v1/documents/{document_id}/archive | 200 ARCHIVADO; 409 fuera PUBLICADO; idempotencia 24h | 9 | Implementado; no hay publicaciones reales importadas |
| DELETE /api/v1/documents/{document_id} | 204; 409 PUBLICADO/ARCHIVADO | 10 | Implementado |
| GET /api/v1/documents/{document_id}/metrics | 200 datos externos; 409 no publicado; 504 timeout 15s | 10 | Precondición y 503 explícito; no inventa ni almacena métricas |

Las respuestas efectivas documentadas se consultan en `/admin/openapi.json`. Las operaciones pendientes no se anuncian como implementadas ni devuelven falsos 200/202. No existe `/api/v1/articulos`.

## Validación por momento

- Alta/edición de BORRADOR: estructura del cuerpo, UUIDv7, compatibilidad de plantilla, lista no vacía de bloques, índices consecutivos y objetos JSON. Metadatos opcionales/incompletos se pueden guardar: no se exige el 100% de los obligatorios en esta fase (pp. 7–9).
- Precondición de publicación: todos los obligatorios y tipos visibles del contrato; null no satisface INT y un booleano no cuenta como entero. Luego se devuelve 503 porque el pipeline no está integrado. No se modifica el documento (p. 9).
- PUBLICADO editable: bloqueado con 503 hasta poder coordinar la recompilación; no se afirma cumplir ese flujo todavía (pp. 3 y 8).
- No se ejecutan content_payload, layout_structure, HTML ni plantillas proporcionadas por la usuaria. Los payloads son datos, no código Python, Jinja o Quarto.

## Ambigüedades verificadas y decisiones locales

1. **Diccionario truncado (pp. 4–6).** No se conocen longitudes máximas ni todos los enums. Solo se habilitan los tipos de contenido visibles DEV_BLOG/LANDING_CV. El editor ofrece HEADING y CODE, que aparecen completos. La descripción de párrafo y sección visual existe, pero no se inventan sus identificadores de enum: están pendientes de una copia sin elipsis. Para expected_type se habilita solamente INT, que aparece completo en el ejemplo. Este es un subconjunto local, no una afirmación de enum completo.
2. **Reglas de cadena.** `title` exige mínimo 5, inicio visible en p. 4; no se inventa un máximo contractual. `name` exige texto no vacío. El slug se restringe a minúsculas ASCII/números y guiones entre segmentos, coherente con el comienzo visible y ejemplo. Los límites exactos y el patrón completo deben confirmarse con una copia sin elipsis.
3. **Payloads por bloque.** Solo se exige objeto JSON: el PDF no detalla el esquema completo de cada tipo. `code`/`language` en CODE aparecen en el ejemplo de p. 5. `text` en HEADING es una convención ya existente del editor y de la comprobación local de texto para revisión, no un campo confirmado expresamente por el PDF. Se conserva esa convención sin ampliar el contrato. Otros formatos de texto necesitan aclaración.
4. **Eliminar plantillas asociadas (p. 7).** El fallback global más reciente puede tener un target_type distinto del documento. No se inventa una conversión ni se cambia una publicación. Si hay BORRADOR/EN_REVISION asociados, devuelve 409 REASSIGNMENT_PENDING y revierte todo. Para plantillas sin esos documentos se aplica el fallback explícito; si no se proporciona o se elimina la predeterminada, se promueve la disponible más reciente y se conserva exactamente una predeterminada. PUBLICADO/ARCHIVADO no se reasignan y deben conservar su instantánea. Falta aclarar incompatibilidades y validación de metadatos al reasignar.
5. **Publicación directa.** El diagrama de p. 3 sugiere secuencia por revisión, pero p. 9 permite BORRADOR→PUBLICADO. Se conserva esa precondición del endpoint, sin publicar en esta etapa. override_review_warnings y relación entre estado editorial y fallo de notificación al compilador se resolverán al integrar el pipeline.
6. **Autorización.** El PDF enumera actores, pero no define protocolo de login, passwords ni permisos técnicos. Las sesiones de servidor, Argon2id, CSRF y ausencia de registro público son decisiones confirmadas en la instrucción de etapa 2. El servidor privado solo admite administradoras creadas por CLI. Ningún callback de agente está habilitado para hacerse pasar por ese actor con una cookie de administradora.
7. **Consulta de colección.** El PDF define GET individual de Document, pero no su colección. GET /api/v1/documents con cursor, limit, status y content_type es una extensión local de lectura para el listado del panel; no reemplaza recursos ni cambia contratos existentes.
8. **Idempotencia.** La consola debe enviar la clave en todas las mutaciones de estado (p. 11), aunque algunos endpoints no la repiten. Se exige en todas las mutaciones implementadas de `/api/v1`, con vigencia 24h, ámbito usuario+método+ruta, digest JSON canónico y respuesta persistida en la misma transacción. Repetición igual devuelve el resultado original; otra carga con la misma clave devuelve 409. Las rutas pendientes no cambian estado ni registran una operación exitosa. El panel conserva la clave tras un error de red.
9. **Recomendaciones de infraestructura.** Cursor opaco, límite 20 por defecto/100 máximo, cuerpo máximo de 256 KiB, errores con code/message, 404 para recursos no encontrados, 400 por clave ausente, límites de login y contraseña mínima de 12 son decisiones locales documentadas, no reglas inventadas atribuidas al PDF.

## Seguridad y persistencia implementadas

Cuenta creada únicamente mediante CLI interactiva, sin contraseña inicial. Argon2id para hashes. Las cookies contienen tokens aleatorios; solo su SHA-256 se almacena en SQLite. Sesiones y expiración se verifican en el servidor; logout elimina la sesión. El login rota la sesión y utiliza un token CSRF de preautenticación; los cambios con sesión requieren sincronizador CSRF y se comprueba Origin si está presente. No se habilita CORS.

Cookies HttpOnly/SameSite=Strict; Secure configurable en desarrollo y obligatorio junto con HTTPS en producción. La configuración restringe Host al origen indicado. Intentos fallidos limitados por usuario+IP durante 15 minutos. El panel, JS privado, esquema OpenAPI y documentación requieren sesión. Las rutas REST siempre exigen administradora; nunca se protege solo ocultando enlaces. Las respuestas privadas llevan no-store y noindex.

SQLite usa transacciones BEGIN IMMEDIATE, índice único parcial para la predeterminada y restricciones únicas de name/slug. Versión de esquema 1: solo CREATE IF NOT EXISTS; no hay migraciones destructivas ni importación automática del blog. No hay FK con borrado en cascada entre Template y documentos históricos: su instantánea debe sobrevivir (p. 3). Las relaciones activas se validan en la capa de reglas.

## Mejora del editor antes de la etapa 3

Se volvió a revisar el PDF completo, sus tablas (en particular pp. 2–5) y la documentación existente. La mención conceptual de párrafo en p. 2 no aporta su identificador ni su payload. En p. 5 el enumerador sigue siendo `HEADING, PA…`; las demás secciones no lo completan. Falta confirmar el valor exacto del enum, las claves del objeto de contenido, sus tipos y obligatoriedad. Tampoco aparece definido un campo de nivel de encabezado: no se añade `level` ni un selector de nivel. No se utiliza HEADING o CODE para almacenar párrafos.

La mejora es exclusivamente del panel; no cambia esquemas, rutas, persistencia, autorización ni validación de la API:

- DEV_BLOG aparece como «Artículo del blog» por defecto; se elige una plantilla compatible, preferentemente la predeterminada. LANDING_CV mantiene su valor y se presenta como página de presentación o currículum.
- Slug propuesto a partir del título, con normalización de acentos y separación por guiones. La edición manual detiene la propuesta automática; un botón permite regenerarla. Los slugs guardados no se cambian al editar el título.
- HEADING utiliza el campo de texto ya existente; CODE utiliza código y lenguaje del ejemplo. El panel construye los mismos objetos content_payload que antes.
- Los metadatos se generan desde metadata_contract. INT se representa con un campo numérico entero; los campos necesarios al publicar no se vuelven obligatorios en BORRADOR. reading_time se etiqueta como tiempo de lectura en minutos, una ayuda editorial local.
- Las opciones técnicas permanecen en detalles desplegables. La edición JSON es explícita, opcional y separada de los controles cotidianos. No ejecuta código ni estilos. Campos adicionales de payload/metadatos, valores heredados y style_config se conservan si no se modifican.
- Se mantienen las identidades de bloques guardados; después de guardar se recuperan los IDs asignados por el servidor. Ordenar actualiza order_index; quitar requiere confirmación y debe quedar al menos un bloque. Cambiar el tipo de un bloque con contenido requiere confirmación.
- La gestión de plantillas sigue en su pantalla separada y una misma plantilla se reutiliza en varios artículos.

La limitación de párrafos impide todavía redactar un artículo completo convencional únicamente con estos bloques. Resolverla requiere completar el contrato, no improvisar un bloque alternativo en la interfaz.

## Dependencias externas pendientes (pp. 1, 8–11)

- Agente experto: envío y callback autenticado, idempotencia 1h/24h y timeout 10s.
- Servidor de previsualización: WebSocket bidireccional, session_id UUIDv7, deltas, heartbeat de 30s, reconexión y representación externa sin persistencia visual local.
- Pipeline estático: evento de publicación o modificación editable, frozen_template, timeout 10s/202 y ejecución de Quarto fuera de la API.
- Analítica: pasamanos sin caché persistente, timeout de 15s/504; views_total, unique_visitors, avg_dwell_time_sec, bounce_rate_bp, conversion_rate_bp, ad_impressions y post_lifecycle_stage. El enum completo de ciclo y límites numéricos también aparecen truncados.

No hay credenciales ni servicios disponibles configurados. No se instalaron proxies ficticios ni se presentan resultados simulados como integraciones.

## Publicación y contenido existente

Se conservan `output-dir: docs`, site-url y recursos públicos. Backend, vistas privadas, SQLite, `.env`, pruebas, materiales y esta documentación están excluidos de los recursos de Quarto. `docs/.nojekyll` continúa generándose desde su archivo fuente.

No hay enlaces a `/admin` en navegación, portada o footer; tampoco deben aparecer en search.json ni sitemap.xml. El servidor CMS no sirve `docs/` ni las páginas públicas.

Quedan registrados los residuos previos `_site/` y `docs/_site/`; no se borran. Para verificar la etapa se utiliza `quarto render --no-clean`, conservando esos residuos. Su limpieza requiere una tarea posterior separada. No se importan artículos ni proyectos y no se ejecuta ningún despliegue.
