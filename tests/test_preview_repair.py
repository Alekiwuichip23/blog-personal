from dataclasses import replace
import pytest
from starlette.testclient import WebSocketDenialResponse
from apps.backend.db import identifier
from conftest import mutation, default_id, draft_data, template_data


def draft(client, headers):
    return mutation(client, 'POST', '/api/v1/documents', draft_data(default_id(client)), headers).json()['document_id']


def event(ready, headers):
    return {'session_id':ready['session_id'], 'csrf_token':headers['X-CSRF-Token'], 'sequence':1,
            'delta_canvas_blocks':[{'block_type':'PARAGRAPH','order_index':1,'content_payload':{'text':'Contenido privado real'}}]}


@pytest.mark.parametrize('configured,old_version', [(False,False),(True,False),(True,True)])
def test_preview_failures_are_private_and_never_mutate(authenticated, monkeypatch, configured, old_version):
    app,client,headers,_=authenticated
    key=draft(client,headers);before=client.get(f'/api/v1/documents/{key}').json()
    if configured:
        app.state.settings=replace(app.state.settings,preview_url='http://127.0.0.1:1/render',preview_token='never-return-this-token')
    if old_version:
        monkeypatch.setattr('apps.backend.live_preview.external_json',lambda *a,**k:{'html':'<p>Versión anterior</p>'})
    with client.websocket_connect(f'/api/v1/documents/{key}/live-preview',headers={'Origin':'http://testserver'}) as ws:
        ready=ws.receive_json();assert ready['protocol_version']==2
        ws.send_json(event(ready,headers));result=ws.receive_json()
        assert result['type']=='error'
        assert result['code']==('PREVIEW_VERSION' if old_version else 'UPSTREAM_UNAVAILABLE' if configured else 'PREVIEW_UNAVAILABLE')
        assert 'never-return-this-token' not in str(result) and 'Traceback' not in str(result)
        assert 'rendered_preview_payload' not in result
    assert client.get(f'/api/v1/documents/{key}').json()==before
    assert client.get('/api/v1/builds').json()['items']==[]


def test_preview_session_expiration_and_missing_document(authenticated):
    app,client,headers,_=authenticated;key=draft(client,headers)
    with pytest.raises(WebSocketDenialResponse) as missing:
        with client.websocket_connect(f'/api/v1/documents/{identifier()}/live-preview',headers={'Origin':'http://testserver'}):pass
    assert missing.value.status_code==404
    with client.websocket_connect(f'/api/v1/documents/{key}/live-preview',headers={'Origin':'http://testserver'}) as ws:
        ready=ws.receive_json()
        app.state.auth.invalidate(client.cookies.get('cms_session'))
        ws.send_json(event(ready,headers));assert ws.receive_json()['code']=='PREVIEW_AUTH'
    with pytest.raises(WebSocketDenialResponse) as anonymous:
        with client.websocket_connect(f'/api/v1/documents/{key}/live-preview',headers={'Origin':'http://testserver'}):pass
    assert anonymous.value.status_code==401


@pytest.mark.parametrize('kind,expected', [('DEV_BLOG',409),('LANDING_CV',202)])
def test_confirmed_published_article_policy_preserves_landing(authenticated, kind, expected):
    app,client,headers,_=authenticated
    template=mutation(client,'POST','/api/v1/templates',template_data(target_type=kind,allow_published_edit=True,metadata_contract=[{'field_key':'reading_time','expected_type':'INT','is_required':False}]),headers).json()['template_id']
    key=mutation(client,'POST','/api/v1/documents',draft_data(template,content_type=kind),headers).json()['document_id']
    assert mutation(client,'POST',f'/api/v1/documents/{key}/publish',{},headers).status_code==202
    before=client.get(f'/api/v1/documents/{key}').json()
    update={k:before[k] for k in ['title','slug','canvas_blocks','metadata_values']}
    update['title']='Texto modificado de prueba'
    assert mutation(client,'PUT',f'/api/v1/documents/{key}',update,headers).status_code==expected
    after=client.get(f'/api/v1/documents/{key}').json()
    assert after['frozen_template']==before['frozen_template'] and after['status']=='PUBLICADO'
    if kind=='DEV_BLOG':
        assert after==before
        with pytest.raises(WebSocketDenialResponse) as locked:
            with client.websocket_connect(f'/api/v1/documents/{key}/live-preview',headers={'Origin':'http://testserver'}):pass
        assert locked.value.status_code==409
    else:
        with client.websocket_connect(f'/api/v1/documents/{key}/live-preview',headers={'Origin':'http://testserver'}) as ws:
            assert ws.receive_json()['type']=='ready'


def test_preview_accepts_landing_without_article_presentation(monkeypatch):
    from fastapi.testclient import TestClient
    from apps.backend.preview_service import app
    monkeypatch.setenv('CMS_PREVIEW_TOKEN','temporary-landing-preview')
    with TestClient(app) as client:
        result=client.post('/render',headers={'Authorization':'Bearer temporary-landing-preview'},json={'title':'Mi presentación','presentation':{},'canvas_blocks':[{'block_type':'PARAGRAPH','order_index':1,'content_payload':{'text':'Biografía guardada'}}]})
        assert result.status_code==200
        assert 'Biografía guardada' in result.json()['html'] and result.json()['protocol_version']==2
