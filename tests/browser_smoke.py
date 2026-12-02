"""Prueba opcional con Chrome/Chromium sin ventana; cuenta y SQLite temporales.

Ejecutar desde la raíz: python tests/browser_smoke.py
No utiliza ni crea la cuenta administradora real. Capturas en .quarto/cms-review/.
"""
from pathlib import Path
import base64
import json
import os
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import uvicorn
import websocket
from apps.backend.config import Settings
from apps.backend.main import create_app


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def main():
    chrome = next((p for p in [r"C:\Program Files\Google\Chrome\Application\chrome.exe", r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe", shutil.which("google-chrome"), shutil.which("chromium")] if p and Path(p).exists()), None)
    if not chrome:
        raise SystemExit("No se encontró Chrome/Chromium/Edge; prueba visual pendiente.")
    port, debug, preview_port = free_port(), free_port(), free_port()
    captures = ROOT / ".quarto/cms-review"
    captures.mkdir(parents=True, exist_ok=True)
    # Chrome puede mantener brevemente bloqueado su caché al cerrar en Windows.
    with tempfile.TemporaryDirectory(prefix="cms-browser-", ignore_cleanup_errors=True) as folder:
        assert Path(folder).resolve().is_relative_to(Path(tempfile.gettempdir()).resolve())
        origin = f"http://127.0.0.1:{port}"
        preview_token=secrets.token_urlsafe(24)
        os.environ["CMS_PREVIEW_TOKEN"]=preview_token
        from apps.backend.preview_service import app as preview_app
        def start_preview():
            server=uvicorn.Server(uvicorn.Config(preview_app,host="127.0.0.1",port=preview_port,log_level="error",access_log=False))
            thread=threading.Thread(target=server.run,daemon=True);thread.start()
            for _ in range(100):
                if server.started:return server,thread
                time.sleep(.03)
            raise AssertionError("El servicio real de vista no arranco")
        preview_server,preview_thread=start_preview()
        app = create_app(Settings(database=Path(folder) / "cms.sqlite3", origin=origin,preview_url=f"http://127.0.0.1:{preview_port}/render",preview_token=preview_token))
        diagnose = "--diagnose-skew" in sys.argv
        if diagnose:
            from fastapi.responses import JSONResponse
            @app.middleware("http")
            async def old_server(request, call_next):
                if request.url.path == "/admin/editor-status" or request.url.path.endswith("/original") or "/assets/vendor/" in request.url.path:
                    return JSONResponse({"detail":"Not Found"},status_code=404)
                return await call_next(request)
        failures = set()
        from fastapi.responses import JSONResponse
        @app.middleware("http")
        async def simulated_failure(request, call_next):
            if any(request.url.path.endswith(suffix) for suffix in failures):
                return JSONResponse({"detail":{"message":"Servicio temporalmente no disponible durante la prueba"}},status_code=503)
            return await call_next(request)
        app.state.database.initialize()
        password = secrets.token_urlsafe(24)
        app.state.auth.create_admin("browser-check", password)
        server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error", access_log=False))
        thread = threading.Thread(target=server.run, daemon=True);thread.start()
        for _ in range(100):
            if server.started:break
            time.sleep(.1)
        assert server.started
        process = subprocess.Popen([chrome, "--headless=new", "--disable-gpu", "--no-first-run", f"--user-data-dir={Path(folder)/'chrome'}", f"--remote-debugging-port={debug}", "--remote-allow-origins=http://localhost", "about:blank"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        try:
            for _ in range(100):
                try:
                    targets = json.load(urllib.request.urlopen(f"http://127.0.0.1:{debug}/json", timeout=1));break
                except Exception:time.sleep(.1)
            ws = websocket.create_connection(next(t["webSocketDebuggerUrl"] for t in targets if t["type"] == "page"), origin="http://localhost", timeout=15)
            serial = 0
            events=[]

            def cmd(method, params=None):
                nonlocal serial
                serial += 1;ws.send(json.dumps({"id":serial,"method":method,"params":params or {}}))
                while True:
                    result = json.loads(ws.recv())
                    if result.get("method")=="Page.javascriptDialogOpening":
                        events.append({"dialog":result["params"]["type"]})
                        ws.send(json.dumps({"id":-1,"method":"Page.handleJavaScriptDialog","params":{"accept":True}}))
                    if result.get("method") in {"Runtime.exceptionThrown","Network.responseReceived","Network.loadingFailed"}:
                        params=result.get("params",{})
                        if result["method"]=="Network.responseReceived":
                            response=params["response"];events.append({"url":response["url"],"status":response["status"]})
                        else:events.append({"method":result["method"],"data":params})
                    if result.get("id") == serial:
                        assert "error" not in result,result
                        return result.get("result",{})

            def js(expression):
                result = cmd("Runtime.evaluate",{"expression":expression,"returnByValue":True,"awaitPromise":True,"userGesture":True})
                assert "exceptionDetails" not in result,result
                return result["result"].get("value")

            def wait(expression):
                for _ in range(100):
                    if js("Boolean("+expression+")"):return
                    time.sleep(.1)
                (captures/"last-failure.json").write_text(json.dumps({"url":js("location.href"),"state":js("document.body?.innerText"),"events":events},ensure_ascii=False,indent=2),encoding="utf8")
                raise AssertionError("La interfaz no alcanzó el estado esperado: " + expression)

            def fill(selector, value):
                js(f'{{const input=document.querySelector({json.dumps(selector)});input.value={json.dumps(value)};input.dispatchEvent(new Event("input",{{bubbles:true}}));}}')

            def visit(path):
                token=secrets.token_hex(8)
                js(f'window.__navigationMarker={json.dumps(token)};true')
                cmd("Page.navigate",{"url":origin+path})
                wait(f'document.readyState === "complete" && window.__navigationMarker !== {json.dumps(token)}')

            def layout(name, width):
                result = js('({client:document.documentElement.clientWidth,scroll:document.documentElement.scrollWidth})')

                height = cmd("Page.getLayoutMetrics")["cssContentSize"]["height"]
                shot = cmd("Page.captureScreenshot",{"format":"png","captureBeyondViewport":True,"clip":{"x":0,"y":0,"width":width,"height":height,"scale":1}})
                (captures/f"{name}-{width}.png").write_bytes(base64.b64decode(shot["data"]))
                assert result["scroll"] <= result["client"], {"page":name,"width":width,**result}

            cmd("Page.enable")
            cmd("Runtime.enable")
            cmd("Network.enable")
            cmd("Page.addScriptToEvaluateOnNewDocument",{"source":"const NativeSocket=window.WebSocket;window.previewTestSockets=[];window.WebSocket=class extends NativeSocket{constructor(...args){super(...args);window.previewTestSockets.push(this);this.addEventListener('message',event=>{const data=JSON.parse(event.data);if(data.type==='ready')this.previewSession=data.session_id;});}};"})
            cmd("Emulation.setDeviceMetricsOverride",{"width":1440,"height":1000,"deviceScaleFactor":1,"mobile":False})
            visit("/admin/");wait('location.pathname === "/admin/login"')
            layout("login",1440)
            js(f'document.querySelector("#username").value="browser-check";document.querySelector("#password").value={json.dumps(password)};document.querySelector("main form").requestSubmit()')
            wait('location.pathname === "/admin/" && document.querySelector(".destination") !== null')
            if diagnose:
                from apps.backend.import_content import plan,apply_plan
                apply_plan(app.state.database,plan(app.state.database))
                with app.state.database.transaction() as db:
                    imported_id=db.execute("SELECT document_id FROM imports LIMIT 1").fetchone()[0]
                visit(f"/admin/documents/{imported_id}/edit")
                wait('!document.querySelector("#editor-load-error").hidden')
                assert js('document.querySelector("#document-form").hidden && document.querySelector("#save-document").disabled')
                assert js('document.querySelector("#editor-load-message").textContent.includes("Reinicia")')
                print("Mixed-version guard OK: actionable error and no empty writable form",flush=True)
                cmd("Browser.close")
                return
            visit("/admin/documents/new")
            wait('document.querySelector(".block")?.richEditor && !document.querySelector("#save-document").disabled')
            fill("#title", "Articulo visual de prueba")
            fill("#public-description", "Resumen de prueba")
            assert js('document.querySelectorAll("#category-options input").length')==4
            js("""document.querySelector('#category-options input[value="Desarrollo web"]').click()""")
            js('document.querySelector(".block").richEditor.setContent("<p>Texto negrita y cursiva</p>");true')
            js("""(()=>{const ed=document.querySelector(".block").richEditor;ed.focus();ed.execCommand("SelectAll");ed.execCommand("Bold");ed.execCommand("Italic");ed.selection.collapse(false);ed.execCommand("mceInsertContent",false,'<ul><li>Lista</li></ul><p><a href="https://example.org">Enlace</a></p>');ed.execCommand("mceInsertTable",false,{rows:2,columns:2});ed.getBody().querySelector("td").textContent="Celda";ed.fire("change");})()""")
            js('document.querySelector("#add-block").click()')
            wait('document.querySelectorAll(".block").length===2 && document.querySelectorAll(".block")[1].richEditor')
            assert js('document.activeElement.tagName')=="IFRAME"
            js('document.querySelectorAll(".block")[1].richEditor.setContent("<p>Segundo parrafo</p>");document.querySelectorAll(".block")[1].richEditor.fire("change");true')
            js('document.querySelector("#add-heading").click()')
            wait('document.querySelectorAll(".block").length===3 && document.activeElement.matches(".block-input[data-key=text]")')
            fill('.block-input[data-key=text]',"Encabezado de prueba")
            # Reorder and remove one newly added block.
            js('document.querySelectorAll(".block")[2].querySelector(".actions button").click()')
            wait('document.querySelectorAll(".block")[1].querySelector(".block-input") && document.querySelectorAll(".block")[2].richEditor')
            js('document.querySelectorAll(".block")[2].querySelectorAll(".actions button")[2].click()')
            wait('document.querySelectorAll(".block").length===2 && document.querySelector(".block").richEditor')
            # Real file selector input, filled through Chrome DevTools.
            js('chooseImage((path,alt)=>{const ed=document.querySelector(".block").richEditor;ed.insertContent(`<img src="${displayURL(path)}" alt="${alt}">`);ed.fire("change")})')
            wait('document.querySelector(".media-dialog input[type=file]") !== null')
            from PIL import Image
            image = Path(folder)/"test-upload.png"
            Image.new("RGB",(30,30),"green").save(image)
            root = cmd("DOM.getDocument")["root"]["nodeId"]
            node = cmd("DOM.querySelector",{"nodeId":root,"selector":".media-dialog input[type=file]"})["nodeId"]
            cmd("DOM.setFileInputFiles",{"nodeId":node,"files":[str(image)]})
            wait('document.querySelector(".media-dialog").dataset.uploaded')
            for width in [1440,375,320]:
                cmd("Emulation.setDeviceMetricsOverride",{"width":width,"height":1000,"deviceScaleFactor":1,"mobile":False})
                layout("media-library",width)
            cmd("Emulation.setDeviceMetricsOverride",{"width":1440,"height":1000,"deviceScaleFactor":1,"mobile":False})
            js('document.querySelector(".media-option[aria-selected=true]").focus()')
            cmd("Input.dispatchKeyEvent",{"type":"keyDown","key":"ArrowRight","code":"ArrowRight"})
            cmd("Input.dispatchKeyEvent",{"type":"keyUp","key":"ArrowRight","code":"ArrowRight"})
            assert js('document.activeElement.getAttribute("role")')=="option"
            assert js('document.querySelectorAll(".media-option[aria-selected=true]").length')==1
            cmd("Input.dispatchKeyEvent",{"type":"keyDown","key":"Home","code":"Home"})
            cmd("Input.dispatchKeyEvent",{"type":"keyUp","key":"Home","code":"Home"})
            assert js('document.querySelector(".media-option[aria-selected=true]").dataset.path===document.querySelector(".media-dialog").dataset.uploaded')
            fill('.media-dialog input:not([type=file])', "Cuadro verde")
            js('[...document.querySelectorAll(".media-dialog .media-grid button")].find(b=>b.dataset.path===document.querySelector(".media-dialog").dataset.uploaded).click()')
            js('document.querySelector("#media-use").click()')
            wait('document.querySelector(".media-dialog") === null')
            js('document.querySelectorAll("#cover-actions button")[0].click()')
            wait('document.querySelector(".media-dialog input[type=file]") !== null')
            root = cmd("DOM.getDocument")["root"]["nodeId"]
            node = cmd("DOM.querySelector",{"nodeId":root,"selector":".media-dialog input[type=file]"})["nodeId"]
            cmd("DOM.setFileInputFiles",{"nodeId":node,"files":[str(image)]})
            wait('document.querySelector(".media-dialog").dataset.uploaded')
            fill('.media-dialog input:not([type=file])', "Portada subida")
            js('[...document.querySelectorAll(".media-dialog .media-grid button")].find(b=>b.dataset.path===document.querySelector(".media-dialog").dataset.uploaded).click()')
            js('document.querySelector("#media-use").click()')
            wait('document.querySelector("#cover-preview").naturalWidth>0')
            assert js('document.querySelector("#public-image").value.startsWith("/media/")')
            js('document.querySelectorAll("#cover-actions button")[1].click()')
            wait('[...document.querySelectorAll(".media-dialog .media-grid img")].some(i=>i.getAttribute("src").endsWith("css.jpg"))')
            fill('.media-dialog input:not([type=file])',"Portada CSS")
            js('(()=>{const img=[...document.querySelectorAll(".media-dialog .media-grid img")].find(i=>i.getAttribute("src").endsWith("css.jpg"));img.parentElement.click();})()')
            js('document.querySelector("#media-use").click()')
            wait('document.querySelector(".media-dialog") === null && document.querySelector("#cover-preview").naturalWidth>0')
            assert js('document.querySelector("#public-image").value')=="/assets/images/css.jpg"
            invalid=Path(folder)/"invalid.png";invalid.write_bytes(b"this is not an image")
            js('document.querySelectorAll("#cover-actions button")[0].click()')
            wait('document.querySelector(".media-dialog input[type=file]") !== null')
            root=cmd("DOM.getDocument")["root"]["nodeId"]
            node=cmd("DOM.querySelector",{"nodeId":root,"selector":".media-dialog input[type=file]"})["nodeId"]
            cmd("DOM.setFileInputFiles",{"nodeId":node,"files":[str(invalid)]})
            wait('document.querySelector(".media-dialog [role=status]").textContent.includes("JPEG")')
            assert js('document.querySelector("#public-image").value')=="/assets/images/css.jpg"
            js('document.querySelector(".media-dialog").close();true')

            js('document.querySelector("#add-code").click()')
            wait('document.querySelector(".block-input[data-key=code]") !== null && document.querySelector(".block").richEditor')
            fill('.block-input[data-key=code]', 'print("hola")')
            failures.add("/images")
            js('document.querySelectorAll("#cover-actions button")[1].click()')
            wait('document.querySelector(".media-dialog [role=status]").textContent.includes("cargar la biblioteca")')
            assert js('document.querySelector("#public-image").value')=="/assets/images/css.jpg"
            js('document.querySelector(".media-dialog").close();true')
            failures.clear()
            js('document.querySelector("#document-form").requestSubmit()')
            wait('document.body?.dataset.documentId && document.querySelector(".block")?.richEditor')
            key = js('document.body.dataset.documentId')
            record = js(f'fetch("/api/v1/documents/{key}").then(r=>r.json())')
            assert record["canvas_blocks"][0]["block_type"] == "RICH_TEXT",record
            html = record["canvas_blocks"][0]["content_payload"]["html"]
            assert all(token in html for token in ["<strong>","<em>","<table", "<ul>","/media/", "Cuadro verde"]),html
            assert "/admin/media/" not in html
            ids = [b["block_id"] for b in record["canvas_blocks"]]
            visit(f"/admin/documents/{key}/edit")
            wait('document.querySelector(".block")?.richEditor !== undefined')
            assert js('document.querySelector(".block").richEditor.getBody().querySelectorAll("table,strong,em,img,ul").length') >= 5
            assert js('document.querySelector(".block").richEditor.getBody().querySelector("img").complete && document.querySelector(".block").richEditor.getBody().querySelector("img").naturalWidth>0')
            js('document.querySelector("#document-form").requestSubmit()')
            wait('document.querySelector("#message").textContent.includes("guardado") && !document.querySelector("#save-document").disabled')
            saved = js(f'fetch("/api/v1/documents/{key}").then(r=>r.json())')
            assert [b["block_id"] for b in saved["canvas_blocks"]] == ids
            assert saved["canvas_blocks"] == record["canvas_blocks"]
            assert not js('document.querySelector(".json-mode,#metadata-json-mode,#metadata_values,.payload,.style")')
            # Real API -> WebSocket -> independent HTTP preview service -> private iframe.
            before_preview=js(f'fetch("/api/v1/documents/{key}").then(r=>r.json())')
            from dataclasses import replace
            original_settings=app.state.settings
            app.state.settings=replace(original_settings,preview_token="")
            assert js('document.querySelector("#preview-status").textContent')==""
            js('document.querySelector("#preview-start").click()')
            wait('document.querySelector("#preview-status").textContent.includes("configurada") && !document.querySelector("#preview-retry").hidden')
            assert js('document.querySelector("#preview-frame").hidden')
            app.state.settings=original_settings
            js('document.querySelector("#preview-retry").click()')
            wait('!document.querySelector("#preview-frame").hidden && document.querySelector("#preview-frame").contentDocument?.querySelector("table")')
            wait('[...document.querySelector("#preview-frame").contentDocument.querySelectorAll("img")].every(i=>i.complete && i.naturalWidth>0)')
            assert js('document.querySelector("#preview-frame").contentDocument.querySelectorAll("img").length')==2
            assert js('document.querySelector("#preview-frame").contentDocument.querySelector("pre code").textContent')=='print("hola")'
            assert js(f'fetch("/api/v1/documents/{key}").then(r=>r.json())')==before_preview
            assert js('fetch("/api/v1/builds").then(r=>r.json()).then(r=>r.items.length)')==0
            for width in [1440,375,320]:
                cmd("Emulation.setDeviceMetricsOverride",{"width":width,"height":1000,"deviceScaleFactor":1,"mobile":False})
                layout("preview",width)
            cmd("Emulation.setDeviceMetricsOverride",{"width":1440,"height":1000,"deviceScaleFactor":1,"mobile":False})
            js('document.querySelector("#preview-back").click()')
            wait('document.activeElement.id==="preview-start" && !document.querySelector("#preview-dialog").open')
            js('document.querySelector(".block").richEditor.insertContent("<p>Actualizacion guardada</p>");document.querySelector(".block").richEditor.fire("change");true')
            js('document.querySelector("#preview-start").click()')
            wait('document.querySelector("#preview-status").textContent.includes("Guarda el borrador")')
            assert js('document.querySelector("#preview-frame").hidden && !document.querySelector("#preview-frame").hasAttribute("srcdoc")')
            js('document.querySelector("#preview-back").click();document.querySelector("#document-form").requestSubmit()')
            wait('!document.querySelector("#save-document").disabled && document.querySelector("#save-status").textContent.includes("guardado")')
            saved=js(f'fetch("/api/v1/documents/{key}").then(r=>r.json())')
            js('document.querySelector("#preview-start").click()')
            wait('!document.querySelector("#preview-frame").hidden && document.querySelector("#preview-frame").contentDocument?.body.textContent.includes("Actualizacion guardada")')
            js('window.previewTestSockets.at(-1).close(4001,"test interruption")')
            wait('document.querySelector("#preview-status").textContent.includes("interrumpida")')
            wait('!document.querySelector("#preview-frame").hidden && document.querySelector("#preview-frame").contentDocument?.body.textContent.includes("Actualizacion guardada")')
            js('document.querySelector("#preview-back").click()')
            preview_server.should_exit=True;preview_thread.join(timeout=10)
            js('document.querySelector("#preview-start").click()')
            wait('!document.querySelector("#preview-retry").hidden && document.querySelector("#preview-status").textContent.includes("servicio")')
            assert js('document.querySelector("#preview-frame").hidden')
            preview_server,preview_thread=start_preview()
            js('document.querySelector("#preview-retry").click()')
            wait('!document.querySelector("#preview-frame").hidden && document.querySelector("#preview-frame").contentDocument?.querySelector("table")')
            js('document.querySelector("#preview-back").click()')
            profile=js(f'fetch("/api/v1/documents/{key}/presentation").then(r=>r.json())')
            assert profile["image"]=="/assets/images/css.jpg" and profile["categories"]==["Desarrollo web"],profile
            failures.add("/presentation")
            visit(f"/admin/documents/{key}/edit")
            wait('!document.querySelector("#editor-load-error").hidden')
            assert js('document.querySelector("#document-form").hidden && document.querySelector("#save-document").disabled')
            assert js(f'fetch("/api/v1/documents/{key}").then(r=>r.json())')==saved
            failures.clear()
            js('document.querySelector("#retry-editor").click()')
            wait('document.querySelector(".block")?.richEditor && !document.querySelector("#save-document").disabled')
            assert js('document.querySelector("#public-image").value')==profile["image"]
            # Leaving edited text must raise a beforeunload confirmation.
            position=js('(()=>{const input=document.querySelector("#title");input.scrollIntoView({block:"center"});const r=input.getBoundingClientRect();return {x:r.x+10,y:r.y+10}})()')
            cmd("Input.dispatchMouseEvent",{"type":"mousePressed",**position,"button":"left","clickCount":1})
            cmd("Input.dispatchMouseEvent",{"type":"mouseReleased",**position,"button":"left","clickCount":1})
            fill("#title","Cambios sin guardar")
            visit(f"/admin/documents/{key}/edit")
            wait('document.querySelector(".block")?.richEditor && !document.querySelector("#save-document").disabled')
            assert any(e.get("dialog")=="beforeunload" for e in events),events
            for width in [1440,375,320]:
                cmd("Emulation.setDeviceMetricsOverride",{"width":width,"height":1000,"deviceScaleFactor":1,"mobile":False})
                for path,name in [(f"/admin/documents/{key}/edit","editor"),("/admin/templates","templates"),("/admin/documents","documents")]:
                    visit(path)
                    wait('document.querySelector(".block,.card h2,#templates .card") !== null')
                    if name=="editor":wait('document.querySelector(".block")?.richEditor !== undefined')
                    layout(name,width)
            visit(f"/admin/documents/{key}/edit")
            wait('document.querySelector(".block")?.richEditor !== undefined')
            if "--ui-only" not in sys.argv:
                js('document.querySelector("#editor-actions button").click()')
                wait('!document.querySelector("#article-reader").hidden && document.querySelector("#save-document").disabled')
                assert js(f'fetch("/api/v1/documents/{key}").then(r=>r.json()).then(r=>r.status)')=="PUBLICADO"
                from apps.backend.worker import run_once
                from apps.backend.publishing import jobs
                run_once(app.state.database)
                job=jobs(app.state.database)[0]
                assert job["status"]=="SUCCEEDED",job
                from http.server import ThreadingHTTPServer,SimpleHTTPRequestHandler
                artifact=Path(job["artifact"])
                class Handler(SimpleHTTPRequestHandler):
                    def __init__(self,*args,**kwargs):super().__init__(*args,directory=str(artifact),**kwargs)
                    def do_GET(self):
                        self.path=self.path.removeprefix("/blog-personal")
                        super().do_GET()
                    def log_message(self,*args):pass
                http=ThreadingHTTPServer(("127.0.0.1",0),Handler)
                threading.Thread(target=http.serve_forever,daemon=True).start()
                try:
                    for prefix in ["","/blog-personal"]:
                        cmd("Page.navigate",{"url":f"http://127.0.0.1:{http.server_port}{prefix}/posts/articulo-visual-de-prueba/index.html"})
                        wait('document.readyState === "complete" && document.querySelector("main table") !== null')
                        assert js('[...document.querySelectorAll("main img")].every(i=>i.complete && i.naturalWidth>0)')
                        assert "Texto" in js('document.querySelector("main strong").textContent')
                    cmd("Page.navigate",{"url":f"http://127.0.0.1:{http.server_port}/content/blog/"})
                    wait('document.readyState === "complete" && [...document.querySelectorAll(".quarto-listing-category .category")].some(c=>decodeURIComponent(atob(c.dataset.category))==="Desarrollo web")')
                    js('[...document.querySelectorAll(".quarto-listing-category .category")].find(c=>decodeURIComponent(atob(c.dataset.category))==="Desarrollo web").click()')
                    wait('[...document.querySelectorAll("a")].some(a=>a.href.includes("articulo-visual-de-prueba/index.html") && a.getBoundingClientRect().height>0)')
                    js('[...document.querySelectorAll(".quarto-listing-category .category")].find(c=>decodeURIComponent(atob(c.dataset.category))==="Bases de datos").click()')
                    wait('![...document.querySelectorAll("a")].some(a=>a.href.includes("articulo-visual-de-prueba/index.html") && a.getBoundingClientRect().height>0)')
                finally:http.shutdown();http.server_close()
            from apps.backend.import_content import plan,apply_plan
            report=plan(app.state.database)
            apply_plan(app.state.database,report)
            with app.state.database.transaction() as database:
                imported=database.execute("SELECT document_id,original FROM imports WHERE source LIKE '%consultas-sql%'").fetchone()
                original=imported["original"];imported_id=imported["document_id"]
            visit(f"/admin/documents/{imported_id}/edit")
            wait('document.querySelector(".imported-reading") !== null')
            assert js('document.querySelector("#save-document").disabled')
            wait('document.querySelector(".reader-cover").complete && document.querySelector(".reader-cover").naturalWidth>0')
            assert js('document.querySelector("#editor-heading").textContent')=="Consultar art\u00edculo"
            assert js('document.querySelector("#document-form").hidden')
            assert js('document.querySelector("#article-reader").textContent.includes("Bases de datos")')
            assert js('document.querySelectorAll(".imported-reading table").length')>0
            assert not js('document.querySelector(".imported-reading").textContent.includes("{.article-cover")')
            with app.state.database.transaction() as database:
                assert database.execute("SELECT original FROM imports WHERE document_id=?",(imported_id,)).fetchone()[0]==original
            for width in [1440,375,320]:
                cmd("Emulation.setDeviceMetricsOverride",{"width":width,"height":1000,"deviceScaleFactor":1,"mobile":False})
                layout("reader",width)
            assert not js('document.querySelector("#article-reader").innerText.includes("<a class=")')
            assert any(e.get("status")==503 and e.get("url","").endswith("/images") for e in events)
            assert any(e.get("status")==503 and e.get("url","").endswith("/presentation") for e in events)
            assert not [e for e in events if e.get("method")=="Runtime.exceptionThrown"],events
            (captures/"editor-network.json").write_text(json.dumps(events,ensure_ascii=False,indent=2),encoding="utf8")
            visit("/admin/documents/new")
            wait('!document.querySelector("#save-document").disabled && document.querySelector(".block")?.richEditor')
            fill("#title","Borrador de prueba de sesion")
            js('document.querySelector(".block").richEditor.setContent("<p>Privado sin publicar</p>");document.querySelector(".block").richEditor.fire("change");document.querySelector("#document-form").requestSubmit();true')
            wait('document.body?.dataset.documentId && !document.querySelector("#save-document").disabled')
            session_doc=js('document.body.dataset.documentId')
            js('document.querySelector("#preview-start").click()')
            wait('!document.querySelector("#preview-frame").hidden')
            cookie=next(c["value"] for c in cmd("Network.getCookies",{"urls":[origin]})["cookies"] if c["name"]=="cms_session")
            app.state.auth.invalidate(cookie)
            js('(()=>{const socket=window.previewTestSockets.at(-1);socket.send(JSON.stringify({type:"heartbeat",session_id:socket.previewSession,csrf_token:document.body.dataset.csrf}));})()')
            wait('!document.querySelector("#preview-login").hidden && document.querySelector("#preview-frame").hidden')
            assert js(f'fetch("/api/v1/documents/{session_doc}").then(r=>r.status)')==401
            assert app.state.cms.document(session_doc)["status"]=="BORRADOR"
            assert not [e for e in events if e.get("method")=="Runtime.exceptionThrown"],events
            (captures/"editor-network.json").write_text(json.dumps(events,ensure_ascii=False,indent=2),encoding="utf8")
            print("Browser OK: carga real por selector, formato, tabla, imagen persistente sin errores, c?digo, guardar/reabrir con IDs conservados; escritorio y m?vil 1440/375/320px.",flush=True)
            cmd("Browser.close")
        finally:
            server.should_exit=True;thread.join(timeout=10)
            if process.poll() is None:process.terminate()
            try:process.wait(timeout=5)
            except subprocess.TimeoutExpired:pass
            preview_server.should_exit=True;preview_thread.join(timeout=10)
            # TemporaryDirectory owns this test database; do not mask a browser failure with a Windows lock.


if __name__ == "__main__":
    main()
