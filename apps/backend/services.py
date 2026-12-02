import base64
import hashlib
import json
import sqlite3
import time
from uuid import UUID

from .db import identifier, now


class Problem(Exception):
    def __init__(self, status, code, message):
        self.status, self.code, self.message = status, code, message


def load(db, table, key):
    # table solo procede de constantes internas, nunca de entradas HTTP.
    row = db.execute(f"SELECT data FROM {table} WHERE id=?", (key,)).fetchone()
    if row is None:
        raise Problem(404, "NOT_FOUND", "El recurso no existe.")
    return json.loads(row["data"])


def save_template(db, item):
    db.execute("UPDATE templates SET name=?,site_id=?,is_default=?,data=? WHERE id=?", (item["name"], item.get("site_id", "site-blog"), int(item["is_default"]), json.dumps(item), item["template_id"]))


def save_document(db, item):
    db.execute("UPDATE documents SET slug=?,site_id=?,status=?,template_id=?,data=? WHERE id=?", (item["slug"], item.get("site_id", "site-blog"), item["status"], item["template_id"], json.dumps(item), item["document_id"]))


def promote(db, key):
    template = load(db, "templates", key)
    for row in db.execute("SELECT data FROM templates WHERE is_default=1 AND site_id=?", (template.get("site_id", "site-blog"),)).fetchall():
        item = json.loads(row["data"])
        item["is_default"] = False
        save_template(db, item)
    item = load(db, "templates", key)
    item["is_default"] = True
    save_template(db, item)


