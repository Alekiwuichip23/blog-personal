# Trazo Studio — auditoría de arquitectura y configuración

**Actualizado:** 2026-12-01  
**Alcance:** estructura reubicada, integración del CMS/FastAPI, configuración Vercel y fuentes Quarto. No se leyó `.env` ni se contactó el PostgreSQL de producción.

## Resumen ejecutivo

El repositorio está organizado en `apps/`, `sites/`, `content/` y `academic_docs/`. El CMS React compila dentro de los assets del backend; FastAPI expone Swagger en `/api/docs`, OpenAPI en `/api/openapi.json` y `GET /api/v1/health`. Vercel dirige API/admin a la función Python y deja Quarto/landings como estáticos.

La persistencia de datos en Vercel ahora exige `DATABASE_URL` PostgreSQL; el SQLite local continúa disponible. No se migran automáticamente registros de una SQLite anterior a PostgreSQL. Los archivos de imágenes subidos siguen almacenándose en el filesystem del runtime (`/tmp` en Vercel), por lo que no tienen persistencia garantizada entre instancias. Quarto no pudo regenerarse en esta sesión: su caché Sass/Deno del perfil de usuario devolvió `unable to open database file`; la carpeta `docs/` existente se conservó.

## 1. Árbol del workspace

Árbol de fuentes y salidas mantenidas. Se omiten del árbol los directorios de Git, entorno/dependencias, cachés y runtime (`.git/`, `.venv/`, `apps/admin-cms/node_modules/`, `.quarto/`, `.pytest_cache/`, `__pycache__/`, `_site/`, `var/`). `docs/` es salida publicada existente de Quarto.

```text
.
├── academic_docs/
│   ├── internal/
│   ├── materiales-profesor/
│   └── referencias/
├── apps/
│   ├── admin-cms/
│   │   └── src/
│   │       ├── core/{model,service,view,viewmodel}/
│   │       ├── dashboard/{model,service,view,viewmodel}/
│   │       ├── editor/{model,service,view,viewmodel}/
│   │       ├── shared/{model,service,view,viewmodel}/
│   │       └── templates/{model,service,view,viewmodel}/
│   └── backend/
│       ├── admin_assets/{react/assets,vendor/}
│       └── admin_views/
├── content/
│   ├── blog/
│   ├── plantillas/
│   ├── posts/{bases-de-datos,consultas-sql,css-flexbox,diseno-interfaces,estructura-web,formularios-accesibles,git-github,javascript-dom}/
│   ├── proyectos/
│   └── recursos/{images}/
├── docs/                         # Salida Quarto publicada
├── sites/
│   ├── portafolio/
│   └── producto/
├── tests/
├── tools/
├── .nojekyll
├── _quarto.yml
├── index.qmd
├── pyproject.toml
├── pytest.ini
├── README.md
├── requirements-dev.txt
├── requirements.txt
├── resumen.md
├── styles.scss
└── vercel.json
```

**Archivos sueltos en la raíz:** `.env` (local, ignorado; no inspeccionado), `.env.example`, `.gitignore`, `.nojekyll`, `_quarto.yml`, `index.qmd`, `PROJECT_AUDIT_REPORT.md`, `pyproject.toml`, `pytest.ini`, `README.md`, `requirements-dev.txt`, `requirements.txt`, `resumen.md`, `styles.scss`, `vercel.json`.

## 2. Vercel: configuración y mapa de rutas

`vercel.json` configura el builder `@vercel/python` para `apps/backend/main.py`, incluyendo assets del admin, salida Quarto, sitios y recursos/plantillas. También declara builders estáticos para `docs/**` y `sites/**`.

