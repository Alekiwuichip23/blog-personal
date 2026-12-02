"""Demostración local explícita. Usa solo registros de prueba; nunca archiva artículos importados."""
from datetime import date
import json

from .config import Settings
from .db import Database
from .services import CMS
from .publishing import store_presentation
from .worker import run_once
from .artifacts import latest
from .import_content import backup_database


def compile_until(database, key):
    while True:
        with database.transaction() as db:
            job=db.execute("SELECT status,error,artifact FROM builds WHERE id=?",(key,)).fetchone()
        if job["status"]=="SUCCEEDED":return job["artifact"]
        if job["status"]=="FAILED":raise RuntimeError(job["error"])
        if not run_once(database):raise RuntimeError("El trabajo está ocupado; comprueba el trabajador activo.")


def main():
    settings=Settings.from_environment();database=Database(settings.database,settings.admin_username,settings.admin_password,settings.database_url)
    backup=backup_database(database);database.initialize();cms=CMS(database,settings)
    with database.transaction() as db:
        old=db.execute("SELECT id FROM documents WHERE slug='prueba-integracion-cms'").fetchone()
        if old:
            print("La demostración ya tiene su registro conservado. Consulta var/integration-demo.json; no se repite ni modifica.");return
        template=db.execute("SELECT id FROM templates WHERE is_default=1").fetchone()[0]
        _,doc=cms.create_document(db,{"title":"Prueba de integración CMS","slug":"prueba-integracion-cms","content_type":"DEV_BLOG","template_id":template,"metadata_values":{"reading_time":1},"canvas_blocks":[{"block_type":"PARAGRAPH","order_index":1,"content_payload":{"text":"Publicación de prueba separada de los artículos reales.\n\nEste segundo párrafo comprueba los saltos de texto. <script>no ejecutar</script>"},"style_config":None},{"block_type":"CODE","order_index":2,"content_payload":{"code":"print('No se ejecuta durante la compilación')","language":"python"},"style_config":None}]})
        store_presentation(db,doc,{"author":"Alessandra Beltrán","date":date.today().isoformat(),"description":"Prueba técnica local, sin despliegue.","categories":["Pruebas del CMS"],"image":"/assets/images/sql.jpg","image_alt":"Portada SQL usada para comprobar la exportación local"})
        _,draft=cms.create_document(db,{"title":"Borrador privado de comprobación","slug":"borrador-privado-comprobacion","content_type":"DEV_BLOG","template_id":template,"metadata_values":{},"canvas_blocks":[{"block_type":"PARAGRAPH","order_index":1,"content_payload":{"text":"BORRADOR-PRIVADO-NO-EXPORTAR"},"style_config":None}]})
    actor={"id":"local-cli-demonstration"}
    _,published=cms.mutate(actor,"POST","demo/publish","integration-demo-publish",{},lambda db:cms.publish_document(db,doc["document_id"],False))
    artifact=compile_until(database,published["job_id"])
    from pathlib import Path
    assert (Path(artifact)/"posts/prueba-integracion-cms/index.html").is_file()
    assert not (Path(artifact)/"posts/borrador-privado-comprobacion/index.html").exists()
    cms.mutate(actor,"POST","demo/archive","integration-demo-archive",{},lambda db:cms.archive_document(db,doc["document_id"]))
    with database.transaction() as db:archive_job=db.execute("SELECT id FROM builds ORDER BY id DESC LIMIT 1").fetchone()[0]
    final=Path(compile_until(database,archive_job))
    assert not (final/"posts/prueba-integracion-cms/index.html").exists()
    for file in [final/"search.json",final/"sitemap.xml",final/"listings.json"]:
        text=file.read_text(encoding="utf-8")
        assert "prueba-integracion-cms" not in text and "borrador-privado-comprobacion" not in text
    assert len(list((final/"posts").glob("*/index.html")))==8
    assert (final/".nojekyll").is_file()
    report={"backup":str(backup),"published_job":published["job_id"],"archived_job":archive_job,"published_artifact":artifact,"final_artifact":str(final),"test_document":doc["document_id"],"private_draft":draft["document_id"],"result":"PUBLICADO y compilado; ARCHIVADO y excluido de página, búsqueda, sitemap y listados; ocho artículos originales conservados","deployment":"NOT_REQUESTED"}
    (database.path.parent/"integration-demo.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps(report,ensure_ascii=True,indent=2))


if __name__=="__main__":main()
