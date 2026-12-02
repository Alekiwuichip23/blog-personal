# Vista previa privada y biblioteca verificadas — 28 de octubre de 2026

## Diagnóstico comprobado

Se revisaron instrucciones locales (no hay AGENTS.md aplicable), git status, README, este resumen, documentación del contrato y los materiales disponibles. Se volvieron a consultar las páginas de CMS Core relativas a inmutabilidad, WebSocket y servicio separado. Se inspeccionaron panel, JS/CSS, autenticación/CSRF, medios, exportación y pruebas. Se conservaron los cambios locales existentes.

Al comenzar, el puerto 8000 ya reconocía originales, archivos del editor y `/admin/editor-status`: respondían con protección administrativa (401/303), no los 404 de la revisión anterior. Sí faltaban `CMS_PREVIEW_URL` y `CMS_PREVIEW_TOKEN`, y no había servicio en 8001. No era únicamente documentación pendiente: el servicio HTTP y el WebSocket existían, pero su ejecución/configuración local faltaba.

El cliente anterior enviaba cambios de bloques sin advertir claramente que eran cambios sin guardar, omitía portada/resumen y dejaba la representación anterior al fallar el servicio. No distinguía sesión vencida de desconexión, no ofrecía recuperación clara y el botón estaba dentro de un apartado plegado. La galería comprimía miniatura y acción en cada tarjeta, sin selección independiente ni vista ampliada.

## Correcciones

- Botón visible **Vista previa**. Abre un diálogo privado con Volver al editor y regreso de foco; no navega fuera del formulario ni descarta contenido.
- La interfaz muestra **la versión guardada**. Un documento nuevo o modificado muestra «Guarda el borrador para actualizar la vista previa» y retira cualquier vista anterior. Después de guardar, abrir/reintentar consulta el documento guardado y envía su lienzo ordenado por el WebSocket existente.
- El servicio separado representa título, resumen, portada y bloques: párrafos, encabezados, código textual, enlaces, listas, tablas e imágenes. La presentación guardada se incluye como extensión local del mensaje al servicio; no se modifica el endpoint contractual. Las secciones LANDING_CV sin fecha/portada también son compatibles. No hay acceso del servicio a SQLite, persistencia visual ni ejecución de Quarto en HTTP.
- Texto explícito: **«Vista previa del contenido. El diseño final puede variar.»** No se promete reproducir la plantilla pública Quarto. El artefacto real continúa dependiendo del trabajador externo y del servidor local de artefactos.
- Errores distintos para configuración ausente, servicio detenido/lento, token distinto, sesión vencida, documento ausente, conexión interrumpida y versión incompatible. Reintentar, Volver a iniciar sesión o guardar primero según corresponda. Se retira el iframe anterior al fallar; no se anuncia éxito al recibir solamente el handshake.
- Protocolo local de vista versión 2 y revisión del editor `2026-10-28-preview-3`: una API o un servicio anterior se detecta sin presentar una vista falsa. El contenido se sanea tanto en el servicio como al recibirlo en la API y en el cliente. Iframe sin permiso de scripts, CSP restrictiva e imágenes por rutas administrativas con sesión. Se preservan origen, CSRF, secuencias, heartbeat y reconexión.
- Biblioteca con cuadrícula adaptable, miniaturas uniformes centradas, nombre debajo, selección marcada, vista ampliada, Subir imagen, **Usar imagen seleccionada**, Cerrar y Cancelar visibles, desplazamiento interno y navegación con Tab/flechas/Inicio/Fin/Enter/Espacio. Cerrar/Escape devuelve el foco. Subir persiste el archivo; solo la confirmación aplica la referencia al documento. Cancelar o un fallo no sustituye la selección previa.
- Se resolvió una carrera adicional: una respuesta tardía del listado de imágenes podía borrar el mensaje de rechazo de una carga. Los mensajes de subida ya no se reemplazan por el estado del listado.

## Publicaciones y seguridad

Se aplicó la confirmación actual del profesor/usuaria: **DEV_BLOG publicado siempre es de consulta**, aunque una plantilla histórica tenga `allow_published_edit=true`. Se muestra «Este artículo ya está publicado y no admite cambios.» La API y el WebSocket lo bloquean sin cambiar `frozen_template`, estado ni historia. No se añadió copia como borrador. LANDING_CV conserva la edición que permita su plantilla; una prueba separada demuestra que sigue PUBLICADO al editar y conserva su plantilla congelada.

Abrir/reintentar/cerrar vista previa no publica, archiva, encola compilaciones ni modifica el documento. Las cargas mantienen su validación real, tamaño, nombres seguros, autenticación y CSRF. No se hacen públicos borradores ni imágenes privadas para mostrarlos.

## Ejecución local realizada

Se creó `.env` privado porque no existía, únicamente con la URL local de renderizado y un token aleatorio compartido. No se imprimió ni se incluyó en documentación/Git. No se sustituyeron valores anteriores ni fue necesaria una migración o copia de datos editoriales.

Se identificaron por ruta y comando los procesos del proyecto. Se reinició solo su API y se inició el servicio separado en 8001, ambos ocultos con registros en `var/`. El trabajador y el servidor de artefactos existentes no se detuvieron. Una comprobación inicial de identidad rechazó un reinicio adicional del servicio por un espacio al final del comando de Windows; no se detuvo ningún proceso en ese intento. Tras verificar comando y PID se reinició solo ese servicio para incorporar LANDING_CV sin presentación de artículo.

Comprobación sobre los procesos activos: API/login 200 con revisión `2026-10-28-preview-3`; POST real autorizado a `/render` 200, protocolo 2, incluida presentación vacía para LANDING_CV; el mismo servicio sin token responde 401. La comprobación fue sintética y sin persistencia, sin crear ni modificar artículos reales. **No queda un bloqueo de configuración o servicio para utilizar la vista previa local.** Si tienes una pestaña anterior abierta, guarda sus cambios y vuelve a abrir el editor.

## Archivos de esta revisión

`apps/backend/live_preview.py`, `apps/backend/preview_service.py`, `apps/backend/services.py`, `apps/backend/admin.py`, `apps/backend/admin_assets/admin.js`, `apps/backend/admin_assets/admin.css`, `apps/backend/admin_views/panel.html`, `tests/test_preview_repair.py` (nuevo), `tests/browser_smoke.py`, `tests/test_cms.py`, `tests/test_integration.py`, `tests/test_visual_media.py`, README y este resumen. `.env` y registros/PID en `var/` son privados e ignorados por Git. No se agregaron dependencias ni bibliotecas de edición.

## Pruebas y resultados

- Suite completa final, incluida la regresión LANDING_CV sin portada/fecha: **78 passed, 1 warning, 95.22 s**. La pasada previa de 77 pruebas también aprobó. La advertencia es la deprecación preexistente del cliente Starlette/httpx.
- Chrome con cuenta, SQLite y medios temporales, API y servicio real en puertos separados: creación/guardado, portada e imagen incorporada sin errores, orden/formato/tabla/código, documento y estado idénticos antes/después de previsualizar, cero compilaciones en esa operación, aviso al cambiar sin guardar, nueva versión después de guardar, vuelta sin pérdida ni pérdida de foco.
- Se detuvo/reinició realmente el servicio temporal: se mostró fallo sin iframe viejo y se recuperó con Reintentar. Se cerró el WebSocket y se comprobó reconexión. Configuración/token ausente, sesión vencida y acceso anónimo denegado también se verificaron. No se usó una respuesta simulada para afirmar disponibilidad del servicio.
- Biblioteca y vista previa a **1440, 375 y 320 px**, sin desbordamiento; capturas revisadas visualmente en `.quarto/cms-review/media-library-*` y `preview-*`. La pasada `--ui-only` comprobó además selección con flechas/Inicio y registro final de sesión vencida, sin repetir Quarto.
- El recorrido completo también publicó explícitamente un artículo temporal y verificó el Quarto local bajo raíz y `/blog-personal/`, filtros de categoría, consulta inmutable y preservación del original importado. Sin excepciones JavaScript en la comprobación final; los 401/422/503 provocados están identificados en las pruebas.

```powershell
.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider --basetemp=.quarto/preview-tests-final
.\.venv\Scripts\python.exe -X utf8 tests/browser_smoke.py
.\.venv\Scripts\python.exe -X utf8 tests/browser_smoke.py --ui-only
node --check apps/backend/admin_assets/admin.js
git diff --check
```

Usa un nombre nuevo para `--basetemp` al repetir; nunca una carpeta con contenido real.

## Comandos y guía

Los procesos ya están funcionando. README incluye cómo detener solo API/vista del proyecto si necesitas reiniciarlas, generación de configuración sin imprimir secretos y estos comandos exactos, cada uno en su terminal desde la raíz:

```powershell
# Terminal 1
.\.venv\Scripts\python.exe -m uvicorn apps.backend.main:app --host 127.0.0.1 --port 8000
```

