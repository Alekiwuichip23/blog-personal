import io
from pathlib import Path
from PIL import Image
from apps.backend.rich_content import sanitize
from apps.backend.worker import run_once
from conftest import mutation, draft_data, default_id


def picture():
    data = io.BytesIO(); Image.new('RGB', (20, 20), 'green').save(data, 'PNG')
    return data.getvalue()


def test_media_security(setup, authenticated):
    app, client, headers, settings = authenticated
    assert client.post('/api/v1/media', files={'file': ('x.png', picture())}).status_code == 403
    for data in [b'<svg onload="alert(1)"></svg>', b'not an image']:
        assert client.post('/api/v1/media', files={'file': ('x.png', data)}, headers=headers).status_code == 422
    assert client.post('/api/v1/media', files={'file': ('x.png', b'x' * (8*1024*1024+1))}, headers=headers).status_code == 413
    uploaded = client.post('/api/v1/media', files={'file': ('../../x.exe', picture())}, headers=headers)
    assert uploaded.status_code == 200, uploaded.text
    value = uploaded.json()
    assert client.get(value['url']).content == picture()
    assert client.get(value['path']).status_code == 404
    client.cookies.clear()
    assert client.post('/api/v1/media', files={'file': ('x.png', picture())}).status_code == 401
    assert client.get(value['url'], follow_redirects=False).status_code == 303


def test_rich_roundtrip_and_real_compilation(authenticated):
    app, client, headers, settings = authenticated
    upload = lambda: client.post('/api/v1/media', files={'file': ('photo.png', picture())}, headers=headers).json()['path']
    image, private = upload(), upload()
    rich = '<p>Texto <strong>negrita</strong> y <em>cursiva</em></p><h2>Título</h2><ul><li>Lista</li></ul><p><a href="https://example.org">Enlace</a></p><table><tbody><tr><td>Celda</td></tr></tbody></table><img src="'+image+'" alt="Prueba verde"><script>alert(1)</script>'
    blocks = [{'block_type':'RICH_TEXT','order_index':1,'content_payload':{'html':rich},'style_config':{'alignment':'center'}}, {'block_type':'CODE','order_index':2,'content_payload':{'code':'print("hola")','language':'python'}}]
    response = mutation(client,'POST','/api/v1/documents',draft_data(default_id(client),canvas_blocks=blocks),headers)
    assert response.status_code == 201, response.text
    key = response.json()['document_id']; url = f'/api/v1/documents/{key}'
    doc = client.get(url).json(); first = doc['canvas_blocks'][0]
    assert '<script' not in first['content_payload']['html']
    values = {k:doc[k] for k in ['title','slug','template_id','metadata_values','canvas_blocks']}
    assert mutation(client,'PUT',url,values,headers).status_code == 200
    assert client.get(url).json()['canvas_blocks'] == doc['canvas_blocks']
    profile = {'author':'Autora','description':'Prueba','date':'2026-10-28','categories':[' desarrollo WEB ', 'Desarrollo web'],'image':private,'image_alt':'Portada'}
    assert mutation(client,'PUT',url+'/presentation',profile,headers).status_code == 200
    assert client.get(url+'/presentation').json()['categories'] == ['Desarrollo web']
    profile['image'] = image
    assert mutation(client,'PUT',url+'/presentation',profile,headers).status_code == 200
    assert mutation(client,'POST',url+'/publish',{},headers).status_code == 202
    run_once(app.state.database)
    job = client.get('/api/v1/builds').json()['items'][0]
    assert job['status'] == 'SUCCEEDED', job
    artifact = Path(job['artifact']); page = (artifact/'posts/borrador-prueba/index.html').read_text(encoding='utf8')
    assert '<strong>negrita</strong>' in page and '<table' in page and 'print' in page
    assert (artifact/image.lstrip('/')).is_file()
    assert not (artifact/private.lstrip('/')).exists()
    assert page.count('alt="Prueba verde"') == 1
    assert '/admin/media/' not in page
    assert '../../media/' in page  # Resuelve tanto bajo / como bajo /blog-personal/.
    listing = (artifact/'blog/index.html').read_text(encoding='utf8')
    assert 'borrador-prueba/index.html' in listing and 'Desarrollo web' in listing


def test_sanitizer():
    output = sanitize('<p onclick="x()">Hola</p><img src="https://evil.test/x" onerror="x()"><a href="javascript:alert(1)">x</a><iframe>bad</iframe>')
    assert all(value not in output for value in ['onclick', 'onerror', 'javascript:', 'evil.test', 'iframe'])


def test_separate_preview_rich(monkeypatch):
    from fastapi.testclient import TestClient
    from apps.backend.preview_service import app
    monkeypatch.setenv('CMS_PREVIEW_TOKEN', 'temporary-preview-test')
    canvas = {'canvas_blocks': [{'block_type': 'RICH_TEXT', 'order_index': 1, 'content_payload': {'html': '<p><strong>Vista</strong></p><table><tr><td>Celda</td></tr></table><img src="/media/' + 'a'*32 + '.png" alt="Verde">'}}]}
    with TestClient(app) as client:
        assert client.post('/render', json=canvas).status_code == 401
        result = client.post('/render', json=canvas, headers={'Authorization': 'Bearer temporary-preview-test'})
        assert result.status_code == 200
        assert '<strong>Vista</strong>' in result.json()['html'] and '<table>' in result.json()['html']


def test_rich_review_requires_actual_text(authenticated):
    _, client, headers, _ = authenticated
    for html, status in [('<p><br></p>', 422), ('<p>Contenido</p>', 503)]:
        values = draft_data(default_id(client), slug='texto-' + str(status), canvas_blocks=[{'block_type':'RICH_TEXT', 'order_index':1, 'content_payload':{'html':html}}])
        response = mutation(client, 'POST', '/api/v1/documents', values, headers)
        key = response.json()['document_id']
        assert mutation(client, 'POST', f'/api/v1/documents/{key}/submit-review', {}, headers).status_code == status


def test_editor_catalog_and_safe_initial_state(authenticated):
    from apps.backend.categories import catalog, normalize
    from apps.backend.config import ROOT
    import yaml
    _, client, _, _ = authenticated
    expected = ['Bases de datos', 'Desarrollo web', 'Diseño de interfaces', 'Herramientas de desarrollo']
    assert catalog() == expected
    assert client.get('/api/v1/categories').json()['items'] == expected
    assert normalize([' desarrollo WEB ', 'Desarrollo   web', 'DISEÑO DE INTERFACES']) == ['Desarrollo web', 'Diseño de interfaces']
    for path in (ROOT/'posts').glob('*/index.qmd'):
        header = yaml.safe_load(path.read_text(encoding='utf8').split('---',2)[1])
        assert normalize(header['categories']) == header['categories']
    html = client.get('/admin/documents/new').text
    assert 'id="document-fields" disabled' in html and 'id="document-form" class="card writing-form" hidden' in html
    assert 'id="retry-editor"' in html
    status = client.get('/admin/editor-status').json()
    assert status['revision'] == '2026-10-28-preview-3' and status['assets_current'] is True


def test_loaded_editor_detects_file_changes(authenticated, monkeypatch):
    from apps.backend import admin
    _, client, _, _ = authenticated
    monkeypatch.setattr(admin, 'ASSET_REVISION', 'old-assets')
    assert client.get('/admin/editor-status').json()['assets_current'] is False
