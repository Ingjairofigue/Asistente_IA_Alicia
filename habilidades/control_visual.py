import re
import time
import difflib
import ctypes
from ctypes import wintypes
from sentidos import vision

try:
    import pyautogui
    pyautogui.FAILSAFE = True
    pyautogui.PAUSE = 0.04
    USA_PYAUTOGUI = True
except ImportError:
    USA_PYAUTOGUI = False

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

# Declaración explícita de tipos de 64 bits para evitar truncamiento de punteros en Windows x64
kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
kernel32.GlobalAlloc.restype = wintypes.HGLOBAL

kernel32.GlobalLock.argtypes = [wintypes.HGLOBAL]
kernel32.GlobalLock.restype = wintypes.LPVOID

kernel32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
kernel32.GlobalUnlock.restype = wintypes.BOOL

kernel32.GlobalFree.argtypes = [wintypes.HGLOBAL]
kernel32.GlobalFree.restype = wintypes.HGLOBAL

user32.OpenClipboard.argtypes = [wintypes.HWND]
user32.OpenClipboard.restype = wintypes.BOOL

user32.CloseClipboard.argtypes = []
user32.CloseClipboard.restype = wintypes.BOOL

user32.EmptyClipboard.argtypes = []
user32.EmptyClipboard.restype = wintypes.BOOL

user32.GetClipboardData.argtypes = [wintypes.UINT]
user32.GetClipboardData.restype = wintypes.HANDLE

user32.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
user32.SetClipboardData.restype = wintypes.HANDLE

user32.IsWindowVisible.argtypes = [wintypes.HWND]
user32.IsWindowVisible.restype = wintypes.BOOL

user32.IsIconic.argtypes = [wintypes.HWND]
user32.IsIconic.restype = wintypes.BOOL

user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
user32.ShowWindow.restype = wintypes.BOOL

user32.SetForegroundWindow.argtypes = [wintypes.HWND]
user32.SetForegroundWindow.restype = wintypes.BOOL

user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
user32.GetWindowTextLengthW.restype = ctypes.c_int

user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.GetWindowTextW.restype = ctypes.c_int

user32.SetCursorPos.argtypes = [ctypes.c_int, ctypes.c_int]
user32.SetCursorPos.restype = wintypes.BOOL

user32.mouse_event.argtypes = [wintypes.DWORD, wintypes.DWORD, wintypes.DWORD, wintypes.DWORD, ctypes.c_ulonglong]
user32.mouse_event.restype = None

user32.keybd_event.argtypes = [wintypes.BYTE, wintypes.BYTE, wintypes.DWORD, ctypes.c_ulonglong]
user32.keybd_event.restype = None

# Constantes Win32 para clic y teclado Unicode quirúrgico
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
MOUSEEVENTF_RIGHTDOWN = 0x0008
MOUSEEVENTF_RIGHTUP = 0x0010
MOUSEEVENTF_WHEEL = 0x0800

KEYEVENTF_KEYUP = 0x0002
VK_RETURN = 0x0D
VK_CONTROL = 0x11
VK_A = 0x41
VK_V = 0x56
CF_UNICODETEXT = 13
GMEM_MOVEABLE = 0x0002

SW_RESTORE = 9


def _mover_raton(x, y):
    x, y = int(x), int(y)
    if USA_PYAUTOGUI:
        pyautogui.moveTo(x, y, duration=0.14)
    else:
        user32.SetCursorPos(x, y)