```powershell
# Terminal 2
.\.venv\Scripts\python.exe -m uvicorn apps.backend.preview_service:app --host 127.0.0.1 --port 8001
```

```powershell
# Terminal 3, si no está iniciado
.\.venv\Scripts\python.exe -m apps.backend.worker
```

```powershell
# Terminal 4, si no está iniciado
.\.venv\Scripts\python.exe -m apps.backend.artifacts --port 8765
```

Entrar → Crear borrador → escribir → elegir imagen y descripción → Guardar → Vista previa → Volver al editor → Publicar con confirmación → esperar Compilado localmente → abrir `http://127.0.0.1:8765/blog/`. No inicies duplicados de los procesos actuales.

## Límites y pendientes

No se pretende mostrar el diseño público exacto ni ejecutar Quarto en la vista. Revisión experta, métricas externas, despliegue, cuotas/limpieza segura de medios y los hallazgos históricos de concurrencia continúan fuera de este alcance. No se añadieron proyectos ni otras funciones. No quedan pendientes funcionales conocidos en el recorrido de vista previa verificado.

Al cierre, `git status --short` contiene **20 entradas modificadas y 10 entradas sin seguimiento** (algunas son directorios). Conserva los cambios anteriores; esta revisión añade `tests/test_preview_repair.py` y modifica los archivos enumerados. Los otros archivos nuevos, medios, dependencias locales y materiales del profesor ya estaban presentes al comenzar. No hay cambios en `docs/`, `posts/`, `assets/` o `_quarto.yml` en el diff de esos directorios. `.env` y `var/preview-processes.json` permanecen ignorados. No se hicieron git add, commit, push, despliegues ni migraciones destructivas. Artículos, fechas, rutas originales y sitio remoto permanecen intactos.

---

# Corrección anterior del editor tras reproducción — 28 de octubre de 2026

Esta revisión sustituye las conclusiones de interfaz de la entrega anterior. Se reprodujeron los síntomas antes de modificar el editor; las pruebas anteriores no cubrían la combinación de un servidor antiguo con archivos nuevos.

## Causas comprobadas

| Problema observado | Evidencia y causa | Corrección |
|---|---|---|
| Error al abrir sin ejecutar una acción | El proceso Uvicorn activo en 127.0.0.1:8000 se inició sin `--reload`. Las consultas reales devolvieron 404 en `/api/v1/documents/{id}/original`, `/api/v1/media` (GET) y `/admin/assets/vendor/tinymce/tinymce.min.js`, mientras `/api/v1/images` devolvió el 401 administrativo esperado. El proceso conservaba las rutas antiguas; HTML y JS se leen del disco. Las respuestas tenían `Cache-Control: no-store`. | Comprobación autenticada de versión en `/admin/editor-status`, revisión del archivo JS cargado al iniciar y URL de script identificada por huella. Una mezcla de versiones explica que hay que reiniciar la API. No se atribuye a caché. |
| Mensaje genérico | La respuesta FastAPI 404 tiene `detail` textual, pero el cliente solo leía `detail.message`. El rechazo de inicialización producía «No se pudo completar la operación». No se encontraron mensajes flash ni parámetros de URL que reactivaran ese error. | Mensajes distintos para conexión, autorización y versión anterior; error de carga junto a Reintentar. |
| Publicado, pero campos aparentemente editables y contenido vacío | La llamada a original se hacía antes de deshabilitar el formulario. Su fallo interrumpía también el registro de eventos y las cargas posteriores. La reproducción temporal obtuvo exactamente `blocks=0`, `fieldsDisabled=false`, `coverOptions=1`, `categories=""` y el mensaje genérico. Evidencia: `.quarto/cms-review/diagnosis-skew.json` y captura homónima. | Formulario oculto y deshabilitado desde el HTML; solo se activa después de cargar los datos necesarios. Publicaciones bloqueadas usan Consultar artículo, contenido visual y detalles de lectura, sin controles visibles de escritura ni guardado. No se cambian estados ni permisos. |
| Añadir bloques no hacía nada | Los eventos estaban después de las solicitudes que fallaban. Además, la versión anterior reconstruía TinyMCE sin esperar su inicialización y solo desplazaba la pantalla, sin enfocar. | Inicialización esperada, guardas mientras se carga y foco en el nuevo editor o campo. Ordenar y quitar conservan IDs y contenido. Se reutiliza TinyMCE; no se añade otro editor. |
| Solo Sin portada, categorías vacías, biblioteca ausente | La interrupción ocurría antes de cargar presentación, medios y botones. En SQLite real consultado solo en lectura, los ocho artículos conservan portada y categorías. No era ausencia legítima de datos. | Carga esencial coordinada antes de activar escritura, portada independiente de la biblioteca y selección conservada ante errores. Subir imagen, Elegir de la biblioteca y Quitar portada separados. La consulta muestra la portada sin controles. |
| Categorías poco comprensibles | Antes se editaban como texto separado por comas, sin catálogo compartido ni deduplicación. | Catálogo tomado de las ocho fuentes Quarto; casillas múltiples. La misma normalización por espacios y mayúsculas se usa en formulario/API, persistencia y exportación. Los valores históricos desconocidos se conservan. |
| Desbordamiento móvil con portada | La nueva prueba con una portada real detectó 317 px de ancho desplazable frente a 305 px útiles en viewport de 320 px; el máximo fijo de 280 px excedía el interior de la tarjeta. | Portada limitada también al 100 % de su contenedor; se repite la comprobación a 1440/375/320. |
| Orden variable en la biblioteca al subir | Si la consulta inicial de biblioteca terminaba después de la subida, anteponía miniaturas antiguas y desplazaba la recién subida. | El listado se añade al final; la subida queda primera y se deduplica por ruta. Las pruebas identifican la imagen realmente subida, sin asumir posiciones. |

Categorías originales comprobadas: **Bases de datos** (bases-de-datos, consultas-sql), **Desarrollo web** (css-flexbox, estructura-web, javascript-dom), **Diseño de interfaces** (diseno-interfaces, formularios-accesibles), **Herramientas de desarrollo** (git-github). `blog/index.qmd` usa `categories: true`; no se sustituyen sus filtros nativos ni se cambian nombres.

La lectura de importados procesa las cercas Quarto de HTML como contenido saneado, conserva los ejemplos de código y las descripciones de imagen, y no muestra el enlace HTML original como código accidental. Su fuente no se convierte ni se guarda. La vista sigue siendo aproximada; el artefacto Quarto conserva la representación definitiva.

## Archivos corregidos

`apps/backend/admin.py`, `apps/backend/admin_views/panel.html`, `apps/backend/admin_assets/admin.js`, `apps/backend/admin_assets/admin.css`, `apps/backend/categories.py` (nuevo), `apps/backend/api.py`, `apps/backend/schemas.py`, `apps/backend/publishing.py`, `apps/backend/export_quarto.py`, `tests/browser_smoke.py`, `tests/test_visual_media.py`, README y este resumen. No se añaden dependencias de edición ni migraciones.

`GET /api/v1/categories` y `GET /admin/editor-status` son extensiones locales administrativas. No sustituyen rutas contractuales. El catálogo se lee de fuentes públicas existentes; no se editan los ocho originales.

## Pruebas de esta corrección

- Diagnóstico HTTP contra el proceso real existente, sin utilizar credenciales ni modificar artículos; consulta SQLite `mode=ro` de portadas y categorías. Reproducción de la mezcla de versiones en Chrome y base temporal antes de corregir: los seis síntomas coincidieron.
- Suite actualizada: **71 passed, 1 warning, 109.55 s**. Incluye categorías compartidas/deduplicadas, detección de archivos cambiados sin reiniciar, HTML inicialmente bloqueado, seguridad de medios, originales, permisos y compilación real. La advertencia es la deprecación previa de Starlette/httpx.
- Navegador con cuenta y base temporales: formato mediante comandos del editor existente, tabla, creación/enfoque de párrafo/encabezado/código, reordenación y eliminación, subida por selector, sustitución desde miniaturas, categorías, guardar y reapertura con contenido e IDs intactos.
- Fallos HTTP 503 inyectados exclusivamente en el servidor de pruebas: biblioteca conserva portada; presentación oculta el formulario y bloquea el guardado, sin mutaciones. Reintentar recupera los valores guardados. Aviso beforeunload confirmado con gesto de usuario de Chrome.
- Compilación/publicación exclusivamente de documentos temporales. Imágenes correctas bajo raíz y `/blog-personal/`. **Ejecución final de Chrome: código 0**, incluida publicación desde el botón, rechazo 422 de un archivo inválido conservando la portada, filtros nativos del blog (visible en Desarrollo web, excluido en Bases de datos), importado con fuente idéntica y consulta/escritura a 1440/375/320 px sin desbordamiento.
- Registro final `.quarto/cms-review/editor-network.json`: cero excepciones JavaScript; un 422 intencional por archivo inválido, dos 503 intencionales (biblioteca y presentación), y dos 404 de favicon del servidor de prueba, sin fallo de contenido ni medios. Las capturas `editor-*` y `reader-*` se inspeccionaron visualmente. La regresión `--diagnose-skew` terminó con código 0 y aviso de reinicio, sin formulario vacío escribible. Tras los últimos ajustes de interfaz, las seis pruebas específicas de backend que no requieren repetir Quarto también pasaron (una prueba de compilación deseleccionada, ya cubierta por la suite y el navegador).

