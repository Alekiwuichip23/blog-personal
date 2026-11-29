# Blog Quarto de Alessandra y CMS local

El blog público conserva su diseño, ocho artículos, tres proyectos, imágenes, fechas y rutas. El CMS usa FastAPI, Jinja2 y SQLite. Publicar en el CMS genera trabajos para una salida local aislada: **no sustituye docs/ ni despliega en GitHub Pages**.

## Instalación en Windows

Desde la raíz del proyecto, con Python 3.11+ (verificado con 3.14) y Quarto 1.10.18:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
```

Para solo ejecución utiliza requirements.txt. Si no existe .env, copia .env.example; conserva cualquier archivo anterior:

```powershell
Copy-Item .env.example .env
```

No se necesitan React, MySQL, Docker ni cuentas comerciales. La base local está en var/cms.sqlite3 y las carpetas privadas están excluidas de Git y Quarto. No coloques secretos en assets/ o docs/.

## Cuenta administrativa

```powershell
.\.venv\Scripts\python.exe -m backend.cli create-admin --username TU_USUARIO
```

Sustituye TU_USUARIO. Solicita y confirma una contraseña de al menos 12 caracteres, sin mostrarla. No hay cuenta predeterminada ni registro público; una cuenta existente no se sobrescribe. Los hashes son Argon2id.

## Procesos principales

Ejecuta cada proceso en su propia terminal, desde la raíz:

Si la API ya estaba abierta antes de actualizar estos archivos, **detén esa terminal con Ctrl+C y vuelve a iniciarla**. El proceso en el puerto 8000 puede conservar rutas Python anteriores aunque sirva HTML y JavaScript nuevos. No se soluciona borrando la caché. El editor detecta esta combinación y muestra Reintentar; nunca permite guardar un formulario vacío. Reinicia también el trabajador si estaba abierto, para que cargue los cambios de exportación. No se requiere migrar ni importar de nuevo la base.

```powershell
# API y panel
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
# Trabajador externo: exporta y ejecuta Quarto
.\.venv\Scripts\python.exe -m backend.worker
# Servidor de solo el último artefacto correcto
.\.venv\Scripts\python.exe -m backend.artifacts --port 8765
```

Para procesar un único trabajo utiliza `python -m backend.worker --once` con el Python de .venv.

Para desarrollo puedes iniciar la API con recarga de archivos Python:

```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --reload --reload-dir backend
```

Usa un solo proceso de API en el puerto 8000. Tras reiniciarlo, vuelve a abrir el artículo o pulsa Reintentar.

- Login: http://127.0.0.1:8000/admin/login
- Panel: http://127.0.0.1:8000/admin/
- Artículos: http://127.0.0.1:8000/admin/documents
- Estado de publicación: http://127.0.0.1:8000/admin/builds
- Swagger privado: http://127.0.0.1:8000/admin/docs
- OpenAPI privado: http://127.0.0.1:8000/admin/openapi.json
- Salida Quarto local: http://127.0.0.1:8765/

CMS_ORIGIN debe coincidir exactamente con el host y puerto de la API. El servidor de artefactos escucha solo en loopback; no muestra fuentes, registros, directorios o la base de datos. Un fallo conserva el último artefacto correcto. Los intentos y sus manifests permanecen en var/builds/.

Swagger requiere login y utiliza su CDN visual estándar. El JSON OpenAPI es local. Para mutaciones manuales, obtén /admin/csrf y envía X-CSRF-Token e Idempotency-Key. El panel lo hace automáticamente.

## Escribir, publicar y archivar

1. En Artículos pulsa Crear borrador; Mi presentación mantiene las secciones LANDING_CV separadas. Elige una plantilla compatible.
2. Escribe título y resumen. Cada bloque de texto tiene editor visual con negrita, cursiva, encabezados, listas, enlaces y tablas. Añade bloques de encabezado o código con los botones y ordénalos con Subir/Bajar. El código se muestra como texto y no se ejecuta.
3. Usa Elegir imagen en la barra del contenido. En Portada hay botones separados: Subir imagen abre el selector de tu computadora; Elegir de la biblioteca muestra miniaturas. El archivo subido se guarda en el servidor. Escribe una descripción accesible y pulsa Usar imagen. Puedes cambiar la selección o usar Quitar portada mientras el documento sea editable. Un fallo de carga conserva la selección anterior.
4. Marca una o varias categorías: Bases de datos, Desarrollo web, Diseño de interfaces o Herramientas de desarrollo. Estas opciones se leen de los artículos Quarto existentes; el backend elimina duplicados por espacios o mayúsculas. Guarda y reabre para comprobar texto, portada y selecciones. Al salir con cambios sin guardar se solicita confirmación.
5. Usa Vista previa con el servicio separado configurado. Publicar utiliza la versión guardada y fija la plantilla. Abre Estado de publicación, espera a Compilado localmente y visita http://127.0.0.1:8765/blog/ o http://127.0.0.1:8765/posts/TU-SLUG/. El trabajador y el servidor de artefactos deben estar activos. Esto no publica en internet.
6. Las publicaciones inmutables y los archivados se abren como Consultar artículo, con contenido, portada y categorías, sin formulario de escritura. Los importados ofrecen lectura visual aproximada, sin convertir ni sobrescribir su fuente original. El Quarto compilado conserva el diseño definitivo. Si una carga falla, se oculta el formulario, se bloquea el guardado y aparece Reintentar.
7. Archivar es terminal y excluye el registro del siguiente artefacto. Prueba con datos temporales; no archives artículos reales para ensayar.

Estado editorial, compilación y despliegue son independientes. En esta etapa el despliegue siempre es NOT_REQUESTED. Los trabajos fallidos permiten reintentar hasta tres intentos con la misma instantánea, sin duplicar trabajos por repetir una solicitud.

Recorrido de entrega: **iniciar API, trabajador y servidor de artefactos → entrar en `/admin/login` → crear artículo → redactar → elegir imagen y categorías → guardar → publicar → esperar la compilación → abrir el blog local**. No hay edición de JSON; estilos y datos no visibles se conservan. Plantillas permite ajustar campos enteros y obligatoriedad, conservando su diseño existente; la composición personalizada no está implementada.

El editor usa TinyMCE Community 8.10.1 local en modalidad GPL, sin cuentas ni claves, por su serialización de formato y tablas. Se conservan avisos de licencia en `backend/admin_assets/vendor/`. La lectura importada usa markdown-it y DOMPurify locales. La carga valida formato real JPEG/PNG/WebP, 8 MiB y 25 megapíxeles; las nuevas imágenes permanecen privadas junto a SQLite, en `var/media/` por defecto. Incluye esta carpeta en tus respaldos.

`RICH_TEXT` y los endpoints de medios son extensiones locales documentadas, no requisitos atribuidos al profesor. El servidor sanea etiquetas, enlaces e imágenes con nh3; el exportador vuelve a sanear y copia solo medios usados por publicaciones. Quitar una referencia no borra archivos compartidos. Las rutas relativas funcionan también en `/blog-personal/`. No hay despliegue.

Detalles, archivos modificados, política de saneamiento y pendientes: [editor-visual.md](internal/editor-visual.md) y [resumen.md](resumen.md).

## Importación conservadora

```powershell
.\.venv\Scripts\python.exe -m backend.import_content --dry-run
.\.venv\Scripts\python.exe -m backend.import_content --apply
.\.venv\Scripts\python.exe -m backend.import_content --home --dry-run
.\.venv\Scripts\python.exe -m backend.import_content --home --apply
```

La importación ya se aplicó en esta etapa. Repetirla no duplica documentos. --dry-run no inicializa ni escribe la base real. --apply crea primero una copia recuperable en var/backups/, vuelve a simular y aplica los artículos en una transacción solo si no hay conflictos. Cambios posteriores en una fuente importada requieren conciliación manual.

Los ocho artículos se migran como PUBLICADO inmutable con instantánea de plantilla, sin inventar revisiones. Conservan su fuente Quarto íntegra y su SHA-256; esa copia es la autoridad al exportar, preservando tablas, listas, enlaces, atributos de imágenes, código y navegación. El índice de bloques no representa una conversión editable completa de esas estructuras: el informe y el panel lo indican expresamente. No hay pérdida silenciosa ni reemplazo de las fuentes originales.

published_at representa la fecha editorial original a medianoche UTC como convención de migración, no una hora histórica verificada. imported_at registra por separado la importación. Las fechas de los archivos originales no se sustituyen por la fecha actual.

--home vincula dos documentos LANDING_CV a la descripción de portada y a la biografía. Permite editar esos textos conservando fotografía, títulos y diseño en Quarto. No es un editor visual de toda la portada. Los tres proyectos se conservan en sus fuentes: el contrato no define un tipo PROJECT ni sus bloques de presentación.

Para recuperar una copia: detén API y trabajadores, conserva la base actual, copia el backup a otro nombre privado como var/recuperada.sqlite3 y configura CMS_DATABASE con esa ruta. No sobrescribas ni borres la base actual. Una copia anterior a la importación recupera el estado previo; reiniciar aplica únicamente inicialización aditiva.

## Vista previa privada: servicio real

La API y el servicio de esta revisión ya quedaron iniciados en 8000 y 8001. Se creó la configuración privada que faltaba en `.env`, sin imprimir la clave ni cambiar datos editoriales. No inicies otra copia en esos puertos. Los registros están en `var/api-*.log` y `var/preview-*.log`; `var/preview-processes.json` identifica los lanzadores de esta sesión.

Antes no había dirección/token configurados ni servicio en 8001. El envío solo incluía bloques, omitía la portada y podía conservar una vista antigua después de un error. La biblioteca colocaba la acción en cada miniatura. Se comprobó leyendo rutas y protocolo, consultando procesos/configuración sin revelar secretos y probando después API, WebSocket y servicio real con datos temporales. Ahora hay portada, versión guardada explícita, errores recuperables y una selección de imagen separada de su aplicación al artículo.

**Qué muestra:** título, resumen, portada y bloques guardados, con formato, listas, enlaces, tablas, imágenes y código como texto. La interfaz indica: «Vista previa del contenido. El diseño final puede variar». Es el servicio separado de bloques; no es una página compilada por Quarto. No ejecuta código, publica, archiva ni cambia el estado.

**Qué versión:** la versión guardada del documento seleccionado. Si es nuevo o tiene cambios pendientes, aparece «Guarda el borrador para actualizar la vista previa» y se retira cualquier vista anterior. Guarda y vuelve a pulsar Vista previa. Volver al editor o Escape cierra el diálogo, devuelve el foco y conserva contenido y formato.

El WebSocket contractual conserva sesión, origen, CSRF, secuencia y heartbeat. La presentación guardada se añade al envío al servicio como extensión local. El servicio no accede a SQLite ni almacena borradores. Las imágenes usan rutas administrativas autenticadas y el iframe conserva sandbox sin scripts y CSP restrictiva.

### Configuración sin mostrar secretos

API y servicio deben compartir `CMS_PREVIEW_TOKEN`; `CMS_PREVIEW_URL` debe terminar en `/render`. La clave es propia del CMS local y no requiere cuentas externas. `.env` está excluido de Git y Quarto; nunca lo copies a assets/ o docs/.

Para preparar otra instalación sin sobrescribir valores existentes, este comando guarda una clave privada sin imprimirla:

```powershell
.\.venv\Scripts\python.exe -c "from dotenv import dotenv_values,set_key; from secrets import token_urlsafe; p='.env'; v=dotenv_values(p); set_key(p,'CMS_PREVIEW_URL',v.get('CMS_PREVIEW_URL') or 'http://127.0.0.1:8001/render'); set_key(p,'CMS_PREVIEW_TOKEN',v.get('CMS_PREVIEW_TOKEN') or token_urlsafe(48))"
```

Después de cambiar configuración o Python, reinicia los procesos afectados. Para detener únicamente la API y la vista de este proyecto que se iniciaron en segundo plano, ejecuta desde la raíz:

```powershell
$cmsPython = Join-Path (Get-Location).Path '.venv\Scripts\python.exe'
Get-CimInstance Win32_Process -Filter "Name='python.exe'" | Where-Object { $_.CommandLine -and $_.CommandLine.Contains($cmsPython) -and $_.CommandLine.Trim() -match '-m uvicorn backend\.(main|preview_service):app --host 127\.0\.0\.1 --port (8000|8001)$' } | Sort-Object ProcessId -Descending | ForEach-Object { Stop-Process -Id $_.ProcessId -ErrorAction SilentlyContinue }
```

El filtro exige el ejecutable del proyecto y sus módulos de API/vista. No detiene el trabajador, artefactos u otras aplicaciones. Si los arrancaste en terminales propias, usa Ctrl+C en esas terminales.

### Arranque: una terminal por proceso

Desde la raíz y conservando `.env`:

```powershell
# Terminal 1: API y panel
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

