# Nota de vigencia

La etapa descrita debajo es histórica. La implementación actual, sin controles JSON y con editor visual y carga privada, se documenta en [editor-visual.md](editor-visual.md).

# Editor centrado en la redacción

Esta mejora modifica únicamente HTML, CSS y JavaScript privados del panel, documentación y la prueba de navegador. No modifica contratos, validadores, persistencia, autenticación, CSRF, estados ni permisos.

## Organización

La pantalla muestra título, resumen, Contenido del artículo, portada, descripción accesible, categorías y acciones de guardado/publicación. La creación comienza con un único PARAGRAPH vacío. Los botones Añadir párrafo, Añadir encabezado y Añadir código agregan bloques del modelo existente; cambiar Formato requiere confirmación si vaciaría contenido. No se convierten bloques al abrir un documento.

Detalles de la publicación agrupa author/date de la presentación y los campos generados por metadata_contract, incluido reading_time cuando la plantilla lo define. Autora y fecha conservan su valor guardado; Alessandra Beltrán se propone únicamente en artículos nuevos. Los campos necesarios al publicar no se hacen obligatorios al guardar BORRADOR; el panel abre los detalles cuando la plantilla los exige y conserva la validación del servidor.

Configuración del artículo contiene slug, content_type y template_id. La dirección propuesta se detiene al editarla manualmente. En artículos nuevos se excluyen de la selección automática las plantillas históricas reconocibles por el nombre reservado `Migración Quarto · …`, utilizado por import_content.py. No existe un atributo contractual de propósito de plantilla: esta es una selección local de interfaz, no un permiso nuevo. Si no hay plantilla de redacción compatible, se abre Configuración y se pide elegir otro tipo o revisar Plantillas. No se crea ninguna plantilla ni se cambia la predeterminada desde el editor.

Al editar se conserva siempre template_id, incluidas las plantillas de migración o las referencias de publicaciones cuya plantilla ya no está en el listado. Una plantilla renombrada deja de ser identificable como migración por este criterio de nombre; una identificación independiente del nombre necesitaría un dato de procedencia que la API actual no expone. No se altera el contrato para introducirlo en esta tarea.

## Herramientas y errores

Vista previa, revisión/archivado y compilaciones se separan del formulario. Las métricas solo aparecen para PUBLICADO o ARCHIVADO. La publicación sigue utilizando la versión guardada, su confirmación de observaciones e idempotencia; no se publican cambios no guardados.

Las opciones JSON y estilos permanecen cerradas por defecto. Los payloads heredados que no pueden representarse con controles normales se conservan, con un aviso para consultar opciones avanzadas, sin conversión automática. Los datos adicionales no descritos por la plantilla tampoco se eliminan.

Los campos obligatorios mantienen sus validaciones; al producirse un error de formulario se abren los apartados que los contienen para permitir enfocarlos. Las respuestas de error de la API permanecen visibles; sus nombres de campo se presentan con etiquetas comprensibles. Las restricciones de publicaciones inmutables se mantienen en el backend y en el panel.

## Comprobación

La prueba `tests/browser_smoke.py` usa una cuenta y SQLite temporales: creación con varios párrafos, encabezado y código; botones y selector Párrafo; guardado y reapertura; conservación de IDs, orden, datos adicionales, autora y plantilla de documentos previos. Incluye una plantilla de migración predeterminada para comprobar que la creación no la selecciona automáticamente. Verifica campos obligatorios en apartados cerrados, publicación, archivado y anchos 1440/375/320 px.