Comandos:

```powershell
.\.venv\Scripts\python.exe -X utf8 tests/browser_smoke.py --diagnose-skew
.\.venv\Scripts\python.exe -X utf8 tests/browser_smoke.py
.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider --basetemp=.quarto/editor-repair-tests-1
node --check apps/backend/admin_assets/admin.js
git diff --check
```

El modo `--diagnose-skew` conserva ahora como regresión la respuesta segura a un servidor antiguo; el JSON de reproducción inicial conserva el fallo anterior. Pytest administra `--basetemp` como carpeta temporal: usa un nombre nuevo para repetir, nunca una carpeta con datos reales.

## Reinicio requerido y pendientes

El proceso encontrado en el puerto 8000 continúa siendo el iniciado antes de estos cambios. **Reinicia la API en su terminal con Ctrl+C** y vuelve a ejecutarla desde la raíz. Reinicia el trabajador si estaba abierto; el servidor de artefactos solo lee la última salida y no necesita reiniciarse por estos cambios. No es necesario importar ni migrar datos.

```powershell
# Terminal 1, después de detener la API anterior
.\.venv\Scripts\python.exe -m uvicorn apps.backend.main:app --host 127.0.0.1 --port 8000
# Terminal 2: trabajador (reinícialo si ya estaba abierto)
.\.venv\Scripts\python.exe -m apps.backend.worker
# Terminal 3: si no está iniciado el servidor de artefactos
.\.venv\Scripts\python.exe -m apps.backend.artifacts --port 8765
```

Luego entrar → Crear borrador → redactar → imagen y categorías → guardar → publicar → esperar Compilado localmente → `http://127.0.0.1:8765/blog/`. README contiene la guía y el comando opcional de desarrollo con `--reload --reload-dir backend`.

Pendientes de producción sin ampliar el alcance: despliegue autorizado, servicios reales de revisión/métricas, cuotas y limpieza segura de medios huérfanos y los hallazgos históricos de concurrencia. La consulta no pretende convertir todas las extensiones especiales de Quarto a un editor editable. No se modificaron datos publicados, fuentes originales, docs/, filtros públicos, ni se hicieron commit, push o despliegue.

---

# Entrega anterior de redacción visual y medios — 28 de octubre de 2026

Se implementaron cambios sobre el proyecto existente, conservando los cambios locales que ya estaban presentes. La auditoría del 22 de octubre que sigue más abajo es histórica: su afirmación «No se aplicaron correcciones» solo corresponde a aquella revisión.

## Resultado de esta implementación

- Navegación Artículos (DEV_BLOG), Mi presentación (LANDING_CV) y Plantillas; API permanece protegida, fuera del menú cotidiano. Estado de publicación es secundario y distingue compilación local de despliegue.
- Editor TinyMCE Community servido localmente: párrafos, negrita/cursiva, encabezados, listas, enlaces, tablas e imágenes; código en bloques textuales. Conserva bloques, IDs, orden y estilos. No hay controles JSON. Los datos existentes no visibles se conservan. Plantillas usa controles de campos enteros y obligatoriedad, conserva su estructura y explica la composición aún no soportada.
- Carga real JPEG/PNG/WebP al servidor, autenticación y CSRF, validación Pillow de formato/tamaño/dimensiones, nombres seguros sin sobrescritura, miniaturas, descripción y portada. Las cargas se almacenan junto a SQLite, fuera del sitio público. Quitar una imagen del documento no borra recursos compartidos.
- Extensión local RICH_TEXT con HTML saneado por nh3, conservando PARAGRAPH/HEADING/CODE previos. Extensiones de medios y lectura de originales documentadas en [academic_docs/internal/editor-visual.md](academic_docs/internal/editor-visual.md). No se atribuyen estos tipos ni endpoints al profesor.
- Lectura visual de importados en navegador con markdown-it y DOMPurify; no se guardan conversiones parciales. Los originales y las restricciones de publicación se conservan.
- Exportación de imágenes privadas solo cuando las utilizan publicaciones; rutas relativas válidas en raíz y bajo /blog-personal/. Evita repetir portada ya insertada en el contenido. Quarto permanece en el trabajador separado y sin ejecución de código.
- Se recupera el ID del borrador nuevo antes del segundo paso de guardado; si falla su presentación puede reintentarse sin crear otro documento.

## Archivos modificados en esta etapa

`apps/backend/admin.py`, `admin_views/panel.html`, `admin_assets/admin.js`, `admin_assets/admin.css`, `admin_assets/vendor/` (dependencias y licencias), `api.py`, `block_extensions.py`, `schemas.py`, `media.py` (nuevo), `rich_content.py` (nuevo), `main.py`, `publishing.py`, `export_quarto.py`, `worker.py`, `services.py`, `requirements.txt`, `tests/browser_smoke.py`, `tests/test_visual_media.py` (nuevo), `README.md`, `academic_docs/internal/editor-visual.md` (nuevo), notas de vigencia en `academic_docs/internal/editor-redaccion.md` e `academic_docs/internal/integracion-cms.md`, y este resumen. Los cambios previos de README, panel y navegador no fueron descartados. No se modificaron docs/, posts/, assets/ ni _quarto.yml.

## Comprobaciones reales

La suite existente pasó inicialmente con 64 pruebas. La suite ampliada pasó con 67 pruebas, incluida una compilación real de Quarto y comprobación de recursos privados excluidos. Tras añadir regresiones del servicio separado de vista y de contenido textual para revisión, el resultado final fue **69 passed, 1 warning, 95.38 s**. La advertencia es la deprecación preexistente del cliente Starlette/httpx, no un fallo de la aplicación.

Chrome comprobó carga mediante el selector real, persistencia de la imagen, reapertura del formato y tablas sin pérdida de IDs, código textual y ausencia de controles JSON. Verificó escritorio/móvil a 1440, 375 y 320 px sin desbordamiento. Abrió el artículo compilado bajo raíz y /blog-personal/, con tabla, negrita e imágenes sin errores. Las capturas están en `.quarto/cms-review/`. La lectura de importados se comprueba sobre SQLite temporal, nunca sobre los artículos de la administradora.

La ejecución final de `tests/browser_smoke.py` terminó con código 0: incluyó además la lectura de consultas-sql importado, tabla e imagen visibles, guardado bloqueado y copia original idéntica. `node --check`, `git diff --check` y `pip check` también finalizaron correctamente. Los fallos intermedios de las esperas del controlador Chrome se corrigieron y se repitió el recorrido completo; no eran pérdidas de datos de la aplicación.

Los primeros intentos de Quarto y Chrome dentro del aislamiento fallaron al iniciar procesos auxiliares; las pruebas reales se repitieron fuera de ese aislamiento. Otro intento de pytest encontró permisos incompatibles en el directorio temporal anterior; se utilizó un directorio nuevo bajo `.quarto/`. Una aserción de tabla se ajustó a los atributos que añade Quarto. No se presentan estos intentos fallidos como resultados aprobados.

Comandos utilizados:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider --basetemp=.quarto/visual-check-3
.\.venv\Scripts\python.exe -X utf8 tests/browser_smoke.py
node --check apps/backend/admin_assets/admin.js
```

No reutilices `--basetemp` con una carpeta de contenido real: pytest la administra como temporal. Usa otro nombre de carpeta en nuevas comprobaciones.

## Arranque y uso para la entrega

Instalar dependencias: `.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt`.

En terminales separadas, desde la raíz:

```powershell
.\.venv\Scripts\python.exe -m uvicorn apps.backend.main:app --host 127.0.0.1 --port 8000
.\.venv\Scripts\python.exe -m apps.backend.worker
.\.venv\Scripts\python.exe -m apps.backend.artifacts --port 8765
# Solo si se configura el servicio de vista y su token compartido:
.\.venv\Scripts\python.exe -m uvicorn apps.backend.preview_service:app --host 127.0.0.1 --port 8001
```

Entrar en `/admin/login`, abrir Artículos y Crear borrador. Redactar con la barra visual; Elegir imagen abre miniaturas y Subir imagen abre el selector. Tras subir, describir y elegir. La portada tiene su selector y la misma biblioteca. Guardar, reabrir y comprobar. Publicar utiliza la versión guardada; Estado de publicación muestra el trabajo. Con el trabajador activo, abrir `http://127.0.0.1:8765/posts/TU-SLUG/`. Compilar localmente no cambia GitHub Pages.