class CMS:
    def __init__(self, database, settings=None):
        self.database, self.settings = database, settings

    def mutate(self, actor, method, path, key, payload, operation, ttl=86400):
        if not key or not key.strip() or len(key) > 200:
            raise Problem(400, "IDEMPOTENCY_KEY_REQUIRED", "Envía Idempotency-Key (1–200 caracteres).")
        try:
            encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), allow_nan=False)
        except (ValueError, TypeError):
            raise Problem(422, "INVALID_JSON", "El contenido debe ser JSON finito.")
        digest = hashlib.sha256(encoded.encode()).hexdigest()
        scope = f"{actor['id']}:{method}:{path}"
        try:
            with self.database.transaction() as db:
                db.execute("DELETE FROM idempotency WHERE expires<=?", (time.time(),))
                previous = db.execute("SELECT * FROM idempotency WHERE scope=? AND key=?", (scope, key)).fetchone()
                if previous:
                    if previous["digest"] != digest:
                        raise Problem(409, "IDEMPOTENCY_CONFLICT", "La clave ya se utilizó con otro contenido.")
                    return previous["status"], json.loads(previous["response"])
                status, response = operation(db)
                db.execute("INSERT INTO idempotency VALUES(?,?,?,?,?,?)", (scope, key, digest, status, json.dumps(response), time.time() + ttl))
                return status, response
        except sqlite3.IntegrityError:
            raise Problem(409, "DUPLICATE", "El nombre o slug ya está registrado.")

    def listing(self, table, cursor, limit, filters):
        marker = ""
        if cursor:
            try:
                marker = base64.urlsafe_b64decode(cursor.encode()).decode()
                if UUID(marker).version != 7:
                    raise ValueError()
            except (ValueError, UnicodeError):
                raise Problem(422, "INVALID_CURSOR", "El cursor no es válido.")
        with self.database.transaction() as db:
            rows = db.execute(f"SELECT data FROM {table} WHERE id>? ORDER BY id", (marker,)).fetchall()
            items = [json.loads(row["data"]) for row in rows]
            items = [item for item in items if all(value is None or item.get(field) == value for field, value in filters.items())]
            selected = items[:limit]
            field = "template_id" if table == "templates" else "document_id"
            next_cursor = base64.urlsafe_b64encode(selected[-1][field].encode()).decode() if len(items) > limit else None
            return {"items": selected, "next_cursor": next_cursor}

    def document(self, key):
        with self.database.transaction() as db:
            return load(db, "documents", key)

    def create_template(self, db, values):
        site_id = values.get("site_id", "site-blog")
        site = db.execute("SELECT site_type FROM sites WHERE id=? AND is_active=1", (site_id,)).fetchone()
        if site and site["site_type"] != values["target_type"] and site_id == "site-blog":
            matching_site = db.execute("SELECT id,site_type FROM sites WHERE site_type=? AND is_active=1 ORDER BY id LIMIT 1", (values["target_type"],)).fetchone()
            if matching_site:
                site_id, site = matching_site["id"], matching_site
        if not site:
            raise Problem(422, "INVALID_SITE", "El sitio no existe o está inactivo.")
        if site["site_type"] != values["target_type"]:
            raise Problem(422, "TEMPLATE_SITE_TYPE_MISMATCH", "target_type debe coincidir con el tipo del sitio.")
        values = {**values, "site_id": site_id}
        item = {**values, "template_id": identifier(), "created_at": now()}
        make_default = item["is_default"]
        item["is_default"] = False
        db.execute("INSERT INTO templates VALUES(?,?,?,?,?)", (item["template_id"], item["name"], item.get("site_id", "site-blog"), 0, json.dumps(item)))
        if make_default:
            promote(db, item["template_id"])
        return 201, load(db, "templates", item["template_id"])

    def update_template(self, db, key, values):
        item = load(db, "templates", key)
        if values.get("site_id", item.get("site_id", "site-blog")) != item.get("site_id", "site-blog"):
            raise Problem(409, "IMMUTABLE_SITE", "El sitio de una plantilla es inmutable.")
        for field in ["target_type", "allow_published_edit"]:
            if field in values and values[field] != item[field]:
                raise Problem(409, "IMMUTABLE_FIELD", f"{field} es inmutable.")
        if item["is_default"] and not values["is_default"]:
            raise Problem(422, "DEFAULT_REQUIRED", "Promueve otra plantilla antes de retirar la predeterminada.")
        if values["is_default"] and not item["is_default"]:
            promote(db, key)
        item.update({k: v for k, v in values.items() if k not in ["target_type", "allow_published_edit"]})
        save_template(db, item)
        return 200, item

    def delete_template(self, db, key, fallback):
        item = load(db, "templates", key)
        remaining = [json.loads(row["data"]) for row in db.execute("SELECT data FROM templates WHERE id!=? AND site_id=? ORDER BY id DESC", (key, item.get("site_id", "site-blog")))]
        if not remaining:
            raise Problem(409, "LAST_TEMPLATE", "No se puede eliminar la última plantilla.")
        if fallback and not any(t["template_id"] == fallback for t in remaining):
            raise Problem(422, "INVALID_FALLBACK", "La plantilla de reemplazo no existe o es la eliminada.")
        affected = [json.loads(row["data"]) for row in db.execute("SELECT data FROM documents WHERE template_id=? AND status IN ('BORRADOR','EN_REVISION')", (key,))]
        # El PDF no resuelve reasignaciones entre tipos distintos: no se alteran documentos.
        if affected:
            raise Problem(409, "REASSIGNMENT_PENDING", "La reasignación de documentos requiere aclarar la política de compatibilidad del contrato. No se eliminó ni cambió ningún documento.")
        replacement = remaining[0] if not fallback or item["is_default"] else next(t for t in remaining if t["template_id"] == fallback)
        if not fallback or item["is_default"]:
            promote(db, replacement["template_id"])
        db.execute("DELETE FROM templates WHERE id=?", (key,))
        return 200, {"deleted_template_id": key, "reassigned_drafts_count": 0, "active_fallback_template_id": replacement["template_id"], "site_id": item.get("site_id", "site-blog")}

    def compatible_template(self, db, key, content_type, site_id="site-blog"):
        row = db.execute("SELECT data FROM templates WHERE id=?", (key,)).fetchone()
        if not row:
            raise Problem(422, "INVALID_TEMPLATE", "La plantilla no existe.")
        template = json.loads(row["data"])
        if template.get("site_id", "site-blog") != site_id:
            raise Problem(422, "TEMPLATE_SITE_MISMATCH", "La plantilla debe pertenecer al mismo sitio que el documento.")
        if template["target_type"] != content_type:
            raise Problem(422, "TEMPLATE_TYPE_MISMATCH", "target_type no coincide con content_type.")
        return template

    def blocks(self, values, previous=None):
        previous_ids = {b["block_id"] for b in (previous or [])}
        seen = set()
        result = []
        for block in values:
            block = dict(block)
            key = block.pop("block_id", None)
            if key and (key not in previous_ids or key in seen):
                raise Problem(422, "INVALID_BLOCK_ID", "El block_id no pertenece al documento o está repetido.")
            block["block_id"] = key or identifier()
            seen.add(block["block_id"])
            result.append(block)
        return result

    def create_document(self, db, values):
        requested_site = values.get("site_id", "site-blog")
        template_row = db.execute("SELECT data FROM templates WHERE id=?", (values["template_id"],)).fetchone()
        template_site = json.loads(template_row["data"]).get("site_id", "site-blog") if template_row else None
        if requested_site == "site-blog" and values["content_type"] != "DEV_BLOG" and template_site:
            requested_site = template_site
        values = {**values, "site_id": requested_site}
        site = db.execute("SELECT 1 FROM sites WHERE id=? AND is_active=1", (requested_site,)).fetchone()
        if not site:
            raise Problem(422, "INVALID_SITE", "El sitio no existe o está inactivo.")
        self.compatible_template(db, values["template_id"], values["content_type"], values["site_id"])
        item = {**values, "document_id": identifier(), "status": "BORRADOR", "frozen_template": None,
                "canvas_blocks": self.blocks(values["canvas_blocks"]), "latest_review": None,
                "updated_at": now(), "published_at": None}
        db.execute("INSERT INTO documents VALUES(?,?,?,?,?,?)", (item["document_id"], item["slug"], item["site_id"], item["status"], item["template_id"], json.dumps(item)))
        return 201, item

    def update_document(self, db, key, values):
        item = load(db, "documents", key)
        if values.get("site_id", item.get("site_id", "site-blog")) != item.get("site_id", "site-blog"):
            raise Problem(409, "IMMUTABLE_SITE", "El sitio de un documento es inmutable.")
        if item["status"] == "ARCHIVADO":
            raise Problem(409, "ARCHIVED", "ARCHIVADO es terminal e inmutable.")
        requested_slug = values.get("slug", item["slug"])
        collision = db.execute("SELECT id FROM documents WHERE site_id=? AND slug=? AND id!=?", (item.get("site_id", "site-blog"), requested_slug, key)).fetchone()
        if collision:
            suffix = item["document_id"].replace("-", "")[-8:]
            base = requested_slug[: max(1, 190 - len(suffix))].rstrip("-")
            candidate = f"{base}-{suffix}"
            counter = 2
            while db.execute("SELECT 1 FROM documents WHERE site_id=? AND slug=? AND id!=?", (item.get("site_id", "site-blog"), candidate, key)).fetchone():
                candidate = f"{base}-{suffix}-{counter}"
                counter += 1
            values = {**values, "slug": candidate}
        if item["status"] == "PUBLICADO":
            if not (item.get("frozen_template") or {}).get("allow_published_edit"):
                raise Problem(409, "PUBLISHED_IMMUTABLE", "Este artículo ya está publicado y no admite cambios.")
            if values.get("template_id", item["template_id"]) != item["template_id"]:
                raise Problem(409, "FROZEN_TEMPLATE", "Una publicación conserva su plantilla congelada.")
            self.publication_validation({**item, **values}, item["frozen_template"])
            from .publishing import enqueue, validate_binding
            values = dict(values)
            values["canvas_blocks"] = self.blocks(values["canvas_blocks"], item["canvas_blocks"])
            item.update(values, updated_at=now())
            validate_binding(db, item)
            save_document(db, item)
            job_id = enqueue(db)
            return 200, {"document_id": key, "status": "PUBLICADO", "updated_at": item["updated_at"], "recompilation_triggered": True, "job_id": job_id, "site_id": item.get("site_id", "site-blog")}
        template_id = values.get("template_id", item["template_id"])
        self.compatible_template(db, template_id, item["content_type"], item.get("site_id", "site-blog"))
        values = dict(values)
        values["canvas_blocks"] = self.blocks(values["canvas_blocks"], item["canvas_blocks"])
        item.update(values)
        item.update(status="BORRADOR", updated_at=now())
        db.execute("UPDATE review_tasks SET status='STALE' WHERE document_id=? AND status IN ('QUEUED','SENT','FAILED')", (key,))
        save_document(db, item)
        return 200, {"document_id": key, "status": item["status"], "updated_at": item["updated_at"], "recompilation_triggered": False, "site_id": item.get("site_id", "site-blog")}

    def delete_document(self, db, key):
        item = load(db, "documents", key)
        if item["status"] in {"PUBLICADO", "ARCHIVADO"}:
            raise Problem(409, "HISTORICAL_DOCUMENT", "No se pueden eliminar físicamente publicaciones activas ni históricas.")
        db.execute("DELETE FROM documents WHERE id=?", (key,))
        return 204, None

    def archive_document(self, db, key):
        item = load(db, "documents", key)
        if item["status"] != "PUBLICADO":
            raise Problem(409, "INVALID_STATE", "Solo se puede archivar un documento PUBLICADO.")
        item.update(status="ARCHIVADO", updated_at=now())
        save_document(db, item)
        from .publishing import enqueue
        enqueue(db)
        return 200, {"document_id": key, "status": "ARCHIVADO", "updated_at": item["updated_at"], "site_id": item.get("site_id", "site-blog")}

    def publish_document(self, db, key, override):
        from .publishing import enqueue, validate_binding
        item = load(db, "documents", key)
        if item["status"] not in {"BORRADOR", "EN_REVISION"}:
            raise Problem(409, "INVALID_STATE", "Solo se publica desde BORRADOR o EN_REVISION.")
        template = self.compatible_template(db, item["template_id"], item["content_type"], item.get("site_id", "site-blog"))
        self.publication_validation(item, template)
        validate_binding(db, item)
        if (item.get("latest_review") or {}).get("findings") and not override:
            raise Problem(409, "REVIEW_CONFIRMATION", "Hay observaciones: confirma expresamente la publicación con ellas.")
        item.update(status="PUBLICADO", published_at=now(), updated_at=now(), frozen_template={key: template[key] for key in ["layout_structure", "metadata_contract", "allow_published_edit"]})
        save_document(db, item)
        job_id = enqueue(db)
        return 202, {"document_id": key, "status": "PUBLICADO", "frozen_template": item["frozen_template"], "published_at": item["published_at"], "job_id": job_id, "compilation": "QUEUED", "deployment": "NOT_REQUESTED", "site_id": item.get("site_id", "site-blog")}

    def submit_review(self, db, key):
        item = load(db, "documents", key)
        if item["status"] != "BORRADOR":
            raise Problem(409, "INVALID_STATE", "La revisión requiere BORRADOR.")
        from .rich_content import textual
        if not any(textual(b) for b in item["canvas_blocks"]):
            raise Problem(422, "TEXT_REQUIRED", "El lienzo necesita contenido textual.")
        if not self.settings or not all([self.settings.agent_url, self.settings.agent_token, self.settings.callback_token]):
            raise Problem(503, "AGENT_UNAVAILABLE", "Agente de revisión no configurado.")
        item.update(status="EN_REVISION", latest_review=None, updated_at=now())
        save_document(db, item)
        task = identifier()
        db.execute("INSERT INTO review_tasks(id,document_id,revision,snapshot,status,attempts) VALUES(?,?,?,?,'QUEUED',0)", (task, key, item["updated_at"], json.dumps(item)))
        return 202, {"document_id": key, "status": "EN_REVISION", "latest_review": None, "review_request_id": task, "site_id": item.get("site_id", "site-blog")}

    def review_report(self, db, key, task_id, values):
        item = load(db, "documents", key)
        task = db.execute("SELECT * FROM review_tasks WHERE id=? AND document_id=?", (task_id, key)).fetchone()
        if item["status"] != "EN_REVISION" or not task or task["status"] not in {"QUEUED", "SENDING", "SENT"} or task["revision"] != item["updated_at"]:
            raise Problem(409, "STALE_REVIEW", "La revisión no corresponde al documento en revisión actual.")
        item.update(latest_review=values, updated_at=now())
        save_document(db, item)
        db.execute("UPDATE review_tasks SET status='DONE' WHERE id=?", (task_id,))
        return 200, {"document_id": key, "status": "EN_REVISION", "report_id": values["report_id"], "updated_at": item["updated_at"]}

    def publication_validation(self, item, template):
        values = item.get("metadata_values") or {}
        for rule in template["metadata_contract"]:
            field = rule["field_key"]
            if rule["is_required"] and field not in values:
                raise Problem(422, "REQUIRED_METADATA", f"Falta el metadato obligatorio: {field}.")
            if field in values and (rule["expected_type"] != "INT" or type(values[field]) is not int):
                raise Problem(422, "INVALID_METADATA", f"El metadato {field} no cumple el tipo INT.")

    def sites(self):
        with self.database.transaction() as db:
            return [dict(row) | {"is_active": bool(row["is_active"])} for row in db.execute("SELECT * FROM sites ORDER BY created_at,id")]

    def create_site(self, db, values):
        item = {**values, "id": identifier(), "created_at": now()}
        db.execute("INSERT INTO sites(id,slug,name,site_type,domain,color,is_active,created_at) VALUES(?,?,?,?,?,?,?,?)", (item["id"], item["slug"], item["name"], item["site_type"], item.get("domain"), item.get("color"), int(item.get("is_active", True)), item["created_at"]))
        item["is_active"] = bool(item.get("is_active", True))
        return 201, item

    def dashboard_summary(self, site_id=None, period="7d"):
        from datetime import date, timedelta
        days = {"7d": 7, "30d": 30, "90d": 90}[period]
        start = (date.today() - timedelta(days=days-1)).isoformat()
        with self.database.transaction() as db:
            site_params = [site_id] if site_id else []
            site_where = "WHERE is_active=1" + (" AND id=?" if site_id else "")
            sites = [dict(row) for row in db.execute(f"SELECT * FROM sites {site_where} ORDER BY created_at,id", site_params)]
            ids = [site["id"] for site in sites]
            stats = []
            for site in sites:
                row = db.execute("SELECT COALESCE(SUM(views),0) views,COALESCE(SUM(unique_visitors),0) unique_visitors,COALESCE(SUM(avg_dwell_time_sec*views),0) dwell_weight FROM metric_snapshots WHERE site_id=? AND date>=?", (site["id"], start)).fetchone()
                views, uniques = row["views"], row["unique_visitors"]
                stats.append({"site_id": site["id"], "name": site["name"], "slug": site["slug"], "color": site["color"], "visits": views, "unique_visitors": uniques, "avg_retention_minutes": round(row["dwell_weight"] / views / 60, 2) if views else 0.0, "proportion_pct": 0.0})
            total_views = sum(entry["visits"] for entry in stats)
            for entry in stats:
                entry["proportion_pct"] = round(entry["visits"] * 100 / total_views, 2) if total_views else 0.0
            ranking = []
            if ids:
                placeholders = ",".join("?" for _ in ids)
                docs = db.execute(f"SELECT d.id,d.data,d.site_id,COALESCE(SUM(m.views),0) views,COALESCE(SUM(m.avg_dwell_time_sec*m.views),0) dwell FROM documents d LEFT JOIN metric_snapshots m ON m.document_id=d.id AND m.date>=? WHERE d.site_id IN ({placeholders}) GROUP BY d.id", [start, *ids]).fetchall()
                for row in docs:
                    doc = json.loads(row["data"])
                    ranking.append({"document_id": row["id"], "site_id": row["site_id"], "title": doc["title"], "slug": doc["slug"], "views": row["views"], "retention_minutes": round(row["dwell"] / row["views"] / 60, 2) if row["views"] else 0.0})
                ranking.sort(key=lambda item: item["views"], reverse=True)
            history = []
            for site in sites:
                rows = db.execute("SELECT date,SUM(views) views,SUM(unique_visitors) unique_visitors FROM metric_snapshots WHERE site_id=? AND date>=? GROUP BY date ORDER BY date", (site["id"], start)).fetchall()
                history.append({"site_id": site["id"], "name": site["name"], "items": [dict(row) for row in rows]})
            return {"period": period, "totals": {"visits": total_views, "unique_visitors": sum(entry["unique_visitors"] for entry in stats), "avg_retention_minutes": round(sum(entry["avg_retention_minutes"] * entry["visits"] for entry in stats) / total_views, 2) if total_views else 0.0, "sites_count": len(stats)}, "sites": stats, "ranking": ranking, "history": history}