def _hacer_clic(x, y, tipo="clic"):
    x, y = int(x), int(y)
    _mover_raton(x, y)
    time.sleep(0.04)
    if USA_PYAUTOGUI:
        if tipo == "doble_clic":
            pyautogui.doubleClick(x, y)
        elif tipo == "clic_derecho":
            pyautogui.rightClick(x, y)
        else:
            pyautogui.click(x, y)
    else:
        if tipo == "clic_derecho":
            user32.mouse_event(MOUSEEVENTF_RIGHTDOWN, 0, 0, 0, 0)
            user32.mouse_event(MOUSEEVENTF_RIGHTUP, 0, 0, 0, 0)
        elif tipo == "doble_clic":
            for _ in range(2):
                user32.mouse_event(MOUSEEVENTF_LEFTDOWN, 0, 0, 0, 0)
                user32.mouse_event(MOUSEEVENTF_LEFTUP, 0, 0, 0, 0)
                time.sleep(0.05)
        else:
            user32.mouse_event(MOUSEEVENTF_LEFTDOWN, 0, 0, 0, 0)
            user32.mouse_event(MOUSEEVENTF_LEFTUP, 0, 0, 0, 0)


def _obtener_portapapeles_unicode():
    for _ in range(4):
        if user32.OpenClipboard(None):
            try:
                h_data = user32.GetClipboardData(CF_UNICODETEXT)
                if not h_data:
                    return None
                ptr = kernel32.GlobalLock(h_data)
                if not ptr:
                    return None
                try:
                    return ctypes.wstring_at(ptr)
                finally:
                    kernel32.GlobalUnlock(h_data)
            finally:
                user32.CloseClipboard()
        time.sleep(0.02)
    return None


def _establecer_portapapeles_unicode(texto):
    datos = texto.encode("utf-16-le") + b"\x00\x00"
    h_mem = kernel32.GlobalAlloc(GMEM_MOVEABLE, len(datos))
    if not h_mem:
        return False
    ptr = kernel32.GlobalLock(h_mem)
    if not ptr:
        kernel32.GlobalFree(h_mem)
        return False
    ctypes.memmove(ptr, datos, len(datos))
    kernel32.GlobalUnlock(h_mem)

    for _ in range(5):
        if user32.OpenClipboard(None):
            try:
                user32.EmptyClipboard()
                if user32.SetClipboardData(CF_UNICODETEXT, h_mem):
                    return True
            finally:
                user32.CloseClipboard()
        time.sleep(0.03)

    kernel32.GlobalFree(h_mem)
    return False


def _escribir_texto_quirurgico(texto, reemplazar_existente=False):
    """Inserta texto con tildes, 'ñ', emojis y símbolos de código sin errores de distribución de teclado."""
    if not texto:
        return
    if reemplazar_existente:
        user32.keybd_event(VK_CONTROL, 0, 0, 0)
        user32.keybd_event(VK_A, 0, 0, 0)
        time.sleep(0.02)
        user32.keybd_event(VK_A, 0, KEYEVENTF_KEYUP, 0)
        user32.keybd_event(VK_CONTROL, 0, KEYEVENTF_KEYUP, 0)
        time.sleep(0.03)

    respaldo = _obtener_portapapeles_unicode()
    if _establecer_portapapeles_unicode(texto):
        time.sleep(0.04)
        user32.keybd_event(VK_CONTROL, 0, 0, 0)
        user32.keybd_event(VK_V, 0, 0, 0)
        time.sleep(0.03)
        user32.keybd_event(VK_V, 0, KEYEVENTF_KEYUP, 0)
        user32.keybd_event(VK_CONTROL, 0, KEYEVENTF_KEYUP, 0)
        time.sleep(0.08)
        if respaldo is not None:
            _establecer_portapapeles_unicode(respaldo)
    elif USA_PYAUTOGUI:
        pyautogui.write(texto, interval=0.015)


def _presionar_enter():
    user32.keybd_event(VK_RETURN, 0, 0, 0)
    time.sleep(0.02)
    user32.keybd_event(VK_RETURN, 0, KEYEVENTF_KEYUP, 0)


def _ejecutar_atajo(combinacion):
    """Ejecuta combinaciones de teclas como 'ctrl+s', 'alt+tab', 'win+left'."""
    if not combinacion:
        return False
    teclas = [t.strip().lower() for t in re.split(r"[+\s]+", combinacion) if t.strip()]
    if not teclas:
        return False
    if USA_PYAUTOGUI:
        mapa = {"control": "ctrl", "windows": "win", "esc": "escape", "supr": "delete"}
        normalizadas = [mapa.get(t, t) for t in teclas]
        pyautogui.hotkey(*normalizadas)
        return True
    return False