## Pendientes concretos

Entrega: confirmar las extensiones locales y diccionarios truncados con el profesor; revisar estructuras Quarto especiales mediante el artefacto definitivo; configurar el servicio de vista si se exige la vista externa en vivo. El agente y las métricas siguen sin simularse cuando no hay servicio configurado.

Producción: respaldo conjunto de SQLite y `var/media/`, cuotas y limpieza segura de imágenes huérfanas, licencia de distribución de TinyMCE GPL, HTTPS, servicios externos reales y despliegue autorizado. Siguen pendientes los hallazgos de concurrencia de la auditoría histórica ajenos a redacción/imágenes; no se certifica aquí su resolución.

No se ejecutaron migraciones sobre la base real, operaciones destructivas, git add, commit, push ni despliegues. No fue necesaria una migración de esquema. El importador mantiene su respaldo recuperable para futuras importaciones reales.

---

# Auditoría técnica histórica del blog Quarto y CMS

Fecha de revisión: 22 de octubre de 2026. Alcance: código y archivos locales actuales, contrato del profesor y verificaciones aisladas. **No se aplicaron correcciones.** Este es el único archivo de entrega creado. Los ensayos adicionales están en `.quarto/audit/`, fuera de la publicación y de Git.

## 1. Diagnóstico general

El proyecto tiene un blog estático funcional y un CMS local con operaciones reales. FastAPI, SQLite, autenticación, panel Jinja2, bloques, publicación editorial, importación y compilación externa existen en el código; no son solamente pantallas o rutas anunciadas. Las **64 pruebas actuales pasaron** durante esta auditoría. También se ejecutaron dos compilaciones reales de Quarto y pruebas actuales de navegador.

El proyecto todavía no satisface el objetivo integrado completo: hay defectos reproducibles de concurrencia, recuperación del guardado y eliminación de borradores; la reasignación contractual de plantillas está bloqueada; no existe despliegue del artefacto CMS a GitHub Pages; revisión y analítica reales no están configuradas. Las pruebas aprobadas no cubren todos estos escenarios.

### Estado comprobado

- Fuentes públicas: `index.qmd`, `blog/index.qmd`, ocho artículos en `posts/`, tres proyectos y su listado en `proyectos/`. Se conservan contacto en singular, carrera correcta, paleta, imágenes y logotipo sin nombre adicional en la barra. No se encontraron las notas/categorías de demostración ni avisos de fotografía pendiente en esas fuentes.
- `_quarto.yml` configura **`output-dir: docs`**, el sitio `https://Alekiwuichip23.github.io/blog-personal/`, búsqueda y listados nativos. `docs/.nojekyll` existe. `_site/` es una salida anterior; no es el destino configurado actualmente.
- Backend modular en `apps/backend/`; panel en `apps/backend/admin_views/` y `apps/backend/admin_assets/`; presentación pública EJS en `templates/`. Las entidades Template del CMS son registros SQLite, no archivos EJS.
- Base habitual consultada **solo en lectura**: ocho correspondencias de importación, dos vinculaciones LANDING_CV, diez documentos PUBLICADO, dos BORRADOR y uno ARCHIVADO; cuatro trabajos SUCCEEDED. Los registros adicionales concuerdan con las demostraciones previas documentadas, pero no se modificaron ni se repitió esa demostración. `PRAGMA quick_check` devolvió `ok`; los ocho hashes importados coinciden con sus fuentes actuales.
- La configuración efectiva de esta sesión no tiene completas las credenciales/configuración de agente, previsualización o métricas. No se imprimieron sus valores. La existencia del adaptador no significa disponibilidad del servicio.
- Entorno comprobado: Python 3.14.7, Quarto 1.10.18 y dependencias instaladas sin incompatibilidades detectadas por `pip check`.

### Qué significa terminar

Se podrá considerar completo el alcance acordado cuando: los flujos de redacción, estados y publicación cumplan las reglas confirmadas; los defectos de integridad tengan regresiones automatizadas; las ambigüedades tengan una decisión explícita; las integraciones exigidas se prueben contra sus servicios acordados; y una publicación autorizada pueda generar y desplegar un artefacto identificable, conservando el anterior ante fallos. Debe verificarse además que borradores y archivos privados nunca se publiquen y que las ocho rutas existentes continúen funcionando. No se asigna un porcentaje de avance.

## 2. Arquitectura encontrada

| Componente | Responsabilidad real | Entradas y salidas | Dependencias |
|---|---|---|---|
| Quarto público | Generar inicio, blog, proyectos, búsqueda y categorías | `.qmd`, YAML, SCSS, EJS e imágenes → HTML estático | Quarto; archivos públicos |
| `apps/backend/main.py`, `api.py` | Componer aplicación, proteger REST y exponer operaciones | HTTP administrativo → DTO/errores | FastAPI, esquemas, reglas y autenticación |
| `apps/backend/auth.py`, `admin.py` | Sesiones, login/logout y entrega del panel privado | Formularios/cookie/CSRF → sesión y vistas | Argon2id, SQLite, Jinja2 |
| `apps/backend/services.py`, `schemas.py` | Reglas de plantillas, documentos y estados | Datos validados → transacciones y eventos persistidos | Pydantic, `db.py` |
| `apps/backend/db.py` | Persistencia e inicialización aditiva | SQL transaccional → SQLite | Archivo privado duradero |
| Panel Jinja2 + JS | Editor, estados, revisión, trabajos y métricas | Controles comprensibles → REST y WebSocket | Misma API y sus permisos; no escribe SQL |
| `import_content.py` | Simulación, backup y migración histórica | Fuentes originales → correspondencias y originales preservados | SQLite y fuentes confiables |
| `publishing.py`, `export_quarto.py` | Instantánea autorizada y exportación aislada | Publicaciones → proyecto Quarto privado | Recursos públicos permitidos |
| `worker.py` | Consumir cola y ejecutar Quarto fuera de HTTP | Trabajo persistido → artefacto, log y manifest | SQLite, Quarto; proceso separado |
| `artifacts.py` | Servir último artefacto correcto local | HTTP loopback → archivos del artefacto | SQLite y directorio del artefacto |
| `integration_worker.py`, `integrations.py` | Outbox de revisión, callback y pasamanos analítico | HTTP técnico → dictamen o métricas validadas | Servicios vecinos configurables |
| `live_preview.py`, `preview_service.py` | Canal privado y representación de bloques | WebSocket → HTTP técnico → HTML limitado | Servicio separado, sin persistencia visual |

Es un backend modular con procesos auxiliares, no una arquitectura de microservicios obligatoria. El visitante consulta HTML estático sin API ni login. La administradora utiliza `/admin/login`; el panel consume REST/WS. El trabajador local consume SQLite y una instantánea; no utiliza una identidad REST técnica propia. El revisor responde con un Bearer técnico distinto de la sesión administrativa. El servicio local de vista recibe otro token. Las métricas se consultan al proveedor, no se calculan ni se guardan en el CMS.

Flujo encontrado:

1. Editor → creación/edición REST del documento → guardado separado de su presentación pública.
2. Publicar → validación, congelación de plantilla y estado PUBLICADO → trabajo QUEUED en la misma transacción.
3. Trabajador independiente → exportación → `quarto render --no-execute` → SUCCEEDED o FAILED.
4. Servidor local → último artefacto SUCCEEDED. **No hay paso implementado hacia GitHub Pages**; el despliegue sigue siendo NOT_REQUESTED.

Guardar un borrador, publicar editorialmente, compilar y desplegar son eventos distintos. El panel y los DTO los distinguen. La API no ejecuta Quarto en una solicitud.

### Archivos y materiales inspeccionados

Se revisaron `README.md`, `.env.example`, `.gitignore`, `_quarto.yml`, fuentes de inicio/blog/artículos/proyectos, `styles.scss`, los dos EJS y scripts de categorías; módulos de backend, esquemas, autenticación, vistas/JS/CSS privados; pruebas y documentación `academic_docs/internal/contrato-cms.md`, `academic_docs/internal/integracion-cms.md` e `academic_docs/internal/editor-redaccion.md`. Se inspeccionaron también salidas existentes y exclusiones. No se encontró AGENTS.md en el proyecto ni en su cadena de directorios superiores, ni un directorio `.github/` con workflows.

Materiales disponibles y revisados:

- `academic_docs/materiales-profesor/Especificacion_API_CMS_Core_v1.pdf`: 11 páginas, referencia normativa. Entidades/invariantes pp. 1–3; diccionario pp. 4–6; endpoints pp. 6–10; obligaciones de vecinos pp. 10–11.
- `fastapi_material (1).pdf`: 7 páginas, guía de entorno/ASGI, parámetros, Pydantic, respuestas y OpenAPI. No impone el dominio de estudiantes a este CMS.
- `API_REST_INFORMACION.pdf`: 6 páginas, revisión visual porque no ofrece texto extraíble. Recursos, semántica HTTP, idempotencia y compromisos de REST.
- `GRAPHQL_INFORMACION.pdf`: 5 páginas, revisión visual por la misma razón. Es comparativo; no exige implementar GraphQL.

