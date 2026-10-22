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

```powershell
# API y panel
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
# Trabajador externo: exporta y ejecuta Quarto
.\.venv\Scripts\python.exe -m backend.worker
# Servidor de solo el último artefacto correcto
.\.venv\Scripts\python.exe -m backend.artifacts --port 8765
```

Para procesar un único trabajo utiliza `python -m backend.worker --once` con el Python de .venv.

- Login: http://127.0.0.1:8000/admin/login
- Panel: http://127.0.0.1:8000/admin/
- Documentos: http://127.0.0.1:8000/admin/documents
- Compilaciones: http://127.0.0.1:8000/admin/builds
- Swagger privado: http://127.0.0.1:8000/admin/docs
- OpenAPI privado: http://127.0.0.1:8000/admin/openapi.json
- Salida Quarto local: http://127.0.0.1:8765/

CMS_ORIGIN debe coincidir exactamente con el host y puerto de la API. El servidor de artefactos escucha solo en loopback; no muestra fuentes, registros, directorios o la base de datos. Un fallo conserva el último artefacto correcto. Los intentos y sus manifests permanecen en var/builds/.

Swagger requiere login y utiliza su CDN visual estándar. El JSON OpenAPI es local. Para mutaciones manuales, obtén /admin/csrf y envía X-CSRF-Token e Idempotency-Key. El panel lo hace automáticamente.

## Escribir, publicar y archivar

1. En Documentos, pulsa Crear borrador. DEV_BLOG aparece como Artículo del blog y selecciona una plantilla compatible reutilizable.
2. Escribe el título y revisa el slug automático. La edición manual detiene la propuesta; Generar desde el título la reactiva. Un slug guardado no cambia al editar el título.
3. Añade encabezados, párrafos y código con sus controles normales. Los metadatos se generan desde la plantilla. Completa autoría, resumen, fecha editorial, categorías y portada en Presentación pública. No necesitas JSON.
4. Guarda y vuelve a abrir para continuar. El código se conserva como texto; no se ejecuta. Las opciones técnicas quedan plegadas en Avanzadas.
5. Publica la versión guardada. Si hay cambios sin guardar, el editor pide guardarlos primero. Puedes publicar desde BORRADOR o EN_REVISION; no es obligatorio usar el agente. Si hay observaciones recibidas, debes confirmar expresamente que deseas publicar con ellas.
6. El estado pasa a PUBLICADO y la plantilla queda congelada. El trabajo queda QUEUED hasta que el trabajador compile. Un PUBLICADO con allow_published_edit=false no se puede editar. Una landing editable conserva PUBLICADO y genera otra compilación al guardar.
7. Archivar es terminal: conserva el registro y encola una salida que lo excluye. No modifica docs/ ni el sitio desplegado. No uses tus artículos reales para probar el archivado.

Estado editorial, compilación y despliegue son independientes. En esta etapa el despliegue siempre es NOT_REQUESTED. Los trabajos fallidos permiten reintentar hasta tres intentos con la misma instantánea, sin duplicar trabajos por repetir una solicitud.

**PARAGRAPH es una extensión provisional autorizada**, con payload `{text: string}`, no un dato recuperado del PDF truncado. Normaliza saltos CRLF/CR a LF y trata el contenido como texto, sin HTML activo. No se inventan otros enumeradores ni un nivel de encabezado.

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

## Previsualización privada

Configura en .env CMS_PREVIEW_URL=http://127.0.0.1:8001/render y CMS_PREVIEW_TOKEN con un token aleatorio propio, compartido por ambos procesos. Reinicia la API después de cambiar configuración.

```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.preview_service:app --host 127.0.0.1 --port 8001
```

Abre un borrador ya guardado y activa la previsualización. El editor sincroniza por WebSocket con autenticación, origen, CSRF, secuencia y heartbeat de 30 segundos. Reconecta sin vaciar los campos. El iframe usa sandbox y CSP restrictiva.

**Es una vista de bloques, no el renderizado exacto de Quarto.** El servicio separado no almacena borradores. La salida real de Quarto se consulta mediante el servidor de artefactos tras compilar una publicación. Sin configuración, el panel muestra el aviso correspondiente.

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