```powershell
# Terminal 2: servicio real separado de vista previa
.\.venv\Scripts\python.exe -m uvicorn backend.preview_service:app --host 127.0.0.1 --port 8001
```

```powershell
# Terminal 3: compilar después de publicar
.\.venv\Scripts\python.exe -m backend.worker
```

```powershell
# Terminal 4: consultar la última salida Quarto correcta
.\.venv\Scripts\python.exe -m backend.artifacts --port 8765
```

El trabajador y el servidor de artefactos que ya estaban abiertos no se reiniciaron. Solo inicia esos dos comandos si no están funcionando.

### Uso y recuperación

Entrar en http://127.0.0.1:8000/admin/login → Crear borrador → escribir → elegir imagen y descripción → Guardar → Vista previa → Volver al editor → Publicar mediante su botón y confirmación. Después esperar Compilado localmente y abrir http://127.0.0.1:8765/blog/. Esto no cambia GitHub Pages.

La biblioteca tiene miniaturas uniformes con nombre, selección marcada, vista ampliada y un solo botón Usar imagen seleccionada. Subir imagen abre el selector del equipo. Cancelar/Escape no aplica una selección. Admite Tab, flechas, Inicio/Fin y Enter/Espacio; devuelve el foco al cerrar.

- Sin configuración: preparar las variables anteriores, reiniciar la API e iniciar el servicio.
- Servicio detenido o lento: iniciar su terminal y pulsar Reintentar. Se retira la vista anterior; el editor se conserva.
- Token diferente: comprobar que ambos procesos leen el mismo `.env`; no pegar claves en el panel.
- Conexión interrumpida: se intenta reconectar y también hay Reintentar.
- Sesión vencida: se retira el contenido y aparece Volver a iniciar sesión.
- Documento ausente, no autorizado o versión antigua: se informa del problema sin anunciar éxito ni cambiar el estado.