Las elipsis del diccionario CMS son visibles en el PDF, comprobadas de nuevo en p. 5. No se recuperó de los otros materiales un catálogo completo que las resuelva. `contrato-cms.md` es histórico y remite expresamente a `integracion-cms.md`; sus antiguas operaciones pendientes no describen por sí solas el estado actual.

## 3. Matriz de requisitos

Estados: **completo verificado**, **parcial**, **ausente**, **no verificable**. «Completo verificado» se limita a la regla y entorno indicados; no certifica producción ni el diccionario truncado completo. Simbología del contrato: `!` obligatorio, `?` opcional, `#` generado/solo lectura, `@` inmutable.

| Requisito | Fuente | Evidencia | Estado | Pendiente |
|---|---|---|---|---|
| Blog público sin login; diseño y contenido existente | Instrucciones del blog | Fuentes, dos renders y navegador público | completo verificado | Sitio remoto no accesible desde la herramienta de consulta |
| Ocho artículos, tres proyectos, fechas, imágenes y rutas | Instrucciones del blog | Fuentes, importaciones y artefacto aislado | completo verificado | Mantener regresiones al integrar despliegue |
| Listado por fecha, categorías/contadores y recientes nativos | Instrucciones del blog | `blog/index.qmd:6`, `index.qmd:7`, EJS y navegador | completo verificado | Añadir regresiones de teclado más amplias |
| Login privado, sin acceso público de administración | Decisiones confirmadas | `admin.py:34`, `auth.py:89`, pruebas y HTML generado | completo verificado | Alojamiento HTTPS posterior |
| Sesiones, rol, Argon2id, logout, expiración, CSRF | Decisiones de autenticación | `auth.py:13`, `34`, `76`, `81`, suite de autenticación | completo verificado | Prueba de seguridad de infraestructura real |
| Template: UUIDv7 `!#`, target_type/allow_published_edit `!@`, created_at `!#@` | CMS pp. 2, 4 | `schemas.py:24`, `services.py:91`, `100` | completo verificado | Catálogos truncados se evalúan aparte |
| Al menos una plantilla y exactamente una predeterminada | CMS pp. 2–3 | `db.py:52`, índice parcial; pruebas CMS | completo verificado | Mantener atomicidad al completar reasignación |
| CRUD/listado de plantillas, tipos y respuestas visibles | CMS pp. 6–7 | `api.py:21`, reglas y pruebas | parcial | DELETE asociado no cumple reasignación, A05 |
| Reasignación híbrida al eliminar plantilla | CMS p. 7 | `services.py:113`, rechazo REASSIGNMENT_PENDING | parcial | Resolver caso compatible y política entre tipos |
| Document: IDs generados, content_type inmutable, bloques ordenados | CMS pp. 3–5 | `schemas.py`, `services.py:139`, pruebas de IDs/orden | completo verificado | No representa todos los tipos del diccionario truncado |
| Crear BORRADOR y consultar/editar | CMS pp. 7–8 | `api.py:44`, `55`, `60`; suite y navegador | parcial | Guardado compuesto y concurrencia, A02/A03 |
| Publicación solo por operación específica; desde BORRADOR o EN_REVISION | CMS pp. 3, 9 | `services.py:206`, pruebas de publicación/callback | completo verificado | No equivale a despliegue |
| Validar metadatos al publicar/editar publicado | CMS pp. 3, 8–9 | `services.py:245`, pruebas de obligatorios/tipos | parcial | Solo INT confirmado; otros tipos no verificables |
| Congelar layout, contrato y permiso; respetar edición publicada | CMS pp. 3, 8–9 | `services.py:161`, `206`; frozen_template y pruebas | parcial | Datos congelados correctos; layout no es un motor de presentación, A10 |
| ARCHIVADO terminal y prohibición de borrar historia | CMS pp. 3, 9–10 | `services.py:189`, `196`, pruebas | completo verificado | Excepción visual de vinculaciones de inicio explicada debajo |
| Borrado físico de borradores sin romper reutilización | CMS p. 10 + integridad local | Borrado 204 y reproducción posterior con perfil 409 | parcial | Dependencias huérfanas, A04 |
| Idempotencia persistente, conflicto y vencimiento | CMS pp. 6, 7, 9, 11 | `services.py:46`; pruebas TTL/replay/conflicto | completo verificado | No sustituye control de versiones ni recuperación del formulario |
| Revisión, callback autenticado, observaciones y edición EN_REVISION→BORRADOR | CMS pp. 8–9 | `services.py:221`, `235`, `integrations.py:21`; tests HTTP/WS | parcial | Agente experto real pendiente; recuperación SENT, A09 |
| WebSocket protegido, orden, heartbeat y reconexión | CMS pp. 8, 10–11 | `live_preview.py:19`, JS y pruebas de loopback | parcial | Vista no dividida lateralmente; no hay prueba prolongada de reconexión real |
| Servicio de vista separado, sin persistencia | CMS pp. 10–11 | `preview_service.py:22` y loopback real | completo verificado | Es representación local de bloques, no Quarto exacto |
| Métricas externas, estados, filtros, validación y no persistencia | CMS pp. 10–11 | `integrations.py:65`, mocks y estados 409/503/504 | parcial | Proveedor real y catálogo analítico completo pendientes |
| Límites temporales absolutos de vecinos | CMS pp. 6–11 | Timeouts HTTPX 10/15 s; Quarto asíncrono 180 s | parcial | No se probó proveedor lento por goteo; timeout por operación de red no garantiza plazo total |
| Compilación fuera de FastAPI, cola y respuestas 202 | CMS pp. 8–9, 11 | `worker.py:16`, SQLite y dos renders reales | completo verificado | Seguridad de intentos concurrentes, A01, evaluada aparte |
| Reintentos y conservar último artefacto correcto | Requisitos de integración CMS | Prueba secuencial aprobada; carrera reproducida | parcial | A01 y procedencia de recursos A08 |
| Importación conservadora, repetible y respaldada | Requisitos de integración CMS | `import_content.py:20`, `67`, `104`; pruebas y hashes | parcial | Conflicto de plantilla no detectado, A06; importados no son completamente editables |
| Inicio y biografía mediante LANDING_CV | CMS tipos visibles + instrucción de integración | `import_home:126`, exportación aislada de cambio escapado | parcial | Solo dos textos; archivar conserva reserva estática original |
| Proyectos administrados desde CMS | Contexto de portafolio; tipo no confirmado | Fuentes Quarto actuales, sin PROJECT inventado | no verificable | Necesita definición de alcance/tipo antes de importarlos |
| Redacción sin JSON obligatorio, plantilla compatible, autora propuesta | Última mejora del editor | `panel.html`, `admin.js`, navegador actual | completo verificado | Recuperación ante fallo parcial se evalúa como A02 |
| Protección de privados y contenido editorial no ejecutable | Restricciones de integración | Allowlist, escape, `--no-execute`, pruebas y artefactos | completo verificado | Validación específica del futuro despliegue |
| Actualizar GitHub Pages desde artefactos CMS | Objetivo final de integración | NOT_REQUESTED, ausencia de adaptador/workflow | ausente | Diseño e implementación de promoción/despliegue autorizado |
| Configuración efectiva de Pages en GitHub y disponibilidad remota | Producción | URL YAML conocida; herramienta web no pudo abrir el sitio | no verificable | Comprobar configuración del repositorio y URL desde un entorno con acceso |

### Contrato: decisiones y límites comprobados

`PARAGRAPH` con `content_payload: {text: string}` es la **extensión local provisional autorizada por la usuaria**, aislada en `apps/backend/block_extensions.py:1`, referenciada por esquemas/OpenAPI y documentada en `academic_docs/internal/integracion-cms.md:11`. Rechaza claves extra y valores no textuales, normaliza saltos y escapa HTML al exportar. No se atribuye al profesor. HEADING.text también es una convención local previa; CODE.code/language sí aparece en el ejemplo de p. 5. No hay selector de nivel inventado.

INT es el único expected_type completo habilitado. Los catálogos de bloques, límites y ciclo analítico permanecen incompletos; no corresponde calificar su cobertura total como terminada. Los campos locales de presentación —autoría, fecha, resumen, imagen, alt y categorías— están separados del metadata_contract, documentados como extensión. Listados de documentos, trabajos, reintentos y presentación también son extensiones locales, sin `/api/v1/articulos` paralelo ni GraphQL.