def _enfocar_ventana_por_nombre(nombre_objetivo):
    """Busca una ventana abierta por título parcial y la trae al frente."""
    objetivo_lower = (nombre_objetivo or "").strip().lower()
    if not objetivo_lower:
        return None

    coincidencias = []
    EnumWindowsProc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def callback(hwnd, _lparam):
        if user32.IsWindowVisible(hwnd):
            largo = user32.GetWindowTextLengthW(hwnd)
            if largo > 0:
                buf = ctypes.create_unicode_buffer(largo + 1)
                user32.GetWindowTextW(hwnd, buf, largo + 1)
                titulo = buf.value.strip()
                if titulo and titulo != "Alicia IA" and objetivo_lower in titulo.lower():
                    coincidencias.append((hwnd, titulo))
        return True

    user32.EnumWindows(EnumWindowsProc(callback), 0)
    if not coincidencias:
        return None

    hwnd_elegido, titulo_elegido = coincidencias[0]
    if user32.IsIconic(hwnd_elegido):
        user32.ShowWindow(hwnd_elegido, SW_RESTORE)
    user32.SetForegroundWindow(hwnd_elegido)
    time.sleep(0.20)
    return titulo_elegido


def _limpiar_descripcion_objetivo(objetivo):
    """Extrae palabras clave limpias de descripciones como 'el botón Guardar' o 'campo de búsqueda'."""
    limpio = (objetivo or "").strip()
    limpio = re.sub(
        r"^(?:el|la|los|las|un|una)\s+(?:botón|boton|campo|barra|icono|enlace|pestaña|menú|menu|opción|opcion|cuadro)\s+(?:de\s+|para\s+)?",
        "",
        limpio,
        flags=re.IGNORECASE,
    )
    return limpio.strip().strip("'\"")


def _buscar_en_ui_automation(objetivo, preferir_edicion=False):
    """Busca el control más cercano en el árbol nativo de Windows y devuelve (x, y, etiqueta)."""
    info_ui = vision.obtener_controles_ui(max_controles=80)
    controles = info_ui.get("controles", [])
    if not controles:
        return None

    clave = _limpiar_descripcion_objetivo(objetivo).lower()
    if not clave:
        return None

    es_barra_nav = any(p in (objetivo or "").lower() for p in ("direcciones", "búsqueda", "busqueda", "url", "navegador"))

    mejor_puntaje = 0.0
    mejor_control = None

    for c in controles:
        nombre = (c.get("nombre") or "").strip()
        nombre_lower = nombre.lower()
        tipo = c.get("tipo", "")

        puntaje = 0.0
        if clave == nombre_lower:
            puntaje = 1.0
        elif clave in nombre_lower:
            puntaje = 0.88
        elif nombre_lower in clave and len(nombre_lower) >= 3:
            puntaje = 0.78
        elif es_barra_nav and tipo == "Edit" and any(k in nombre_lower for k in ("direcciones", "búsqueda", "busqueda", "address", "search")):
            puntaje = 0.86
        else:
            puntaje = difflib.SequenceMatcher(None, clave, nombre_lower).ratio()

        if preferir_edicion and tipo in ("Edit", "ComboBox"):
            puntaje += 0.14
        elif not preferir_edicion and tipo in ("Button", "TabItem", "MenuItem", "Hyperlink"):
            puntaje += 0.06

        if puntaje > mejor_puntaje:
            mejor_puntaje = puntaje
            mejor_control = c

    if mejor_control and mejor_puntaje >= 0.62:
        return (
            int(mejor_control["x"]),
            int(mejor_control["y"]),
            f"{mejor_control['tipo']} '{mejor_control['nombre']}'",
        )
    return None


