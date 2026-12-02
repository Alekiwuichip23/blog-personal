# Redacción visual y medios — extensión local, 28 de octubre de 2026

## Inspección y alcance

Se revisaron el estado de Git y los cambios preexistentes, resumen.md, README, contrato-cms.md, integracion-cms.md, editor-redaccion.md y el PDF Especificacion_API_CMS_Core_v1 completo mediante extracción. No se encontró AGENTS.md en el proyecto. Se conservan FastAPI, SQLite, autenticación, Jinja2, bloques con UUID y orden, exportador y trabajador separado. No se migraron datos ni se modificaron fuentes públicas o docs/.

Los bloqueos por PUBLICADO inmutable, ARCHIVADO terminal, datos de presentación fijados al publicar y atributos inmutables de plantilla son reglas existentes; no se eliminaron. La autorización sigue exigiendo administradora. Antes faltaban la carga de archivos y un formato enriquecido serializable: eran funciones no implementadas. El JSON en opciones avanzadas era una limitación del editor, no una obligación contractual. La eliminación de plantillas con documentos continúa bloqueada por la política pendiente existente. El agente, las métricas y la vista externa siguen mostrando su disponibilidad real.

## Extensiones respecto al PDF

- `RICH_TEXT`, aislado en block_extensions.py, schemas.py y rich_content.py, usa `content_payload: {html: string}`. Es una extensión local solicitada, no un tipo atribuido al profesor. Los párrafos anteriores permanecen PARAGRAPH al abrirlos y al guardarlos sin editar; una edición visual cambia solo ese bloque a RICH_TEXT conservando su ID, posición y estilos. HEADING, CODE y la edición de textos vinculados LANDING_CV se conservan. No hay conversión masiva.
- POST `/api/v1/media`: multipart `file`, sesión administrativa y CSRF. Máximo 8 MiB de archivo y 25 megapíxeles; Pillow verifica y decodifica el formato real JPEG/PNG/WebP. Reescritura sin metadatos anexos, nombre UUID aleatorio y creación exclusiva. No acepta SVG nuevo. La extensión y el nombre proporcionados por el navegador no determinan el formato.
- GET `/api/v1/images` incluye archivos originales y cargas privadas. GET `/admin/media/{nombre}` y `/admin/image/{nombre}` sirven vistas privadas autenticadas. Los documentos conservan referencias `/media/{nombre}`; nunca rutas de la computadora. Los archivos residen en `media/` junto a SQLite (normalmente `var/media/`), no en assets/.
- GET `/api/v1/documents/{id}/original` entrega a la administradora la copia original y su ruta. El navegador genera una lectura aproximada con markdown-it y DOMPurify, sin guardar la conversión. El artefacto Quarto sigue siendo la referencia exacta. Las fuentes y hashes originales permanecen intactos.

No se cambian `/api/v1/documents`, `/api/v1/templates`, estados o plantilla congelada. No hay migración de esquema. El POST de medios crea un recurso nuevo por petición: no comparte la idempotencia de las mutaciones contractuales.

## Dependencias y política de contenido

TinyMCE Community 8.10.1 se distribuye localmente en admin_assets/vendor, con licencia y avisos originales. Utiliza modo GPL, sin claves, nube ni plugins premium. Se eligió por la edición y serialización probadas de formato, tablas, enlaces e imágenes. Antes de distribuir una versión cerrada debe resolverse su compatibilidad con GPL. Documentación oficial: https://www.tiny.cloud/docs/tinymce/latest/license-key/ .

markdown-it 14.1.0 y DOMPurify 3.3.1 se sirven localmente para lectura de importados. Los encabezados de sus archivos conservan avisos de licencia. Pillow 13.0.0 valida imágenes y nh3 0.3.7 sanea el HTML en el servidor; versiones Python fijadas en requirements.txt. El uso cotidiano no requiere internet para cargar estas bibliotecas.

