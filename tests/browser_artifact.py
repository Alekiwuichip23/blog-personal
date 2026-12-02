"""Verificación opcional del artefacto real más reciente; no escribe docs/ ni datos CMS."""
import base64
import json
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request

import websocket

ROOT=Path(__file__).resolve().parent.parent


def free_port():
    with socket.socket() as sock:sock.bind(("127.0.0.1",0));return sock.getsockname()[1]


def main():
    chrome=next((p for p in [r"C:\Program Files\Google\Chrome\Application\chrome.exe",r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",shutil.which("chromium")] if p and Path(p).is_file()),None)
    if not chrome:raise SystemExit("Navegador no disponible")
    port,debug=free_port(),free_port();captures=ROOT/".quarto/artifact-review";captures.mkdir(parents=True,exist_ok=True)
    flags=getattr(subprocess,"CREATE_NO_WINDOW",0)
    server=subprocess.Popen([sys.executable,"-m","apps.backend.artifacts","--port",str(port)],cwd=ROOT,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,creationflags=flags)
    try:
        with tempfile.TemporaryDirectory(prefix="artifact-browser-",ignore_cleanup_errors=True) as folder:
            browser=subprocess.Popen([chrome,"--headless=new","--disable-gpu","--no-first-run",f"--user-data-dir={folder}",f"--remote-debugging-port={debug}","--remote-allow-origins=http://localhost","about:blank"],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,creationflags=flags)
            try:
                for _ in range(100):
                    try:
                        targets=json.load(urllib.request.urlopen(f"http://127.0.0.1:{debug}/json",timeout=1));break
                    except Exception:time.sleep(.1)
                ws=websocket.create_connection(next(t["webSocketDebuggerUrl"] for t in targets if t["type"]=="page"),origin="http://localhost",timeout=15);serial=0
                def cmd(method,params=None):
                    nonlocal serial
                    serial+=1;ws.send(json.dumps({"id":serial,"method":method,"params":params or {}}))
                    while True:
                        r=json.loads(ws.recv())
                        if r.get("id")==serial:
                            assert "error" not in r,r
                            return r.get("result",{})
                def js(expression):
                    r=cmd("Runtime.evaluate",{"expression":expression,"returnByValue":True,"awaitPromise":True})
                    assert "exceptionDetails" not in r,r
                    return r["result"].get("value")
                def wait(expression):
                    for _ in range(150):
                        if js(expression):return
                        time.sleep(.1)
                    raise AssertionError(expression)
                cmd("Page.enable")
                for width in [1440,375,320]:
                    cmd("Emulation.setDeviceMetricsOverride",{"width":width,"height":1000,"deviceScaleFactor":1,"mobile":False})
                    for path,name in [("/","inicio"),("/content/blog/index.html","blog"),("/content/posts/bases-de-datos/index.html","articulo")]:
                        cmd("Page.navigate",{"url":f"http://127.0.0.1:{port}"+path})
                        wait('document.readyState === "complete" && document.querySelector(".navbar") !== null')
                        js('[...document.images].forEach(i=>i.loading="eager")')
                        wait('[...document.images].every(i=>i.complete && i.naturalWidth>0)')
                        assert js('document.documentElement.scrollWidth <= document.documentElement.clientWidth'),(width,path)
                        assert not js('[...document.querySelectorAll("a[href]")].some(a=>a.getAttribute("href").includes("/admin"))')
                        if name=="blog":
                            wait('document.querySelectorAll(".quarto-grid-item").length === 8')
                            js('[...document.querySelectorAll(".category")].find(e=>e.textContent.includes("Herramientas de desarrollo")).click()')
                            wait('[...document.querySelectorAll(".quarto-grid-item")].filter(e=>e.getBoundingClientRect().height>0).length === 1')
                            js('[...document.querySelectorAll(".category")].find(e=>e.dataset.category === "").click()')
                            wait('[...document.querySelectorAll(".quarto-grid-item")].filter(e=>e.getBoundingClientRect().height>0).length === 8')
                        height=cmd("Page.getLayoutMetrics")["cssContentSize"]["height"]
                        shot=cmd("Page.captureScreenshot",{"format":"png","captureBeyondViewport":True,"clip":{"x":0,"y":0,"width":width,"height":height,"scale":1}})
                        (captures/f"{name}-{width}.png").write_bytes(base64.b64decode(shot["data"]))
                print("Artefacto OK: inicio, blog y articulo; imagenes locales, ocho tarjetas y filtros; 1440/375/320 px sin desbordamiento.",flush=True)
                cmd("Browser.close")
            finally:
                if browser.poll() is None:browser.terminate()
                browser.wait(timeout=10)
    finally:server.terminate();server.wait(timeout=10)


if __name__=="__main__":main()
