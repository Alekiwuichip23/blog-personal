from pathlib import Path
import re

ROOT = Path(__file__).resolve().parent.parent


def test_quarto_configuration_keeps_publication_and_excludes_private_resources():
    text = (ROOT / "_quarto.yml").read_text(encoding="utf-8")
    assert "output-dir: docs" in text
    assert "https://Alekiwuichip23.github.io/blog-personal/" in text
    for rule in ["!backend/**", "!tests/**", "!internal/**", "!materiales-profesor/**", "!.venv/**", "!var/**", "!.env*", "!**/*.sqlite*", "!**/*.db"]:
        assert rule in text
    assert "/admin" not in text and "/admin" not in (ROOT / "index.qmd").read_text(encoding="utf-8")


def test_generated_output_contains_no_private_files():
    output = ROOT / "docs"
    assert (output / ".nojekyll").exists()
    for path in output.rglob("*"):
        if not path.is_file():
            continue
        relative = path.relative_to(output)
        assert not set(relative.parts).intersection({"backend", "tests", "internal", "materiales-profesor", ".venv", "var", "admin_views", "admin_assets"}),relative
        assert path.suffix.lower() not in {".sqlite", ".sqlite3", ".db", ".py", ".pdf"},relative
        assert not path.name.startswith(".env"),relative
    for name in ["search.json", "sitemap.xml"]:
        assert "/admin" not in (output / name).read_text(encoding="utf-8")
    assert len(list((output / "posts").glob("*/index.html"))) == 8
    assert len(list((output / "proyectos").glob("*.html"))) == 4
