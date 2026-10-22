"""Prueba opcional con Chrome/Chromium sin ventana; cuenta y SQLite temporales.

Ejecutar desde la raíz: python tests/browser_smoke.py
No utiliza ni crea la cuenta administradora real. Capturas en .quarto/cms-review/.
"""
from pathlib import Path
import base64
import json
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
from backend.config import Settings
from backend.main import create_app


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def main():
    chrome = next((p for p in [r"C:\Program Files\Google\Chrome\Application\chrome.exe", r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe", shutil.which("google-chrome"), shutil.which("chromium")] if p and Path(p).exists()), None)
    if not chrome:
        raise SystemExit("No se encontró Chrome/Chromium/Edge; prueba visual pendiente.")
    port, debug = free_port(), free_port()
    captures = ROOT / ".quarto/cms-review"
    captures.mkdir(parents=True, exist_ok=True)
    # Chrome puede mantener brevemente bloqueado su caché al cerrar en Windows.
    with tempfile.TemporaryDirectory(prefix="cms-browser-", ignore_cleanup_errors=True) as folder:
        assert Path(folder).resolve().is_relative_to(Path(tempfile.gettempdir()).resolve())
        origin = f"http://127.0.0.1:{port}"
        app = create_app(Settings(database=Path(folder) / "cms.sqlite3", origin=origin))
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

            def cmd(method, params=None):
                nonlocal serial
                serial += 1;ws.send(json.dumps({"id":serial,"method":method,"params":params or {}}))
                while True:
                    result = json.loads(ws.recv())
                    if result.get("id") == serial:
                        assert "error" not in result,result
                        return result.get("result",{})

            def js(expression):
                result = cmd("Runtime.evaluate",{"expression":expression,"returnByValue":True,"awaitPromise":True})
                assert "exceptionDetails" not in result,result
                return result["result"].get("value")

            def wait(expression):
                for _ in range(100):
                    if js(expression):return
                    time.sleep(.1)
                raise AssertionError("La interfaz no alcanzó el estado esperado: " + expression)

            def fill(selector, value):
                js(f'{{const input=document.querySelector({json.dumps(selector)});input.value={json.dumps(value)};input.dispatchEvent(new Event("input",{{bubbles:true}}));}}')

            def visit(path):
                cmd("Page.navigate",{"url":origin+path})
                wait('document.readyState === "complete"')

            def layout(name, width):
                result = js('({client:document.documentElement.clientWidth,scroll:document.documentElement.scrollWidth})')
                assert result["scroll"] <= result["client"],result
                height = cmd("Page.getLayoutMetrics")["cssContentSize"]["height"]
                shot = cmd("Page.captureScreenshot",{"format":"png","captureBeyondViewport":True,"clip":{"x":0,"y":0,"width":width,"height":height,"scale":1}})
                (captures/f"{name}-{width}.png").write_bytes(base64.b64decode(shot["data"]))

            cmd("Page.enable")
            cmd("Emulation.setDeviceMetricsOverride",{"width":1440,"height":1000,"deviceScaleFactor":1,"mobile":False})
            visit("/admin/");wait('location.pathname === "/admin/login"')
            layout("login",1440)
            js(f'document.querySelector("#username").value="browser-check";document.querySelector("#password").value={json.dumps(password)};document.querySelector("main form").requestSubmit()')
            wait('location.pathname === "/admin/" && document.querySelector(".destination") !== null')
            visit("/admin/templates");wait('document.querySelectorAll("#templates .card").length === 1')
            js('document.querySelector("#template-name").value="Plantilla de navegador";document.querySelector("#default").checked=true;document.querySelector("#template-form").requestSubmit()')
            wait('document.querySelectorAll("#templates .card").length === 2 && document.querySelector("#message").textContent.includes("guardada")')
            visit("/admin/documents/new");wait('document.querySelectorAll("#template_id option").length === 2 && document.querySelector(".block-input") !== null')
            assert js('document.querySelector("#content_type").value') == "DEV_BLOG"
            assert js('document.querySelector("#template_id option:checked").textContent.includes("Predeterminada")')
            assert js('[...document.querySelectorAll("details")].every(d=>!d.open)')
            js('document.querySelector("#content_type").value="LANDING_CV";document.querySelector("#content_type").dispatchEvent(new Event("change"))')
            assert js('document.querySelector("#template_id").options.length') == 0
            assert js('document.querySelector("#template-help").textContent.includes("No hay una plantilla compatible")')
            js('document.querySelector("#content_type").value="DEV_BLOG";document.querySelector("#content_type").dispatchEvent(new Event("change"))')
            fill("#title", "¿Cómo usar código y café?")
            assert js('document.querySelector("#slug").value') == "como-usar-codigo-y-cafe"
            fill("#slug", "ruta-elegida")
            fill("#title", "Borrador de interfaz")
            assert js('document.querySelector("#slug").value') == "ruta-elegida"
            js('document.querySelector("#generate-slug").click()')
            assert js('document.querySelector("#slug").value') == "borrador-de-interfaz"
            fill(".block-input.text", "Encabezado de prueba")
            fill(".metadata-input", "0")
            js('document.querySelector("#add-block").click()')
            wait('document.querySelectorAll(".block").length === 2')
            js('document.querySelectorAll(".block-type")[1].value="CODE";document.querySelectorAll(".block-type")[1].dispatchEvent(new Event("change"))')
            fill(".block-input.code", 'print("Hola, café")\nprint(2)')
            fill(".block-input.language", "python")
            js('document.querySelector("#document-form").requestSubmit()')
            wait('location.pathname.endsWith("/edit") && document.querySelectorAll(".block").length === 2')
            key = js('document.body.dataset.documentId')
            record = js(f'fetch("/api/v1/documents/{key}").then(r=>r.json())')
            assert record["metadata_values"] == {"reading_time": 0}
            assert record["canvas_blocks"][0]["content_payload"] == {"text": "Encabezado de prueba"}
            assert record["canvas_blocks"][1]["content_payload"] == {"code": 'print("Hola, café")\nprint(2)', "language": "python"}
            ids = [b["block_id"] for b in record["canvas_blocks"]]
            # Reopen, reorder, remove with confirmation and save through ordinary controls.
            visit(f"/admin/documents/{key}/edit");wait('document.querySelector(".block-input.code") !== null')
            assert js('document.querySelector(".block-input.code").value') == record["canvas_blocks"][1]["content_payload"]["code"]
            fill("#title", "Borrador corregido")
            assert js('document.querySelector("#slug").value') == "borrador-de-interfaz"
            js('document.querySelectorAll(".block .actions button")[1].click()')
            wait('document.querySelector(".block-type").value === "CODE"')
            js('document.querySelector("#add-block").click();window.confirm=()=>true;document.querySelectorAll(".block .danger")[2].click()')
            wait('document.querySelectorAll(".block").length === 2')
            js('document.querySelector("#document-form").requestSubmit()')
            wait('document.querySelector("#message").textContent.includes("Borrador guardado") && !document.querySelector("#save-document").disabled')
            saved = js(f'fetch("/api/v1/documents/{key}").then(r=>r.json())')
            assert saved["title"] == "Borrador corregido" and saved["status"] == "BORRADOR"
            assert [b["block_id"] for b in saved["canvas_blocks"]] == ids[::-1]
            assert [b["order_index"] for b in saved["canvas_blocks"]] == [1, 2]
            # Extra keys/styles and metadata not described by this template must survive.
            saved["canvas_blocks"][0]["content_payload"]["extra"] = {"keep": True}
            saved["canvas_blocks"][0]["style_config"] = {"alignment": "center"}
            saved["metadata_values"]["other"] = {"keep": True}
            payload = {k: saved[k] for k in ["title", "slug", "template_id", "metadata_values", "canvas_blocks"]}
            assert js(f'fetch("/api/v1/documents/{key}",{{method:"PUT",headers:{{"Content-Type":"application/json","X-CSRF-Token":document.body.dataset.csrf,"Idempotency-Key":crypto.randomUUID()}},body:JSON.stringify({json.dumps(payload)})}}).then(r=>r.status)') == 200
            visit(f"/admin/documents/{key}/edit");wait('document.querySelector(".block-input.code") !== null')
            fill(".block-input.code", "print(3)")
            js('document.querySelector(".block details").open=true;document.querySelector(".json-mode").click()')
            advanced_payload = js('document.querySelector(".payload").value')
            assert json.loads(advanced_payload)["code"] == "print(3)"
            assert js('document.querySelector(".block-input.code").disabled')
            fill(".payload", "{invalid")
            js('document.querySelector(".json-mode").click()')
            assert js('document.querySelector(".json-mode").checked')
            assert js('document.querySelector("#message").classList.contains("error")')
            fill(".payload", advanced_payload)
            js('document.querySelector(".json-mode").click()')
            assert not js('document.querySelector(".block-input.code").disabled')
            assert js('document.querySelector(".block-input.code").value') == "print(3)"
            js('document.querySelector("#metadata-advanced").open=true;document.querySelector("#metadata-json-mode").click()')
            assert json.loads(js('document.querySelector("#metadata_values").value')) == saved["metadata_values"]
            js('document.querySelector("#metadata-json-mode").click()')
            fill(".metadata-input", "1.5")
            js('document.querySelector("#metadata-json-mode").click()')
            assert not js('document.querySelector("#metadata-json-mode").checked')
            assert js('document.querySelector(".metadata-input").value') == "1.5"
            fill(".metadata-input", "0")
            js('document.querySelector("#document-form").requestSubmit()')
            wait('document.querySelector("#message").textContent.includes("Borrador guardado") && !document.querySelector("#save-document").disabled')
            preserved = js(f'fetch("/api/v1/documents/{key}").then(r=>r.json())')
            assert preserved["metadata_values"] == saved["metadata_values"]
            assert preserved["canvas_blocks"][0]["content_payload"] == {"code": "print(3)", "language": "python", "extra": {"keep": True}}
            assert preserved["canvas_blocks"][0]["style_config"] == {"alignment": "center"}
            js('document.querySelector("#add-block").click()')
            assert js('document.querySelectorAll(".block-type")[2].value') == "PARAGRAPH"
            fill("#blocks > .block:nth-child(3) .block-input.text", "Primer párrafo.\n\nSegundo párrafo con <html> tratado como texto.")
            js('document.querySelector("#document-form").requestSubmit()')
            wait('!document.querySelector("#save-document").disabled && document.querySelectorAll(".block").length === 3')
            visit(f"/admin/documents/{key}/edit");wait('document.querySelectorAll(".block").length === 3')
            assert js('document.querySelectorAll(".block-input.text")[1].value') == "Primer párrafo.\n\nSegundo párrafo con <html> tratado como texto."
            # Invalid API requests still fail even when HTML validation is bypassed.
            payload["slug"] = "Ruta Invalida"
            assert js(f'fetch("/api/v1/documents/{key}",{{method:"PUT",headers:{{"Content-Type":"application/json","X-CSRF-Token":document.body.dataset.csrf,"Idempotency-Key":crypto.randomUUID()}},body:JSON.stringify({json.dumps(payload)})}}).then(r=>r.status)') == 422
            for width in [1440,375,320]:
                cmd("Emulation.setDeviceMetricsOverride",{"width":width,"height":1000,"deviceScaleFactor":1,"mobile":False})
                for path,name in [(f"/admin/documents/{key}/edit","editor"),("/admin/templates","templates"),("/admin/documents","documents")]:
                    visit(path)
                    wait('document.querySelector(".block,.card h2,#templates .card") !== null')
                    layout(name,width)
            visit(f"/admin/documents/{key}/edit")
            wait('document.querySelectorAll("#editor-actions button").length === 2')
            js('document.querySelector("#editor-actions button").click()')
            wait('document.querySelector("#message").textContent.includes("no configurado")')
            js('window.confirm=()=>true;document.querySelectorAll("#editor-actions button")[1].click()')
            wait('document.querySelector("#editor-state")?.textContent.includes("Estado: PUBLICADO") && document.querySelector("#editor-actions .danger") !== null')
            assert js('document.querySelector("#save-document").disabled')
            js('window.confirm=()=>true;document.querySelector("#editor-actions .danger").click()')
            wait('document.querySelector("#editor-state")?.textContent.includes("Estado: ARCHIVADO")')
            visit("/admin/builds");wait('document.querySelectorAll("#builds .card").length === 2')
            layout("builds",320)
            visit("/admin/")
            js('document.querySelector(".top form").requestSubmit()')
            wait('location.pathname === "/admin/login"')
            assert js('fetch("/api/v1/documents").then(r=>r.status)') == 401
            print("Browser OK: editor con párrafos, metadatos y slug; reapertura y conservación; revisión no configurada, publicar/archivar, bloqueo de publicación inmutable y trabajos; 1440/375/320px sin desbordamiento. Cuenta temporal eliminada al terminar.",flush=True)
            cmd("Browser.close")
        finally:
            server.should_exit=True;thread.join(timeout=10)
            if process.poll() is None:process.terminate()
            try:process.wait(timeout=5)
            except subprocess.TimeoutExpired:pass
            app.state.database.path.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
