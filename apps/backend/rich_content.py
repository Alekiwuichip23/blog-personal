"""Extensión local RICH_TEXT: HTML limitado, nunca código Quarto ejecutable."""
import re
from html.parser import HTMLParser
from urllib.parse import urlsplit
import nh3

TAGS = set('p br strong b em i h2 h3 h4 ul ol li a table thead tbody tfoot tr th td caption pre code blockquote img'.split())

def attribute(tag, name, value):
    if tag == 'img' and name == 'src':
        return value if re.fullmatch(r'/assets/images/[A-Za-z0-9_.-]+|/media/[a-f0-9]{32}\.(?:png|jpg|webp)', value) else None
    if tag == 'a' and name == 'href':
        return value if urlsplit(value).scheme in {'https', 'http', 'mailto'} and not value.startswith('//') else None
    if name in {'colspan', 'rowspan'}:
        return value if value.isdigit() and 1 <= int(value) <= 100 else None
    return value

def sanitize(value):
    return nh3.clean(value, tags=TAGS, attributes={'a': {'href', 'title'}, 'img': {'src', 'alt'}, 'td': {'colspan', 'rowspan'}, 'th': {'colspan', 'rowspan'}}, attribute_filter=attribute, url_schemes={'http', 'https', 'mailto'}, clean_content_tags={'script', 'style', 'iframe', 'object'}, link_rel='noopener noreferrer')

def textual(block):
    from html import unescape
    payload = block['content_payload']
    if block['block_type'] == 'RICH_TEXT':
        return unescape(nh3.clean(payload.get('html', ''), tags=set())).strip()
    value = payload.get('text', '')
    return value.strip() if isinstance(value, str) else ''

class Images(HTMLParser):
    def __init__(self, value):
        super().__init__(); self.paths = set(); self.feed(value)
    def handle_starttag(self, tag, attrs):
        if tag == 'img':
            src = dict(attrs).get('src', '')
            if src: self.paths.add(src)