Los **artículos DEV_BLOG publicados son de consulta**, incluso si una plantilla anterior marcaba permiso de edición. No se cambia la plantilla congelada ni se crean copias. Mi presentación conserva la edición que permita su plantilla LANDING_CV. La API impone ambas reglas.

### Verificación de esta revisión

**78 pruebas aprobadas**, una advertencia preexistente de Starlette/httpx. Chrome comprobó el servicio real a través de HTTP/WebSocket, portada e imagen privada, formatos/orden, guardar y actualizar, vuelta sin pérdida, caída/recuperación del servicio, reconexión, sesión vencida y biblioteca con teclado a 1440/375/320 px. La pasada completa incluyó publicación temporal y Quarto aislado; `--ui-only` repitió los controles sin volver a compilar. No hubo excepciones JavaScript.

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -X utf8 tests/browser_smoke.py
.\.venv\Scripts\python.exe -X utf8 tests/browser_smoke.py --ui-only
```

Archivos de esta revisión: `live_preview.py`, `preview_service.py`, `services.py`, `admin.py`, JS/CSS y vista del panel; regresiones en `tests/test_preview_repair.py`, `browser_smoke.py`, `test_cms.py`, `test_integration.py` y `test_visual_media.py`. Se reutilizan las bibliotecas existentes. El detalle, estado de Git y pendientes están al principio de `resumen.md`.

No hay cambios en publicaciones reales, fuentes, `docs/` o GitHub Pages. El diseño exacto de Quarto, el despliegue, proveedores reales de revisión/métricas y las mejoras históricas de concurrencia siguen fuera de este alcance; la vista previa local descrita sí quedó funcionando.

## Revisión externa y doble de prueba

No hay agente real configurado por defecto. Para probar localmente, configura en .env:

- CMS_AGENT_URL=http://127.0.0.1:8002/review
- CMS_AGENT_TOKEN: token aleatorio propio para enviar solicitudes.
- CMS_AGENT_CALLBACK_TOKEN: otro token aleatorio para autenticar el callback.

No guardes valores reales en .env.example ni en Git. Puedes generar tokens con el módulo secrets de Python. El agente real, si se conecta después, debe implementar el mismo adaptador y conservar separadas las identidades administrativas y técnicas.

```powershell
# Exclusivamente doble de prueba, NO revisión experta real
.\.venv\Scripts\python.exe -m uvicorn backend.test_agent:app --host 127.0.0.1 --port 8002
# Outbox que envía solicitudes al agente configurado
.\.venv\Scripts\python.exe -m backend.integration_worker
```

Solicitar revisión coloca EN_REVISION y persiste el envío. El trabajador usa timeout de 10 segundos; los fallos y reintentos aparecen en el panel. El callback exige Bearer técnico, Idempotency-Key y X-Review-Request; no acepta la identidad desde el body. Editar devuelve BORRADOR e invalida solicitudes antiguas. El doble de prueba identifica todos sus hallazgos como SERVICIO DE PRUEBA y no se presenta como agente real.

## Métricas

No hay proveedor configurado. El panel muestra Servicio de métricas no configurado, sin ceros ficticios. Cuando exista, configura CMS_METRICS_URL y CMS_METRICS_TOKEN. El adaptador hace GET a URL/ID con filtros date_from/date_to, timeout de 15 segundos y validación de respuesta. Solo permite PUBLICADO o ARCHIVADO. El CMS no calcula ni almacena métricas.

## Demostración y pruebas

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe tests/browser_smoke.py
.\.venv\Scripts\python.exe tests/browser_artifact.py
# Demostración explícita con Quarto real y registros separados
.\.venv\Scripts\python.exe -m backend.demo
```

