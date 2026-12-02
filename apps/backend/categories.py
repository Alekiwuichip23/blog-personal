"""Categorías editoriales compartidas, tomadas de las fuentes Quarto existentes."""
import re
import unicodedata
import yaml
from .config import ROOT


def key(value):
    return unicodedata.normalize('NFC', ' '.join(value.split())).casefold()


def catalog(root=ROOT):
    names = {}
    for path in sorted((root / 'content/posts').glob('*/index.qmd')):
        source = path.read_text(encoding='utf-8')
        header = re.match(r'^---\s*\n(.*?)\n---', source, re.S)
        if header:
            for value in (yaml.safe_load(header[1]) or {}).get('categories', []):
                names.setdefault(key(value), ' '.join(value.split()))
    return sorted(names.values(), key=key)


def normalize(values, root=ROOT):
    known = {key(value): value for value in catalog(root)}
    result, seen = [], set()
    for value in values:
        identity = key(value)
        if identity and identity not in seen:
            result.append(known.get(identity, ' '.join(value.split())))
            seen.add(identity)
    return result
