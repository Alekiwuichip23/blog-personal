"""Outbox local para el agente. No genera dictámenes ni ejecuta compilaciones."""
import argparse
import json
import time

from .config import Settings
from .db import Database
from .integrations import external_json
from .services import Problem


def run_once(database, settings, transport=None):
    with database.transaction() as db:
        db.execute("UPDATE review_tasks SET status='FAILED',error='Envío interrumpido; reintento manual disponible' WHERE status='SENDING' AND lease<?", (time.time(),))
        row = db.execute("SELECT * FROM review_tasks WHERE status='QUEUED' ORDER BY id LIMIT 1").fetchone()
        if not row: return False
        task = dict(row)
        db.execute("UPDATE review_tasks SET status='SENDING',attempts=attempts+1,lease=? WHERE id=?", (time.time()+30, task["id"]))
    try:
        if not all([settings.agent_url, settings.agent_token, settings.callback_token]):
            raise Problem(503, "AGENT_UNAVAILABLE", "Agente no configurado.")
        external_json("POST", settings.agent_url, settings.agent_token, timeout=10, transport=transport, json={"review_request_id": task["id"], "document": json.loads(task["snapshot"]), "callback_url": settings.origin + f"/api/v1/documents/{task['document_id']}/review-report"})
        with database.transaction() as db:
            db.execute("UPDATE review_tasks SET status='SENT',error=NULL WHERE id=? AND status='SENDING'", (task["id"],))
    except Problem as error:
        with database.transaction() as db:
            db.execute("UPDATE review_tasks SET status='FAILED',error=? WHERE id=? AND status='SENDING'", (error.message, task["id"]))
    return True


def main():
    parser=argparse.ArgumentParser();parser.add_argument("--once",action="store_true");args=parser.parse_args()
    settings=Settings.from_environment();database=Database(settings.database,settings.admin_username,settings.admin_password,settings.database_url);database.initialize()
    while True:
        worked=run_once(database,settings)
        if args.once: break
        if not worked: time.sleep(2)


if __name__ == "__main__": main()