Los catorce endpoints normativos aparecen y tienen lógica real. Las integraciones no configuradas responden 503 donde procede; no fabrican éxito. La principal excepción funcional de contrato comprobada es la reasignación de plantillas, que retorna 409 incluso cuando el reemplazo es del mismo tipo. Los actores técnicos de lectura mencionados en pp. 6 y 8 no tienen credenciales REST independientes: el trabajador utiliza acceso local a persistencia y la vista recibe los datos desde la API. Es una adaptación local que debe acordarse si los vecinos deben consumir directamente esos GET.

## 4. Hallazgos priorizados

No se comprobó acceso indebido ni exposición de secretos. A03 se clasifica Crítica por pérdida reproducible de cambios aceptados, conforme a la definición solicitada; requiere dos ediciones de una misma revisión. Los demás niveles reflejan el escenario y su alternativa, no una explotación remota demostrada.

| ID | Prioridad | Archivo y ubicación | Problema comprobado | Impacto | Corrección recomendada | Cómo comprobarla |
|---|---|---|---|---|---|---|
| A01 | Alta | `apps/backend/worker.py:19`, `43`, `48` | El fin de un intento solo comprueba RUNNING, no su identidad/lease; el error actualiza por ID sin esa condición. Reproducción: vencer lease del intento 1, reintentar y arrancar 2; termina 1 y después 2. Queda SUCCEEDED con attempts=2 pero artefacto del intento 1. | Un trabajador obsoleto puede confirmar o invalidar el resultado de otro; no se garantiza el último resultado correcto en interrupciones. | Cercar cada reclamación con identificador de intento; comparar propietario/intento al renovar y finalizar; comprobar filas afectadas. | Barreras entre dos trabajadores: el antiguo nunca puede cambiar estado/artefacto del nuevo, tanto en éxito como error. |
| A02 | Alta | `apps/backend/admin_assets/admin.js:435`, `437`, `441`; `api()` en `:26` | Crear documento y guardar presentación son dos transacciones. Si falla la segunda, permanece `/new`, sin adoptar el ID creado. Reintentar crea otra solicitud y obtiene slug duplicado. Confirmado en Chrome con un único 503 simulado. | Flujo principal de guardado atascado; cuerpo guardado, resumen/portada/categorías pendientes sin recuperación clara. | Conservar ID y estado del primer paso y reintentar únicamente el pendiente; informar qué se guardó. Alternativamente, comando de aplicación atómico compatible con los contratos existentes. | Fallar solo PUT presentation; reintentar desde la misma pantalla; un único documento y presentación completa, sin perder campos. |
| A03 | Crítica | `apps/backend/services.py:161`, `180`; `apps/backend/admin_assets/admin.js:432` | No hay comparación de revisión antes de sustituir título/metadatos/bloques completos. Dos pestañas parten del mismo documento; A guarda texto nuevo, B guarda su copia anterior al cambiar título: ambas reciben 200 y reaparece el texto anterior. | Pérdida de redacción aceptada sin historial por documento; afecta incluso a una sola administradora con dos pestañas. | Control optimista con revisión/ETag o mecanismo equivalente acordado; conflicto visible y recuperación del texto local. No confundirlo con Idempotency-Key. | Dos clientes leen misma revisión: segundo guardado obsoleto debe rechazarse o conciliarse explícitamente, preservando ambos textos. |
| A04 | Alta | `apps/backend/services.py:189`; `apps/backend/db.py:56`; `apps/backend/publishing.py:32` | DELETE borra solo documents. presentations permanece con path UNIQUE. Tras borrar y recrear el mismo slug, crear devuelve 201 pero guardar presentación devuelve 409 DUPLICATE. review_tasks tampoco se limpian/inutilizan ahí. | Una ruta de un borrador eliminado queda bloqueada; el mensaje atribuye el problema al slug aunque el nuevo documento ya existe. | Retirar dependencias de borradores en la misma transacción e invalidar tareas; conservar la historia de publicaciones y política de idempotencia. | Crear con presentación → eliminar → recrear slug → guardar/publicar. Sin huérfanos ni callback aplicable al borrado. |
| A05 | Alta | `apps/backend/services.py:113`, `123`; CMS p. 7 | Cualquier BORRADOR/EN_REVISION asociado provoca REASSIGNMENT_PENDING. No hay reasignación híbrida ni siquiera con fallback compatible explícito. Es una limitación documentada, no una operación completa. | Incumplimiento del DELETE contractual y gestión de plantillas bloqueada para casos válidos. | Implementar primero el caso compatible atómico; acordar incompatibles y metadatos antes de permitir conversiones. | Borradores/revisiones compatibles reasignados con conteo correcto y una predeterminada; publicaciones conservan frozen_template; incompatibles no se alteran silenciosamente. |
| A06 | Media | `apps/backend/import_content.py:97`, `104`; `apps/backend/export_quarto.py:90` | migration_template reutiliza por nombre sin verificar tipo, contrato o permiso. Con plantilla preexistente del nombre reservado y allow_published_edit=true, simulación informa cero conflictos, se importan ocho publicaciones y exportar falla por fuente original editable. | Una colisión puede comprometer la migración completa; aquí se reprodujo solo en SQLite desechable, no ocurre en las ocho importaciones actuales comprobadas. | Validar identidad/propósito y propiedades de plantilla antes de simular/aplicar; no aceptar coincidencia nominal como garantía. | Colisiones de nombre con diferentes propiedades detectadas antes de escribir; importación entera continúa o se cancela sin publicaciones inválidas. |
| A07 | Media | `apps/backend/publishing.py:24`, `32`, `39`; `apps/backend/services.py:180` | Guardada la presentación, cambiar slug de un borrador no cambia su path. Se obtuvo slug audit-new-slug con ruta posts/audit-old-slug/index.qmd. | La dirección editable y la ruta realmente exportada divergen sin explicación. | Definir política: sincronizar mientras es borrador y comprobar colisiones, o mostrar claramente una ruta estable distinta. No cambiar rutas ya publicadas sin decisión. | Cambiar slug antes de publicar y comprobar dirección visible, instantánea y enlace generado según política acordada. |
| A08 | Media | `apps/backend/publishing.py:48`; `apps/backend/export_quarto.py:53`, `59`, `68`; `apps/backend/worker.py:41` | La instantánea fija contenido/perfiles/originales pero no SCSS, EJS, assets, configuración ni fuentes no gestionadas. Dos exportaciones con la misma instantánea y CSS distinto en un árbol temporal producen distintas fuentes. | Reintentar no reproduce necesariamente el mismo sitio; manifest identifica salida, no todos los insumos. Puede variar diseño pese a layout congelado. | Fijar o registrar versión/hashes de recursos confiables y configuración; verificarla en reintentos. | Mismo trabajo e insumos fijados produce fuentes equivalentes; un cambio externo se detecta o exige otra instantánea. |
| A09 | Media | `apps/backend/integration_worker.py:24`; `apps/backend/api.py:145`; JS `:374` | Tras HTTP 202, revisión queda SENT. No existe vencimiento/conciliación para callback ausente y retry solo admite FAILED. Reproducido: SENT y retry 409 sin dictamen. | Puede esperarse indefinidamente. Alternativa actual: editar para volver a BORRADOR y solicitar de nuevo. | Definir plazo de callback, estado visible y reconciliación/reenvío idempotente con el vecino; no inventar reportes. | Vecino acepta pero no responde: recuperar de forma controlada; callback tardío/duplicado no altera otra revisión. |
| A10 | Media | `apps/backend/export_quarto.py:24`, `75`; `apps/backend/preview_service.py:15`; `apps/backend/admin_views/panel.html:64` | La plantilla congelada se almacena, pero el exportador usa una presentación única, sin interpretar layout_structure/style_config. La vista local renderiza solo bloques e ignora metadatos; el editor la coloca debajo, no en columnas de edición/vista. | Gestión de plantillas y vista dividida tienen alcance menor que el objetivo general; no hay motor de diseño CMS ni réplica Quarto. Está explicado parcialmente en documentación. | Acordar qué partes del layout contractual son representables; aplicar solo un esquema seguro confirmado. Mejorar vista lateral adaptable sin quitar aclaración «no es Quarto». | Dos layouts confirmados producen el efecto acordado o la UI explica la limitación; cambios de metadatos relevantes y vista lateral/móvil comprobados. |
| A11 | Baja | `apps/backend/services.py:69`; `apps/backend/db.py:30`; módulos Python compactos y `requirements-dev.txt:2` | Listado carga todos los registros tras cursor antes de limitar; BEGIN IMMEDIATE también en lecturas; abundan instrucciones comprimidas; HTTPX está repetido en dependencias dev. | Mantenimiento y concurrencia de lectura menos claros; escala limitada, sin fallo de volumen demostrado para este blog. | Separar lecturas de escrituras cuando haga falta, filtrar/limitar SQL y expandir código de reglas críticas. Eliminar duplicación al tocar dependencias por una tarea autorizada. | Medir antes/después con un volumen acordado y transacciones concurrentes; misma semántica y suite aprobada. |
| A12 | Baja | `_site/`, `docs/_site/`; `README.md` | Residuos de salidas previas: `_site/` tiene diez HTML y solo tres artículos; `docs/_site/` contiene un HTML adicional. No son la fuente actual ni aparecen en búsqueda/sitemap actual. | Confusión al revisar pestañas del IDE y posibilidad de servir una página anterior desde un directorio publicado. | Limpiar en una tarea autorizada y desplegar solamente artefactos limpios identificados. | El destino contiene únicamente la salida esperada; no se navega a copias históricas por accidente. |