La demostración ya ejecutada conservó un documento de prueba ARCHIVADO y un BORRADOR privado. No archivó artículos reales. Su informe está en var/integration-demo.json. Las compilaciones antes y después demuestran aparición y exclusión del documento de prueba en páginas, listados, búsqueda y sitemap. Una reejecución conserva esos registros y no repite la demostración.

Las pruebas usan SQLite, cuentas y tokens temporales. Incluyen HTTP/WS real en loopback con el agente de prueba y el servicio de previsualización separados. Las métricas simuladas existen solo en pruebas identificadas. La prueba del navegador usa Chrome/Chromium/Edge y guarda capturas privadas en .quarto/cms-review/. La advertencia Starlette/httpx corresponde al cliente de pruebas.

## Archivos y límites

- backend/: API, reglas, esquemas, persistencia, autenticación y panel privado.
- backend/import_content.py: simulación, backup y migración.
- backend/publishing.py, export_quarto.py, worker.py, artifacts.py: instantáneas, exportación, compilación y consulta local.
- backend/integrations.py, integration_worker.py, test_agent.py: adaptador y doble de prueba.
- backend/live_preview.py, preview_service.py: canal privado y servicio separado.
- internal/integracion-cms.md: decisiones actuales y referencias del contrato.
- internal/contrato-cms.md: referencia normativa e informe histórico de etapas anteriores.

Se conservan _quarto.yml, output-dir: docs, site-url, navegación, plantillas EJS y recursos originales. El exportador construye otro proyecto privado con una lista explícita de recursos públicos. No copia backend, sesiones, datos, secretos, pruebas, PDF ni documentación interna. Las entradas editoriales no ejecutan código, HTML, shortcodes o configuración YAML.

Para desarrollar las fuentes originales siguen disponibles quarto preview y quarto render --no-clean; **no son el flujo aislado del CMS y renderizar así sí regenera docs/**. En esta etapa se usó el trabajador aislado. No se borraron _site/ ni docs/_site/.

Pendientes: confirmar PARAGRAPH y los diccionarios truncados con el profesor, aclarar reasignación entre tipos al borrar plantillas, conectar servicios reales si se requieren y definir un despliegue posterior. No hay microservicios distribuidos, GraphQL, registro público ni enlaces administrativos en el sitio público.