| Orden | `src` | `dest` | Uso |
|---:|---|---|---|
| 1 | `^/api/docs/?$` | `apps/backend/main.py` | Swagger público |
| 2 | `^/api/openapi.json$` | `apps/backend/main.py` | Esquema OpenAPI |
| 3 | `^/api/v1/health$` | `apps/backend/main.py` | Health check |
| 4 | `^/api/(.*)$` | `apps/backend/main.py` | API FastAPI |
| 5 | `^/admin/?$` | `apps/backend/main.py` | Panel/login |
| 6 | `^/admin/(.*)$` | `apps/backend/main.py` | Panel y assets admin |
| 7 | `^/portafolio/?$` | `/sites/portafolio/index.html` | Landing profesional |
| 8 | `^/portafolio/(.*)$` | `/sites/portafolio/$1` | Recursos de la landing |
| 9 | `^/producto/?$` | `/sites/producto/index.html` | Landing Trazo Studio |
| 10 | `^/producto/(.*)$` | `/sites/producto/$1` | Recursos de la landing |
| 11 | `^/assets/(.*)$` | `/docs/content/recursos/$1` | Alias compatible de imágenes/recursos |
| 12 | `^/content/(.*)$` | `/docs/content/$1` | Páginas Quarto en `content/` |
| 13 | `^/(.*)$` | `/docs/$1` | Fallback del sitio Quarto |

Las reglas de API y admin anteceden al fallback Quarto. `/api/docs` no cae en la ruta estática `/docs`; `/admin/*` llega a FastAPI. Los `dest` de páginas y recursos usan el output path de los builders estáticos. El deploy real de Vercel no se ejecutó en esta auditoría.

## 3. FastAPI, endpoints, auth y CORS

La aplicación se construye en `apps/backend/main.py`; routers API y media se registran con la app, y el panel bajo `/admin`. FastAPI está configurado con `docs_url="/api/docs"`, `openapi_url="/api/openapi.json"` y `redoc_url=None`. No se configura `CORSMiddleware`; el CMS usa rutas relativas y credenciales `same-origin`, de modo que el diseño es same-origin.

La API `/api/v1/*` requiere sesión admin (`protect_api`) salvo health. Las mutaciones además validan CSRF; cookies de sesión se configuran seguras en producción. Integraciones técnicas usan token/dependencia técnica. `/admin/*` aplica `require_admin` según endpoint; login/logout son las rutas de autenticación. La documentación automática está pública; la documentación histórica `/admin/docs` permanece protegida.

### API y health

| Método | Ruta |
|---|---|
| GET | `/api/v1/health` |
| GET, POST | `/api/v1/sites` |
| GET | `/api/v1/dashboard/summary` |
| GET | `/api/v1/metrics` |
| GET, POST | `/api/v1/templates` |
| PUT, DELETE | `/api/v1/templates/{template_id}` |
| GET, POST | `/api/v1/documents` |
| GET, PUT, DELETE | `/api/v1/documents/{document_id}` |
| POST | `/api/v1/documents/{document_id}/archive` |
| POST | `/api/v1/documents/{document_id}/publish` |
| POST | `/api/v1/documents/{document_id}/submit-review` |
| GET | `/api/v1/documents/{document_id}/metrics` |
| GET, PUT | `/api/v1/documents/{document_id}/presentation` |
| GET | `/api/v1/builds` |
| POST | `/api/v1/builds/{job_id}/retry` |
| GET | `/api/v1/services` |
| GET | `/api/v1/images` |
| GET | `/api/v1/categories` |
| GET | `/api/v1/documents/{document_id}/review-status` |
| POST | `/api/v1/documents/{document_id}/retry-review` |
| GET | `/api/v1/documents/{document_id}/original` |
| POST | `/api/v1/documents/{document_id}/review-report` (integración técnica) |
| POST | `/api/v1/media` (subida autenticada) |

### Rutas del panel y medios

El router `/admin` declara `GET /editor-status`, `GET/POST /login`, `POST /logout`, `GET /csrf`, `GET /`, `GET /documents`, `GET /documents/new`, `GET /documents/{document_id}/edit`, `GET /templates`, `GET /builds`, `GET /assets/admin.js`, `GET /openapi.json`, `GET /docs`, `GET /assets/vendor/{asset:path}` y `GET /{path:path}`. El router de medios también declara `GET /admin/media/{name}`, `GET /media/{name}`, `GET /published-media/{name}` y `GET /admin/image/{name}`.

FastAPI sirve landings con `GET /portafolio[/]`, `GET /producto[/]`; monta `/assets`, `/admin/assets/react` y `/` para recursos, React compilado y la salida Quarto respectivamente. Servicios auxiliares `preview_service.py` y `test_agent.py` tienen apps separadas (`POST /render` y `POST /review`) y no se montan en el `main.py` público.

## 4. Base de datos y persistencia