La política del servidor permite párrafos, negrita/cursiva, encabezados h2–h4, listas, enlaces, tablas, citas, imágenes y código textual. Solo admite href HTTP/HTTPS/mailto, imágenes con rutas locales admitidas, alt, title y spans de tabla limitados. Elimina scripts, estilos, iframes, objetos, eventos y atributos arbitrarios. Se aplica al guardar y otra vez al exportar. El HTML editorial sale en un bloque raw HTML con cerca de longitud segura; no se interpreta como YAML, shortcode o celda ejecutable. El trabajador conserva `--no-execute`.

El exportador copia únicamente las cargas referenciadas por publicaciones de la instantánea. Una carga sin uso o utilizada solo en borradores no entra al artefacto. Los assets originales continúan siendo recursos públicos existentes. Las rutas del cuerpo y portada se convierten en relativas al artículo; funcionan en raíz y bajo /blog-personal/. Si una imagen ya aparece en el cuerpo no se añade de nuevo como portada. Quitar una referencia no borra archivos compartidos; la limpieza de huérfanos queda pendiente.

## Uso

1. Artículos → Crear borrador. Completar título y resumen; escribir en el editor visual. Usar formato, listas, enlace o tabla en su barra. Añadir encabezados y código con los botones de bloques. Subir/Bajar conserva la secuencia de bloques.
2. En el contenido, Elegir imagen abre la biblioteca. En Portada hay botones separados Subir imagen y Elegir de la biblioteca. Subir imagen abre el selector de la computadora; después de subir, describirla y pulsar Usar imagen. Para quitar portada usar Quitar portada; para quitar una imagen del cuerpo seleccionarla en el editor y borrarla. Su sustitución se guarda con el artículo. Las categorías se seleccionan con casillas del catálogo compartido de fuentes Quarto.
3. Guardar y reabrir. Los metadatos y estilos no visibles se conservan automáticamente. Los campos numéricos de publicación siguen siendo controles normales. Plantillas permite gestionar campos INT y obligatoriedad; conserva el diseño existente y avisa que su composición personalizada no está implementada.
4. Vista previa usa el servicio separado previamente configurado; no simula su disponibilidad. Publicar fija el estado editorial y encola el trabajo. Estado de publicación muestra la compilación local. Iniciar el servidor de artefactos y abrir el artículo para comprobar el Quarto definitivo. Esto no despliega en internet.

## Verificación

La corrección posterior basada en reproducción del servidor antiguo está al principio de resumen.md: comprobación de versiones en `/admin/editor-status`, formulario inicialmente oculto/deshabilitado, consulta independiente de publicaciones bloqueadas, errores recuperables y aviso al salir sin guardar. Reiniciar la API es necesario al actualizar rutas Python; servir JS nuevo no recarga esas rutas automáticamente.

`tests/test_visual_media.py` comprueba autenticación, CSRF, rechazo de contenido falso y exceso de tamaño, persistencia, saneamiento, roundtrip con IDs y estilos, cambio de portada, compilación Quarto real y exclusión de medios privados sin uso.

`tests/browser_smoke.py` usa cuenta, base y cargas temporales. Chrome llena el selector de archivos real mediante DevTools; comprueba contenido enriquecido, tabla, imagen sin errores, código, reapertura y conservación de IDs y contenido. Comprueba anchos 1440/375/320 y abre el artefacto bajo raíz y /blog-personal/. Las capturas quedan en `.quarto/cms-review/`.

La suite preexistente conserva pruebas de importaciones, hashes, exportación original, estados y seguridad. Resultado y comandos concretos de esta entrega en resumen.md.

## Pendientes

Entrega: confirmar con el profesor las extensiones y el diccionario truncado; revisar visualmente la lectura aproximada de estructuras Quarto especiales; validar el servicio de vista externo con la configuración de la entrega. La lectura de importados no permite guardar una conversión parcial.

Producción: política de licencia de la distribución, límites/cuotas globales de almacenamiento y limpieza segura de huérfanos, respaldo conjunto de SQLite y medios, despliegue autorizado, HTTPS y servicios externos reales. La auditoría previa sobre concurrencia del trabajador y de guardados sigue siendo trabajo separado; este cambio no la declara resuelta. Se corrigió la recuperación del ID al fallar el segundo paso del guardado de un documento nuevo.
