import os
import ctypes
import subprocess
import urllib.parse
import webbrowser
import pyautogui
from habilidades.archivos import resolver_ruta_archivo

def indexar_programas():
    programas = {}
    rutas = [
        os.path.join(os.environ.get("APPDATA", ""), r"Microsoft\Windows\Start Menu\Programs"),
        os.path.join(os.environ.get("PROGRAMDATA", ""), r"Microsoft\Windows\Start Menu\Programs"),
    ]
    for base in rutas:
        if not os.path.exists(base):
            continue
        for raiz, _, archivos in os.walk(base):
            for arch in archivos:
                if arch.lower().endswith(".lnk"):
                    nombre = os.path.splitext(arch)[0].lower()
                    if not any(x in nombre for x in ["uninstall", "desinstalar", "help", "ayuda", "readme"]):
                        programas[nombre] = os.path.join(raiz, arch)
    return programas

PROGRAMAS_INSTALADOS = indexar_programas()

ALIAS_SISTEMA = {
    "word": "winword", "excel": "excel", "powerpoint": "powerpnt",
    "explorador": "explorer", "archivos": "explorer",
    "administrador de tareas": "taskmgr", "configuracion": "ms-settings:",
    "ajustes": "ms-settings:", "panel de control": "control",
    "cmd": "cmd", "terminal": "wt", "calculadora": "calc",
    "bloc de notas": "notepad", "paint": "mspaint",
}

def leer_portapapeles():
    CF_UNICODETEXT = 13
    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32
    user32.OpenClipboard.argtypes = [ctypes.c_void_p]
    user32.OpenClipboard.restype = ctypes.c_bool
    user32.GetClipboardData.argtypes = [ctypes.c_uint]
    user32.GetClipboardData.restype = ctypes.c_void_p
    kernel32.GlobalLock.argtypes = [ctypes.c_void_p]
    kernel32.GlobalLock.restype = ctypes.c_void_p
    kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]
    kernel32.GlobalUnlock.restype = ctypes.c_bool
    user32.CloseClipboard.restype = ctypes.c_bool

    if not user32.OpenClipboard(None):
        return ""
    try:
        handle = user32.GetClipboardData(CF_UNICODETEXT)
        if not handle:
            return ""
        p_text = kernel32.GlobalLock(handle)
        if not p_text:
            return ""
        try:
            return ctypes.wstring_at(p_text).strip()[:4000]
        finally:
            kernel32.GlobalUnlock(handle)
    finally:
        user32.CloseClipboard()

def copiar_portapapeles(texto):
    try:
        subprocess.run(["clip"], input=texto.strip().encode("utf-16"), check=True)
        print("\n📋 [PORTAPAPELES]: Texto copiado.")
    except Exception as e:
        print(f"⚠️ Error portapapeles: {e}")

def abrir_programa_o_web(objetivo):
    obj = os.path.expandvars(objetivo.strip().strip('"').strip("'"))
    if os.path.splitext(obj)[1].lower() in (".md", ".docx", ".xlsx", ".pdf", ".txt", ".png", ".jpg", ".py"):
        ruta_real = resolver_ruta_archivo(os.path.basename(obj), buscar_existente=True)
        if os.path.exists(ruta_real):
            os.startfile(ruta_real)
            return
    obj = objetivo.strip()
    clave = obj.lower()
    print(f"\n🚀 [ABRIENDO]: {obj}")

    if clave.startswith(("http://", "https://", "www.")):
        webbrowser.open(obj if clave.startswith("http") else f"https://{obj}")
        return
    if clave.startswith("youtube:"):
        q = urllib.parse.quote(obj.split(":", 1)[1].strip())
        webbrowser.open(f"https://www.youtube.com/results?search_query={q}")
        return
    if clave.startswith("google:"):
        q = urllib.parse.quote(obj.split(":", 1)[1].strip())
        webbrowser.open(f"https://www.google.com/search?q={q}")
        return

    sitios = {
        "youtube": "https://www.youtube.com",
        "whatsapp": "https://web.whatsapp.com",
        "google": "https://www.google.com",
        "gmail": "https://mail.google.com",
        "chatgpt": "https://chatgpt.com",
        "netflix": "https://www.netflix.com",
    }
    if clave in sitios:
        webbrowser.open(sitios[clave])
        return
    if clave in ALIAS_SISTEMA:
        os.system(f"start {ALIAS_SISTEMA[clave]}")
        return
    if clave in PROGRAMAS_INSTALADOS:
        os.startfile(PROGRAMAS_INSTALADOS[clave])
        return
    for nombre, ruta in PROGRAMAS_INSTALADOS.items():
        if clave in nombre:
            os.startfile(ruta)
            return
    try:
        os.system(f"start {obj}")
    except Exception as e:
        print(f"⚠️ No pude abrir '{obj}': {e}")

def ejecutar_accion(accion):
    acc = accion.strip().lower()
    print(f"\n🖐️ [ACCIÓN]: {acc}")
    mapa = {
        "subir_volumen": lambda: pyautogui.press("volumeup", presses=5),
        "bajar_volumen": lambda: pyautogui.press("volumedown", presses=5),
        "silenciar": lambda: pyautogui.press("volumemute"),
        "pausar_musica": lambda: pyautogui.press("playpause"),
        "siguiente_cancion": lambda: pyautogui.press("nexttrack"),
        "anterior_cancion": lambda: pyautogui.press("prevtrack"),
        "cerrar_ventana": lambda: pyautogui.hotkey("alt", "f4"),
        "minimizar_todo": lambda: pyautogui.hotkey("win", "d"),
    }
    if acc in mapa:
        mapa[acc]()