# Ecosistema digital de Alessandra Beltrán

Proyecto personal de **Alessandra Beltrán** ([GitHub: Alekiwuichip23](https://github.com/Alekiwuichip23)). Reúne el blog técnico, dos sitios públicos especializados y **Trazo Studio**, un CMS multi-sitio con analítica y una interfaz en verde esmeralda.

## 🌐 Enlaces de Despliegue y API REST

- **Sitio Principal (Blog Quarto):** [https://blog-personal-d8so.vercel.app/](https://blog-personal-d8so.vercel.app/)
- **Landing Profesional:** [https://blog-personal-d8so.vercel.app/portafolio/](https://blog-personal-d8so.vercel.app/portafolio/)
- **Landing de Producto (Trazo Studio):** [https://blog-personal-d8so.vercel.app/producto/](https://blog-personal-d8so.vercel.app/producto/)
- **Panel Administrativo (CMS):** [https://blog-personal-d8so.vercel.app/admin/](https://blog-personal-d8so.vercel.app/admin/)
- **API REST (Base URL):** `[https://blog-personal-d8so.vercel.app/api/v1](https://blog-personal-d8so.vercel.app/api/v1)`
- **Documentación Interactiva de la API (Swagger):** [https://blog-personal-d8so.vercel.app/api/docs](https://blog-personal-d8so.vercel.app/api/docs)

## Sitios y rutas

| Sitio | Producción | Entorno local |
| --- | --- | --- |
| Blog técnico en Quarto | [https://blog-personal-d8so.vercel.app/](https://blog-personal-d8so.vercel.app/) | [http://127.0.0.1:8000/](http://127.0.0.1:8000/) |
| Landing Profesional | [https://blog-personal-d8so.vercel.app/portafolio/](https://blog-personal-d8so.vercel.app/portafolio/) | [http://127.0.0.1:8000/portafolio/](http://127.0.0.1:8000/portafolio/) |
| Landing de Producto · Trazo Studio | [https://blog-personal-d8so.vercel.app/producto/](https://blog-personal-d8so.vercel.app/producto/) | [http://127.0.0.1:8000/producto/](http://127.0.0.1:8000/producto/) |
| Administración · Trazo Studio | [https://blog-personal-d8so.vercel.app/admin/](https://blog-personal-d8so.vercel.app/admin/) | [http://127.0.0.1:8000/admin/](http://127.0.0.1:8000/admin/) |

El panel protege el acceso con inicio de sesión. La API del CMS está bajo `/api/v1`.

## Arquitectura

- **Quarto** genera el blog y sus páginas públicas. Las fuentes editoriales permanecen en `index.qmd` y `content/{blog,posts,proyectos}/`; el CMS no las modifica. `docs/` contiene la salida estática publicada.
- **FastAPI** sirve la API, la autenticación, el panel y las rutas públicas necesarias para las pruebas locales y el despliegue.
- **SQLite** guarda los datos locales; en Vercel, `DATABASE_URL` conecta el CMS a PostgreSQL persistente.
- **React + TypeScript**, organizado con el patrón **MVVM**, implementa Trazo Studio. Vite compila el panel en `apps/backend/admin_assets/react/`.
- Las landings `/portafolio/` y `/producto/` son páginas estáticas con su diseño propio; publicar documentos CMS no les agrega tarjetas duplicadas.

## Ejecución local

Desde la raíz del repositorio, instala las dependencias de Python y prepara el entorno si aún no existe:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Crea `.env` a partir de `.env.example` y configura credenciales administrativas locales. Inicia FastAPI con:

```powershell
python -m uvicorn apps.backend.main:app --reload --port 8000
```

Para compilar el panel React:

```powershell
cd apps/admin-cms
npm install
npm run build
```

Vite genera los archivos en `apps/backend/admin_assets/react/`. Después, vuelve a la raíz para iniciar FastAPI.

## Variables de entorno en Vercel

Configura estas variables en los ajustes del proyecto de Vercel:

| Variable | Uso |
| --- | --- |
| `CMS_ENV` | Usa `production` en el despliegue. |
| `CMS_ADMIN_USER` | Usuario administrador inicial. |
| `CMS_ADMIN_PASSWORD` | Contraseña administrativa robusta y única. |
| `CMS_SESSION_SECRET` | Secreto aleatorio largo para firmar sesiones; mantenlo privado. |
| `CMS_ORIGIN` | Origen HTTPS del despliegue, por ejemplo `https://blog-personal-d8so.vercel.app`. |
| `CMS_COOKIE_SECURE` | `true` en producción para restringir la cookie a HTTPS. |
| `DATABASE_URL` | Conexión PostgreSQL persistente; requerida por la función en Vercel. |

No publiques secretos en el repositorio ni en archivos servidos como recursos estáticos. El runtime exige PostgreSQL mediante `DATABASE_URL` en Vercel; las imágenes cargadas todavía usan filesystem y necesitan un almacén de objetos persistente si deben sobrevivir reinicios o instancias distintas.