### Límites que no deben presentarse como defectos ocultos

Los ocho artículos migrados conservan `imports.original` como autoridad íntegra e inmutable, porque tablas, listas, enlaces y HTML no tienen representación editable contractual completa. Los bloques indexados no son una conversión sin pérdida para editar. El panel lo advierte; no hay autorización para transformarlos silenciosamente. Los proyectos permanecen en Quarto por ausencia de tipo confirmado.

Archivar un artículo lo retira de la instantánea y de la salida nueva. Archivar una vinculación `@home/about` excluye el documento CMS, **pero vuelve a mostrarse el texto estático original** del inicio: se comprobó exportando en temporal. Está documentado como reserva deliberada en `academic_docs/internal/integracion-cms.md`, pero debe acordarse si cumple el significado de archivar para esos dos textos.

## 5. Estructura y normas de programación

**Conservar:** FastAPI + Jinja2 + SQLite es proporcionado al proyecto. Las rutas, validación, reglas, autenticación, persistencia y procesos externos están separados. Las mutaciones y su respuesta idempotente se guardan en una transacción. No hay registro público, dependencia obligatoria de un framework SPA ni GraphQL impuesto. Las tres clases de plantillas están bien diferenciadas.

**KISS/YAGNI:** no se justifica imponer Docker, MySQL, colas distribuidas ni arquitectura hexagonal para corregir estos defectos. SQLite con volumen duradero y un número controlado de procesos puede seguir siendo válido. Antes de escalar se deben resolver los intentos concurrentes y el guardado compuesto.

**DRY:** el panel utiliza las mismas operaciones/reglas REST; los botones y validaciones comparten helpers. La coordinación documento/presentación debe tener una recuperación común, evitando replicar reglas en vistas. Conviene reducir la duplicación de referencias normativas históricas mediante enlaces claros, manteniendo el registro útil.

**SOLID donde aporta:** `CMS` concentra las reglas centrales, pero no exige una división masiva. Extraer gradualmente políticas de transición, reclamación de trabajos y migración facilitaría probar sus invariantes. Separar lectura/escritura en persistencia y distinguir fallos de unicidad evitaría el 409 genérico de A04. Los adaptadores externos y el renderer inyectable ya permiten pruebas aisladas.

La prioridad de formato es legibilidad de `worker.py`, `import_content.py`, `export_quarto.py` y transiciones; expandir sentencias compactas al corregirlas permite revisar atomicidad y condiciones. No se detectó una necesidad de reorganizar todo `main.py`, que tiene 70 líneas. No se hizo un análisis de código muerto exhaustivo ni una medición de complejidad con herramientas adicionales.

## 6. Verificaciones ejecutadas y límites

Todas las mutaciones de ensayo usaron SQLite/cuentas temporales. No se ejecutó `apps.backend.demo` contra la base habitual, ni importación, publicación, archivado o borrado de contenido real.

| Comando o comprobación actual | Resultado |
|---|---|
| `git status --short`, `git diff --stat`, revisión de instrucciones y archivos | Estado inicial registrado; cambios previos preservados |
| `.\.venv\Scripts\python.exe -m pytest -q` | **64 passed, 1 warning, 52.80 s**. Advertencia de deprecación Starlette/httpx del cliente de pruebas |
| `.\.venv\Scripts\python.exe -m pip check` | `No broken requirements found` |
| `node --check apps/backend/admin_assets/admin.js` y `node --check assets/blog-filters.js` | Ambos terminan con código 0 |
| `ast.parse` sobre `apps/backend/**/*.py` y `tests/**/*.py` | 31 archivos Python sintácticamente válidos, sin generar código compilado de entrega |
| `quarto --version` | 1.10.18 |
| `.\.venv\Scripts\python.exe tests/browser_smoke.py` | Chrome sin ventana: redacción, tipos, varios párrafos/encabezado/código, metadatos, orden, reapertura, conservación de autora/plantilla heredadas, rechazo de inválidos, publicación/archivado de prueba, bloqueos, trabajos y logout. 1440/375/320 px sin desbordamiento |
| `.\.venv\Scripts\python.exe .quarto/audit/probes.py` | Reprodujo A01, A03, A04, A06 y A07 con datos desechables. Un token inválido de login fue rechazado con 403; no se considera un fallo |
| `.\.venv\Scripts\python.exe .quarto/audit/browser_partial.py` | Chrome y un fallo 503 inducido solo en el cliente: confirmó A02 sin modificar el JS fuente |
| `.\.venv\Scripts\python.exe .quarto/audit/render_check.py` | Dos trabajos mediante `worker.run_once` y **dos `quarto render --no-execute` reales con código 0**; fuentes/salidas en `.quarto/audit/render-1792718986279634900/`, nunca en `docs/` |
| Primer render aislado | Ocho artículos originales, fuentes exportadas idénticas byte a byte; sin fixture BORRADOR/ARCHIVADO en búsqueda/sitemap; sin archivos privados; `.nojekyll` presente |
| Segundo render aislado | Ocho originales más un artículo nuevo de prueba. Imagen resultante `../../assets/images/mundo.jpg` y regreso `../../blog/index.html`: Quarto normaliza correctamente esas rutas |
| `.\.venv\Scripts\python.exe .quarto/audit/browser_public.py` | Copia temporal del primer artefacto: inicio, blog y artículo a 1440/375/320 px; imágenes cargadas, ocho tarjetas, filtro Herramientas→una y Todas→ocho; sin desbordamiento ni enlaces administrativos |
| Revisión visual de capturas actuales | Editor de escritorio/móvil, inicio móvil y blog de escritorio: estructura clara, paleta conservada y controles sin recortes apreciables. No se infirió solo del CSS |
| Recorrido HTML de referencias locales del segundo artefacto | **717 referencias locales**, ninguna ruta de archivo ausente. No comprueba destinos externos ni todos los fragmentos de anclas |
| Ensayos adicionales mediante Python en terminal | Misma instantánea/CSS distinto (A08); agente acepta sin callback → SENT y retry 409 (A09); edición de biografía escapada y reserva estática al archivar |
| Base habitual, SQLite URI `mode=ro` | Conteos anteriores, hashes de ocho fuentes iguales y `PRAGMA quick_check=ok`; sin inicializar ni migrar |
| Comparación SHA-256 contra inicio de auditoría | 170 archivos versionados legibles sin cambios; se volverá a comprobar al cerrar la entrega |

La suite incluye autenticación/CSRF/rol, expiración/rotación/logout, persistencia tras reiniciar la aplicación, reglas de plantillas/documentos, idempotencia, publicación/congelación, archivado, importación repetida, fallos/reintentos secuenciales y límites públicos. Incluye HTTP y WebSocket reales en loopback con agente de prueba y servicio de vista separados; las métricas usan fixtures/transportes simulados identificados. Eso no prueba un proveedor remoto real.

Los ensayos temporales no se incorporaron a `tests/` porque esta tarea autoriza solo el informe. Hubo un primer intento de probe interrumpido por codificación de un header en el cliente y un intento de composición de imágenes PDF sin Pillow instalado; se repitieron con el mecanismo adecuado existente. No se instalaron dependencias. Los resultados reportados corresponden a ejecuciones completadas, no a esos intentos.

### Cobertura pendiente

- Incorporar regresiones de los hallazgos a la suite permanente cuando se autorice corregir. El éxito de 64 pruebas no invalida las reproducciones adicionales.
- Proveedores reales, TLS/proxy, arranques en frío y plazos totales bajo respuestas lentas. HTTPX tiene timeout por operaciones de red; un proveedor que entregue pequeños fragmentos puede necesitar una fecha límite total adicional para cumplir «menos de 15 s».
- Pruebas prolongadas de desconexión/reconexión WS, varias pestañas y expiración durante inactividad; el loopback existente no constituye prueba de carga ni de larga duración.
- Accesibilidad completa con teclado físico, lector de pantalla, contraste medido y auditoría WCAG. Se comprobaron etiquetas, semántica, foco CSS, navegación nativa y capturas; el script de navegador utiliza principalmente acciones programadas.
- Resta revisar visualmente todas las páginas de proyecto y todos los artículos en todos los tamaños, aunque sus referencias locales están incluidas en el recorrido y sus fuentes se conservan.
- No se verificó el sitio remoto: la herramienta web no pudo abrir la raíz ni el listado público. No implica que el sitio esté caído.
- Dos PNG de referencias históricas no fueron legibles por permisos: `referencias/referenciasblog-personal.png` y `referencias/referenciasblog-personal2.png`. No impidieron revisar las imágenes públicas actuales ni las capturas nuevas. No se incluyeron en los 170 hashes legibles.
- No se midió cobertura porcentual ni se ejecutaron herramientas de vulnerabilidades, lint adicional, pruebas destructivas, restauración de la base habitual o despliegues.