Localmente, `Settings` usa `CMS_DATABASE` o `var/cms.sqlite3`. En Vercel requiere `DATABASE_URL` con esquema `postgres://` o `postgresql://`; la ruta SQLite bajo `/tmp/inkstack_var/cms.db` queda como ruta de runtime/medios, no como base de datos de producción. Se agregó `psycopg[binary]` y una capa de compatibilidad para el subconjunto SQL usado por el CMS. El schema PostgreSQL se inicializa desde `Database.initialize()`.

**Acciones operativas pendientes:** establecer `DATABASE_URL` en Vercel, desplegar y confirmar inicialización; migrar explícitamente datos previos de SQLite si deben conservarse. No se accedió a credenciales ni se verificó una conexión. Las subidas `/media/*` siguen en disco temporal, así que hace falta almacenamiento de objetos persistente para conservarlas entre instancias.

## 5. CMS React/Vite

El frontend fuente está en `apps/admin-cms/`; `vite.config.ts` establece `base: '/admin/assets/react/'` y `outDir: '../backend/admin_assets/react'`, relativo a `apps/admin-cms`, que resuelve a `apps/backend/admin_assets/react/`. El servicio API no define un host de producción: llama `fetch()` con rutas relativas (prefijo `/api/v1` para rutas del cliente) y `credentials: 'same-origin'`. Vercel debe servir frontend y API en el mismo dominio.

El editor de previews apunta a `/content/posts/{slug}/index.html`; las rutas de Vercel conducen ese path al output Quarto. El directorio de assets compilados está dentro de `apps/backend` y es incluido en la función Python.

## 6. Quarto y sitios estáticos

`_quarto.yml` genera `docs/`; renderiza `index.qmd`, `content/blog/*.qmd`, `content/posts/**/*.qmd` y `content/proyectos/*.qmd`. Incluye recursos `content/recursos/**`, `content/plantillas/**` y `.nojekyll`, y excluye apps, tests, documentos académicos, entorno, runtime, secretos, bases de datos y requisitos.

`index.qmd` referencia `content/posts/*/index.qmd`, plantillas `content/plantillas/featured.ejs.md` y `content/plantillas/projects.ejs.md`, proyectos bajo `content/proyectos/` e imágenes bajo `content/recursos/images/`. `content/blog/index.qmd` lista `../posts/*/index.qmd` e incluye `../recursos/blog-filters.html`. Las landings fuente están en `sites/portafolio/` y `sites/producto/`.

Quarto se intentó renderizar en una carpeta temporal aislada; la primera ejecución falló porque la caché Sass/Deno del perfil no pudo abrir su base local. Se repitió redirigiendo `LOCALAPPDATA` y `APPDATA` a carpetas temporales escribibles. Quarto generó las 14 páginas previstas y actualizó `docs/`. El frontend TypeScript/Vite también se compiló y regeneró `apps/backend/admin_assets/react/`; `vercel.json` y `_quarto.yml` pasaron parseo JSON/YAML y los 25 módulos Python del backend pasaron parseo sintáctico.

## 7. Riesgos detectados y plan de limpieza

1. Configurar y desplegar `DATABASE_URL`; inicializar el schema PostgreSQL.
2. Si se conservan datos existentes, ejecutar una migración SQLite→PostgreSQL con backup previo y verificación de conteos; la inicialización no copia automáticamente esos registros.
3. Elegir almacenamiento de objetos para medios subidos y cambiar las rutas de subida/lectura antes de depender de persistencia de imágenes en producción.
4. En CI, usar una caché Quarto escribible; `docs/` ya se regeneró desde las fuentes. Mantener el post-render de alias y revisar que `/content/*` y `/assets/*` sigan apuntando a los paths emitidos.
5. Mantener las fuentes en `content/` y `sites/`; no mover `docs/` como si fuera fuente. Al cambiar rutas, actualizar simultáneamente `_quarto.yml`, referencias relativas QMD, los directorios copiados por `export_quarto.py`, mounts FastAPI, `includeFiles` y destinos Vercel.
6. Ejecutar el build React (`cd apps/admin-cms; npm run build`) y un deploy preview de Vercel; comprobar Swagger, health, login, imágenes, páginas Quarto y dos landings antes de producción.

No se ejecutaron pruebas automatizadas ni se realizó deploy durante la auditoría.
