# Resultado de integración local · 22 de octubre de 2026

## Datos y recuperación

- Ocho artículos importados, sin conflictos. La segunda simulación produjo ocho UNCHANGED.
- Copia anterior a importar: `var/backups/cms-20261022T211300174132Z.sqlite3`.
- Copia anterior a vincular Inicio/Sobre mí: `var/backups/cms-20261022T211304094136Z.sqlite3`.
- Copia anterior a la demostración: `var/backups/cms-20261022T211613572965Z.sqlite3`.
- Se ejecutó PRAGMA integrity_check sobre las tres copias: resultado `ok`.
- Estado final: diez PUBLICADO (ocho artículos y dos textos LANDING_CV), un ARCHIVADO de prueba y un BORRADOR de prueba privado. No se archivó ni eliminó ningún artículo real.
- Los originales completos, fechas editoriales, autoría, categorías, código, enlaces, imágenes y rutas se conservan. Los artículos importados son inmutables; su fuente original verificada es la autoridad de exportación para las estructuras Quarto sin esquema editable confirmado.

## Compilaciones reales

Quarto disponible: 1.10.18. Cuatro trabajos terminaron SUCCEEDED en su primer intento, ejecutados por el trabajador separado con `quarto render --no-execute` en proyectos privados:

1. `01a16575-c8eb-741e-8f6e-870a049c1c62`: artículos importados.
2. `01a16575-d7c8-749f-9a73-4101acd9f8c2`: artículos más textos vinculados de Inicio y Sobre mí.
3. `01a16578-bbd5-7268-814d-dd706e497cf0`: publicación separada de prueba, presente en su artefacto.
4. `01a1657a-1338-70d8-9132-47182dbc9ff6`: prueba archivada y excluida de página, listados, búsqueda y sitemap.

Cada intento tiene manifest.json privado, SHA-256 de instantánea y huellas de archivos de salida. El informe de demostración está en `var/integration-demo.json`. El último artefacto correcto queda en:

`var/builds/01a1657a-1338-70d8-9132-47182dbc9ff6/1/source/_site/`

Se abre con el servidor de artefactos descrito en README, en http://127.0.0.1:8765/. No se realizó despliegue.

## Pruebas ejecutadas

- Suite inicial existente: 49 aprobadas antes de integrar.
- Suite ampliada final: 64 aprobadas, una advertencia de deprecación de Starlette/httpx.
- Incluye autenticación, CSRF, idempotencia, estados, plantilla congelada, PARAGRAPH, importación repetida, backups, exportación, fallos/reintentos y conservación del último artefacto correcto.
- Adaptador analítico probado con respuestas y errores simulados identificados, filtros y timeout. Ningún proveedor real configurado ni dato simulado presentado como real.
- Integración HTTP y WebSocket real en loopback: API, servicio de previsualización separado y agente explícitamente de prueba; callback técnico y escape de HTML comprobados.
- Chrome: editor con párrafos y reapertura, slug, datos adicionales, revisión no configurada, publicar/archivar, bloqueo de publicación inmutable y trabajos. Anchos 1440, 375 y 320 px sin desbordamiento.
- Chrome sobre el artefacto real: Inicio, Blog y artículo; imágenes cargadas, ocho tarjetas, filtro de categoría y restauración Todas. Anchos 1440, 375 y 320 px sin desbordamiento.
- Capturas privadas en `.quarto/cms-review/` y `.quarto/artifact-review/`.
- Comprobación sintáctica de admin.js con `node --check`.
- Comparación SHA-256 de 123 archivos originales: cero diferencias, incluidos docs/, fuentes públicas, imágenes, estilos y configuración Quarto. docs/.nojekyll y el .nojekyll del artefacto existen.
- Escaneo de salida: sin archivos privados del backend, base de datos, secretos, pruebas o materiales.

## Límites que siguen vigentes

PARAGRAPH es provisional autorizado, no extraído del PDF. La vista privada muestra bloques y no renderizado exacto Quarto. La administración del inicio se limita a su descripción y biografía; conserva el diseño estático. Proyectos continúa en Quarto por falta de tipo y esquema contractual confirmado. El agente incluido es de prueba, no experto real; métricas reales y despliegue siguen sin configurar. Las ambigüedades del diccionario y de reasignación de plantillas están documentadas en integracion-cms.md.

Git conserva archivos sin seguimiento de etapas anteriores; no se hicieron add, commit, push, merge ni despliegues. `_site/` y `docs/_site/` no se borraron.