## 7. Servicios externos: alcance real

| Integración | Clasificación comprobada | Qué funciona | Qué falta |
|---|---|---|---|
| Quarto/compilación | Operativa solo localmente | Trabajador separado, exportación, logs, manifests y artefactos reales | Corregir concurrencia y fijar procedencia de insumos |
| Previsualización | Operativa localmente al configurar; actualmente no configurada en el entorno habitual | HTTP técnico separado + WS autenticado; probado por loopback | Configurar procesos para uso cotidiano; alcance de bloques, no render Quarto exacto |
| Revisión | Adaptador preparado + servicio simulado explícito para pruebas | Outbox, Bearer técnico, correlación, callback y observaciones probados | Agente experto real/acuerdo operativo; no hay dictámenes reales fabricados |
| Analítica | Adaptador preparado; simulada solo en pruebas | GET externo, filtros, validación, errores y sin caché persistente | Proveedor y configuración reales; muestra servicio no configurado |
| GitHub Pages | Configuración de sitio estático conservada; disponibilidad remota no verificable aquí | `site-url`, salida `docs/` y `.nojekyll` locales | Confirmar configuración GitHub; no ejecuta Python ni SQLite |
| Despliegue desde CMS | Pendiente/ausente | Se informa NOT_REQUESTED | Promoción segura y autorización independiente del artefacto |
| Alojamiento backend | Pendiente | Servidor local y comandos documentados | Hosting con HTTPS, procesos y almacenamiento duradero |

El CMS debe integrar a sus vecinos, no implementar por obligación un proveedor comercial de IA o un sistema analítico propio. Los servicios de prueba no cumplen la función experta o analítica real. No se necesitan credenciales de producción para corregir los defectos locales.

## 8. Plan para completar el proyecto

| Orden | Tarea y dependencia | Alcance concreto | Criterios de aceptación |
|---|---|---|---|
| 1 | Proteger integridad local; no depende de servicios | A03, A02 y A04; concurrencia de edición, recuperación del guardado y dependencias al borrar | Conflicto obsoleto visible sin pérdida; un solo borrador tras fallo parcial; slug reutilizable tras borrar; datos originales intactos |
| 2 | Endurecer trabajador, después de fijar pruebas | A01 y A08; propietario de intento y procedencia de recursos | Intentos viejos no alteran uno nuevo; fallo no desplaza último correcto; reintento usa insumos identificados |
| 3 | Completar reglas claras del contrato | A05 y A06; reasignación compatible y verificación de plantillas de migración | Conteos/default/frozen correctos; conflictos detectados antes de escribir; sin conversiones de tipo silenciosas |
| 4 | Acordar pendientes con el profesor/producto | Diccionario sin truncar, fallback incompatible, layout, archive LANDING y política de slug A07 | Decisiones y ejemplos de payload documentados; actualizar OpenAPI solo conforme a esas decisiones |
| 5 | Mejorar integraciones locales y panel | A09/A10; revisión sin callback, vista adaptable y mensajes de guardado/estado | Servicio ausente no bloquea redacción/publicación permitida; recuperación trazable; vista y estados comprensibles |
| 6 | Prueba de aceptación local integral | Depende de pasos 1–5 | Cuenta temporal: redactar→guardar→reabrir→revisar con doble identificado→publicar→compilar→archivar; ocho fuentes intactas; ningún privado/borrador en salida |
| 7 | Conectar servicios vecinos acordados | Depende de contratos y disponibilidad; no obliga a desarrollar cada vecino | Contratos autenticados probados con el servicio asignado, errores/timeouts/callbacks reales; métricas sin persistencia local |
| 8 | Preparar producción y despliegue | Depende de aceptación y decisión de infraestructura | Promover solo artefacto validado/identificado, preservar salida previa y rutas; prueba de restauración y rollback; despliegue únicamente con autorización |

La siguiente tarea recomendada es **el paso 1**, con pruebas de regresión primero y sin importar ni convertir otra vez los artículos actuales. En paralelo técnico dentro de esa futura tarea puede prepararse la regresión del trabajador; no requiere rediseñar el blog.

## 9. Requisitos de producción

- **Alojamiento:** GitHub Pages sirve el sitio estático; FastAPI, worker, outbox y vista necesitan un host que ejecute procesos. Elegir una solución pequeña con supervisión/reinicio y dominio HTTPS; no es obligatorio separar cada módulo como despliegue.
- **Persistencia:** SQLite y artefactos en volumen privado duradero, no disco efímero de una función gratuita. Definir cantidad de procesos y contención. Resolver A01/A03/A04 antes de confiar en escritura concurrente.
- **Configuración:** `CMS_ENV=production`, origen exacto HTTPS y cookies Secure. Comprobar Host, proxy confiable y Upgrade WebSocket. Separar identidades/tokens de callback, agente y vista; rotarlos fuera de Git. Usar HTTPS para vecinos remotos que reciban tokens; HTTP solo en loopback de desarrollo.
- **Seguridad operativa:** credenciales solo por CLI/gestión privada, sin administradora predeterminada; logs sin cuerpos sensibles; límites de petición, conexiones y plazos totales; documentación/admin fuera del HTML público. Validar configuración efectiva, no solo `.env.example`.
- **Despliegue:** definir cómo promover un artefacto aprobado hacia Pages sin convertir PUBLICADO en sinónimo de desplegado. Actualmente el panel solo puede actualizar la salida local. Se necesitan identidad técnica de mínimo privilegio, seguimiento de versión desplegada, prevención de despliegues fuera de orden y rollback.
- **Backups:** conservar SQLite mediante backup online, originales importados, assets/versiones confiables y manifests; cifrado/control de acceso, retención y copia fuera del host. Probar restauración en una ubicación nueva y parada coherente de trabajadores. La existencia de `backup_database` no acredita un programa operativo de respaldo/restauración.
- **Migraciones:** inicialización actual aditiva/versionada de forma mínima, sin migrador incremental completo. Antes de cambiar esquema, introducir cambios versionados y reversibles en copia, con backup y verificación; no hacen falta migraciones destructivas.
- **Observabilidad:** registrar estados/intentos/revisiones, tiempos, colas atascadas y fallos; alertas para SENT sin callback y builds en lease vencido. Decidir retención de logs/artefactos fallidos, sesiones e idempotencia para evitar crecimiento sin límite.
- **Servicios:** acordar proveedores de revisión y métricas cuando el alcance final los exija. Mantener el mensaje de no configurado hasta disponer de ellos; no sustituirlo por valores ficticios.
- **Salida pública:** generar desde árbol limpio con allowlist; revisar búsqueda/sitemap y `.nojekyll`; retirar residuos de salidas anteriores en tarea autorizada. Mantener imágenes locales y rutas bajo `/blog-personal/`.

## 10. Preguntas pendientes y cierre de la auditoría

Solo requieren información externa o una decisión nueva:

1. ¿Puede el profesor entregar el diccionario sin elipsis, incluidos enums, payloads, límites y catálogo de ciclo analítico, y confirmar PARAGRAPH/HEADING.text? Los archivos actuales no lo completan.
2. Al eliminar una plantilla, ¿cómo se resuelve un fallback de otro target_type y sus metadatos incompatibles? ¿Los vecinos deben usar directamente GET con identidad técnica propia o se acepta el adaptador local actual?
3. ¿Qué efecto exacto debe tener layout_structure en la presentación, y archivar un texto vinculado al inicio debe restaurar la reserva estática o quitar ese texto? ¿El slug de borrador debe controlar la ruta hasta publicar?
4. Para la aceptación final, ¿qué servicios de revisión/analítica proveerá el entorno académico y qué alojamiento/mecanismo de despliegue se utilizará? No se puede deducir de las URLs de ejemplo.

### Git y preservación

Estado encontrado antes de auditar:

```text
 M README.md
 M apps/backend/admin_assets/admin.css
 M apps/backend/admin_assets/admin.js
 M apps/backend/admin_views/panel.html
 M tests/browser_smoke.py
?? academic_docs/internal/editor-redaccion.md
?? academic_docs/materiales-profesor/
```

Esos cambios son anteriores y se conservaron. La entrega añade únicamente `?? resumen.md`. Los ensayos y capturas están en directorios temporales/ignorados; no forman parte de la implementación. La comparación de los 170 archivos versionados legibles no detectó modificaciones de esta auditoría. `docs/`, las fuentes originales, configuración, dependencias y la base habitual no se editaron. No se instalaron herramientas, ejecutaron correcciones, hicieron operaciones de Git de escritura ni despliegues.
