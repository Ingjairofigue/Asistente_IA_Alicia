import os
import json
import time
import math
import ctypes
import threading
import functools
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import webview

CARPETA_AVATAR = os.path.dirname(os.path.abspath(__file__))


def _configurar_transparencia_nativa(ventana):
    """Activa transparencia real en WebView2 + WinForms desde el hilo de interfaz."""
    try:
        import System
        from System.Drawing import Color

        form = getattr(ventana, "native", None)
        if form is None:
            from webview.platforms.winforms import BrowserView
            form = BrowserView.instances.get(ventana.uid)
        if form is None:
            return

        def _aplicar_en_ui():
            clave = Color.FromArgb(255, 1, 2, 3)
            form.BackColor = clave
            form.TransparencyKey = clave

            def _buscar_webview(controles):
                for ctrl in controles:
                    if hasattr(ctrl, "DefaultBackgroundColor"):
                        ctrl.DefaultBackgroundColor = Color.Transparent
                    if hasattr(ctrl, "Controls") and ctrl.Controls.Count > 0:
                        _buscar_webview(ctrl.Controls)

            _buscar_webview(form.Controls)

        if form.InvokeRequired:
            form.Invoke(System.Action(_aplicar_en_ui))
        else:
            _aplicar_en_ui()
    except Exception as e:
        print(f"[AVATAR] Aviso al configurar transparencia: {e}")


class _HandlerSilencioso(SimpleHTTPRequestHandler):
    def log_message(self, format, *args):
        pass


class _PuenteJS:
    def __init__(self):
        self.ventana = None

    def cerrar(self):
        if self.ventana:
            self.ventana.destroy()


class Avatar3D:
    def __init__(self, ancho=360, alto=480):
        self.ancho = ancho
        self.alto = alto
        self.puente = _PuenteJS()
        self.ventana = None
        self._servidor = None
        self._puerto = None

    def _iniciar_servidor_local(self):
        handler = functools.partial(_HandlerSilencioso, directory=CARPETA_AVATAR)
        self._servidor = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        self._puerto = self._servidor.server_address[1]
        hilo = threading.Thread(target=self._servidor.serve_forever, daemon=True)
        hilo.start()

    def actualizar_estado(self, estado, volumen=0.0):
        if not self.ventana:
            return
        try:
            js = f"if (window.actualizarAlicia) window.actualizarAlicia({json.dumps(estado)}, {float(volumen):.3f});"
            self.ventana.evaluate_js(js)
        except Exception:
            pass

    def iniciar(self, on_ready=None):
        self._iniciar_servidor_local()
        user32 = ctypes.windll.user32
        scr_w = user32.GetSystemMetrics(0)
        scr_h = user32.GetSystemMetrics(1)
        pos_x = max(0, scr_w - self.ancho - 24)
        pos_y = max(0, scr_h - self.alto - 64)

        def _al_arrancar():
            _configurar_transparencia_nativa(self.ventana)
            if on_ready:
                on_ready()

        self.ventana = webview.create_window(
            title="Alicia 3D",
            url=f"http://127.0.0.1:{self._puerto}/index.html",
            width=self.ancho,
            height=self.alto,
            x=pos_x,
            y=pos_y,
            frameless=True,
            transparent=True,
            on_top=True,
            easy_drag=True,
            js_api=self.puente,
        )
        self.puente.ventana = self.ventana
        webview.start(func=_al_arrancar, gui="edgechromium")


if __name__ == "__main__":
    avatar = Avatar3D()

    def demo_estados():
        time.sleep(2.5)
        avatar.actualizar_estado("ESCUCHANDO", 0.0)
        time.sleep(2.5)
        avatar.actualizar_estado("PROCESANDO", 0.0)
        time.sleep(2.0)
        inicio = time.time()
        while time.time() - inicio < 4.5:
            t = time.time() - inicio
            vol = abs(math.sin(t * 9.0)) * (0.4 + 0.6 * abs(math.cos(t * 3.7)))
            avatar.actualizar_estado("HABLANDO", vol)
            time.sleep(0.05)
        avatar.actualizar_estado("EN ESPERA", 0.0)

    avatar.iniciar(on_ready=demo_estados)