def interactuar_pantalla(accion="clic", objetivo="", texto="", presionar_enter=False, **_kwargs):
    """Control quirúrgico de pantalla: UI Automation -> Visión Calibrada -> Teclado Unicode."""
    acc = (accion or "clic").strip().lower()

    if acc == "enfocar_ventana":
        titulo = _enfocar_ventana_por_nombre(objetivo or texto)
        if titulo:
            return f"🪟 Ventana enfocada: '{titulo}'."
        return f"⚠️ No encontré ninguna ventana abierta que coincida con '{objetivo or texto}'."

    if acc == "atajo":
        combo = (texto or objetivo).strip()
        if _ejecutar_atajo(combo):
            return f"⌨️ Atajo ejecutado: {combo}."
        return f"⚠️ No pude ejecutar el atajo '{combo}'."

    if acc in ("scroll", "desplazar_arriba", "desplazar_abajo"):
        ref = f"{objetivo} {texto}".lower()
        es_arriba = acc == "desplazar_arriba" or any(w in ref for w in ("arriba", "subir", "up"))
        delta = 450 if es_arriba else -450
        if USA_PYAUTOGUI:
            pyautogui.scroll(delta)
        else:
            user32.mouse_event(MOUSEEVENTF_WHEEL, 0, 0, delta, 0)
        return f"🖱️ Desplazamiento {'hacia arriba' if delta > 0 else 'hacia abajo'} ejecutado."

    # Resolver coordenadas exactas (1° UI Automation nativo, 2° Visión con cuadrícula calibrada)
    coords = None
    metodo = ""

    m_coords = re.match(r"^\s*(\d{1,4})\s*[,;xX]\s*(\d{1,4})\s*$", objetivo or "")
    if m_coords:
        coords = (
            int(m_coords.group(1)),
            int(m_coords.group(2)),
            f"coordenadas ({m_coords.group(1)}, {m_coords.group(2)})",
        )
        metodo = "coordenadas directas"
    elif objetivo:
        preferir_edit = acc == "escribir"
        coords = _buscar_en_ui_automation(objetivo, preferir_edicion=preferir_edit)
        if coords:
            metodo = "UI Automation"
        else:
            coords = vision.localizar_elemento_visual(objetivo)
            if coords:
                metodo = "visión calibrada"

    if acc == "mover":
        if not coords:
            return f"⚠️ No logré localizar '{objetivo}' para mover el cursor."
        x, y, etiqueta = coords
        _mover_raton(x, y)
        return f"🖱️ Cursor movido a {etiqueta} ({x}, {y}) vía {metodo}."

    if acc == "escribir":
        destino = ""
        reemplazar = False
        if coords:
            x, y, etiqueta = coords
            _hacer_clic(x, y, tipo="clic")
            time.sleep(0.08)
            destino = f" en {etiqueta} ({x}, {y}) vía {metodo}"
            reemplazar = any(p in (objetivo or "").lower() for p in ("direcciones", "búsqueda", "busqueda", "url"))
        elif objetivo:
            return f"⚠️ No logré localizar '{objetivo}' en pantalla para escribir."

        _escribir_texto_quirurgico(texto, reemplazar_existente=reemplazar)
        extra_enter = ""
        if presionar_enter:
            time.sleep(0.05)
            _presionar_enter()
            extra_enter = " + Enter"
        return f"⌨️ Texto escrito{destino}{extra_enter}: '{texto[:60]}'."

    if not coords:
        return f"⚠️ No logré localizar '{objetivo}' mediante UI Automation ni visión calibrada."

    x, y, etiqueta = coords
    tipo_clic = acc if acc in ("clic", "doble_clic", "clic_derecho") else "clic"
    _hacer_clic(x, y, tipo=tipo_clic)
    return f"🖱️ {tipo_clic.replace('_', ' ').capitalize()} ejecutado en {etiqueta} ({x}, {y}) vía {metodo}."