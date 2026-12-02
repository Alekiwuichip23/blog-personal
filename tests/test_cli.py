import secrets
import sqlite3
import sys

import pytest

from apps.backend.cli import main
from apps.backend.config import Settings


def test_create_admin_command_is_interactive_and_does_not_replace_existing(tmp_path, monkeypatch, capsys):
    path = tmp_path / "cli.sqlite3"
    monkeypatch.setenv("CMS_DATABASE", str(path))
    monkeypatch.setenv("CMS_ENV", "development")
    monkeypatch.setenv("CMS_ORIGIN", "http://127.0.0.1:8000")
    monkeypatch.setenv("CMS_COOKIE_SECURE", "false")
    monkeypatch.setattr(sys, "argv", ["cms", "create-admin", "--username", "cli-admin"])
    password = secrets.token_urlsafe(24)
    monkeypatch.setattr("getpass.getpass", lambda _: password)
    main()
    with sqlite3.connect(path) as db:
        stored = db.execute("SELECT password_hash FROM users WHERE username='cli-admin'").fetchone()[0]
        assert stored.startswith("$argon2id$") and password not in stored
        assert db.execute("SELECT count(*) FROM documents").fetchone()[0] == 0
    assert password not in capsys.readouterr().out
    with pytest.raises(SystemExit):
        main()
    with sqlite3.connect(path) as db:
        assert db.execute("SELECT password_hash FROM users WHERE username='cli-admin'").fetchone()[0] == stored


def test_database_cannot_be_configured_inside_public_output(tmp_path):
    from apps.backend.config import ROOT
    with pytest.raises(ValueError):
        Settings(database=ROOT / "docs/private.sqlite3")
