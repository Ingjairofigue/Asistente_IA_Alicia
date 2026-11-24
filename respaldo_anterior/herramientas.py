import os
import re
import json
import ctypes
import subprocess
import urllib.parse
import webbrowser
import pyautogui
from openai import OpenAI
from dotenv import load_dotenv

try:
    import docx
    from docx.shared import Pt
except ImportError:
    docx = None

try:
    import openpyxl
    from openpyxl.styles import Font
except ImportError:
    openpyxl = None

try:
    from ddgs import DDGS
except ImportError:
    from duckduckgo_search import DDGS

load_dotenv()
ARCHIVO_MEMORIA = "memoria.txt"
BASE_DIR = os.path.dirname(os.path.abspath(__file__))

def _obtener_carpeta_especial(csidl, respaldo):
    """Obtiene la ruta real de Escritorio/Documentos/Descargas en Windows (incluyendo OneDrive)."""
    buf = ctypes.create_unicode_buffer(260)
    if ctypes.windll.shell32.SHGetFolderPathW(None, csidl, None, 0, buf) == 0 and buf.value:
        return buf.value
    return os.path.join(os.path.expanduser("~"), respaldo)

RUTA_ESCRITORIO = _obtener_carpeta_especial(0x0010, "Desktop")
RUTA_DOCUMENTOS = _obtener_carpeta_especial(0x0005, "Documents")
RUTA_DESCARGAS = os.path.join(os.path.expanduser("~"), "Downloads")

def indexar_programas():
    """Escanea el Menú Inicio de Windows para encontrar todos los programas instalados."""
    programas = {}
    rutas_inicio = [
        os.path.join(os.environ.get("APPDATA", ""), r"Microsoft\Windows\Start Menu\Programs"),
        os.path.join(os.environ.get("PROGRAMDATA", ""), r"Microsoft\Windows\Start Menu\Programs"),
    ]
    for ruta_base in rutas_inicio:
        if not os.path.exists(ruta_base):
            continue
        for raiz, _, archivos in os.walk(ruta_base):
            for archivo in archivos:
                if archivo.lower().endswith(".lnk"):
                    nombre = os.path.splitext(archivo)[0].lower()
                    if not any(x in nombre for x in ["uninstall", "desinstalar", "help", "ayuda", "readme"]):
                        programas[nombre] = os.path.join(raiz, archivo)
    return programas

PROGRAMAS_INSTALADOS = indexar_programas()

ALIAS_SISTEMA = {
    "word": "winword",
    "excel": "excel",
    "powerpoint": "powerpnt",
    "explorador": "explorer",
    "archivos": "explorer",
    "administrador de tareas": "taskmgr",
    "configuracion": "ms-settings:",
    "ajustes": "ms-settings:",
    "panel de control": "control",
    "cmd": "cmd",
    "terminal": "wt",
    "calculadora": "calc",
    "bloc de notas": "notepad",
    "paint": "mspaint",
}

def leer_portapapeles():
    """Lee de forma nativa el texto copiado actualmente en el portapapeles de Windows."""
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
    """Copia un texto generado por Alis al portapapeles listo para pegar con Ctrl+V."""
    try:
        subprocess.run(
            ["clip"],
            input=texto.strip().encode("utf-16"),
            check=True
        )
        print("\n📋 [PORTAPAPELES]: Texto copiado y listo para pegar.")
    except Exception as e:
        print(f"⚠️ Error al copiar al portapapeles: {e}")

def cargar_memoria():
    if not os.path.exists(ARCHIVO_MEMORIA):
        return "Aún no conoces al usuario."
    with open(ARCHIVO_MEMORIA, "r", encoding="utf-8") as f:
        return f.read()

def guardar_recuerdo(texto):
    with open(ARCHIVO_MEMORIA, "a", encoding="utf-8") as f:
        f.write(f"- {texto}\n")
    print(f"\n💾 [MEMORIA ACTUALIZADA]: Alis ha recordado: {texto}")

def buscar_internet(consulta):
    print(f"\n🌐 [BUSCANDO EN INTERNET]: {consulta}")
    try:
        resultados = DDGS().text(consulta, region="co-es", max_results=4)
        if not resultados:
            return "No se encontraron resultados recientes en internet."
        
        resumen = []
        for r in resultados:
            titulo = r.get("title", "")
            cuerpo = r.get("body", "")
            resumen.append(f"- {titulo}: {cuerpo}")
        return "\n".join(resumen)
    except Exception as e:
        return f"Error al consultar internet: {e}"

# ==========================================================
# GESTOR DE CREACIÓN Y EDICIÓN DE ARCHIVOS
# ==========================================================

def _resolver_ruta_archivo(referencia, es_edicion=False):
    """Convierte nombres naturales ('escritorio/carta.docx', 'notas.txt') en rutas reales."""
    ref = referencia.strip().strip('"').strip("'")
    
    # Si ya es una ruta absoluta válida
    if os.path.isabs(ref):
        return ref

    ref_norm = ref.replace("\\", "/")
    partes = ref_norm.split("/", 1)
    carpeta_clave = partes[0].lower()

    mapa_carpetas = {
        "escritorio": RUTA_ESCRITORIO,
        "desktop": RUTA_ESCRITORIO,
        "documentos": RUTA_DOCUMENTOS,
        "documents": RUTA_DOCUMENTOS,
        "descargas": RUTA_DESCARGAS,
        "downloads": RUTA_DESCARGAS,
        "alis": BASE_DIR,
        "proyecto": BASE_DIR,
    }

    if len(partes) == 2 and carpeta_clave in mapa_carpetas:
        return os.path.join(mapa_carpetas[carpeta_clave], partes[1])

    # Si es edición y solo dieron el nombre, lo buscamos en Escritorio, Documentos, Descargas y BASE_DIR
    if es_edicion:
        nombre_buscar = ref.lower()
        carpetas_busqueda = [RUTA_ESCRITORIO, RUTA_DOCUMENTOS, RUTA_DESCARGAS, BASE_DIR]
        # 1. Coincidencia exacta
        for carpeta in carpetas_busqueda:
            candidato = os.path.join(carpeta, ref)
            if os.path.exists(candidato):
                return candidato
        # 2. Coincidencia parcial (ej. "carta" encuentra "carta_presentacion.docx")
        for carpeta in carpetas_busqueda:
            if not os.path.exists(carpeta):
                continue
            for archivo in os.listdir(carpeta):
                if nombre_buscar in archivo.lower() and os.path.isfile(os.path.join(carpeta, archivo)):
                    return os.path.join(carpeta, archivo)

    # Por defecto al crear sin ruta específica, guardamos en el Escritorio para visibilidad inmediata
    return os.path.join(RUTA_ESCRITORIO, ref)

def _leer_archivo_existente(ruta):
    """Lee el contenido de Word, Excel o cualquier archivo de texto/código."""
    ext = os.path.splitext(ruta)[1].lower()
    if ext == ".docx":
        if docx is None:
            return None, "Falta instalar la librería python-docx."
        doc = docx.Document(ruta)
        lineas = []
        for p in doc.paragraphs:
            texto = p.text.strip()
            if not texto:
                continue
            estilo = p.style.name.lower() if p.style else ""
            if "heading 1" in estilo:
                lineas.append(f"# {texto}")
            elif "heading 2" in estilo:
                lineas.append(f"## {texto}")
            elif "heading 3" in estilo:
                lineas.append(f"### {texto}")
            elif "list" in estilo:
                lineas.append(f"- {texto}")
            else:
                lineas.append(texto)
        for tabla in doc.tables:
            for fila in tabla.rows:
                lineas.append(" | ".join(celda.text.strip() for celda in fila.cells))
        return "\n".join(lineas), None

    elif ext == ".xlsx":
        if openpyxl is None:
            return None, "Falta instalar la librería openpyxl."
        wb = openpyxl.load_workbook(ruta, data_only=True)
        salida = []
        for hoja in wb.sheetnames:
            salida.append(f"[HOJA: {hoja}]")
            ws = wb[hoja]
            for fila in ws.iter_rows(values_only=True):
                if any(v is not None for v in fila):
                    salida.append(" | ".join("" if v is None else str(v) for v in fila))
        return "\n".join(salida), None

    else:
        with open(ruta, "r", encoding="utf-8", errors="replace") as f:
            return f.read(), None

def _agregar_texto_con_negritas(parrafo, texto):
    """Convierte fragmentos **en negrita** en formato real de Word."""
    partes = re.split(r'(\*\*.*?\*\*)', texto)
    for parte in partes:
        if parte.startswith("**") and parte.endswith("**") and len(parte) > 4:
            run = parrafo.add_run(parte[2:-2])
            run.bold = True
        else:
            parrafo.add_run(parte)

def _escribir_archivo(ruta, contenido):
    """Escribe el contenido en Word (.docx), Excel (.xlsx) o cualquier archivo de texto/código."""
    os.makedirs(os.path.dirname(os.path.abspath(ruta)), exist_ok=True)
    ext = os.path.splitext(ruta)[1].lower()

    if ext == ".docx":
        if docx is None:
            return "Falta instalar la librería python-docx."
        doc = docx.Document()
        estilo_normal = doc.styles["Normal"]
        estilo_normal.font.name = "Calibri"
        estilo_normal.font.size = Pt(11)

        for linea in contenido.splitlines():
            linea_strip = linea.strip()
            if not linea_strip:
                continue
            if linea_strip.startswith("### "):
                doc.add_heading(linea_strip[4:], level=3)
            elif linea_strip.startswith("## "):
                doc.add_heading(linea_strip[3:], level=2)
            elif linea_strip.startswith("# "):
                doc.add_heading(linea_strip[2:], level=1)
            elif linea_strip.startswith("- ") or linea_strip.startswith("* "):
                p = doc.add_paragraph(style="List Bullet")
                _agregar_texto_con_negritas(p, linea_strip[2:])
            elif re.match(r'^\d+\.\s+', linea_strip):
                texto_item = re.sub(r'^\d+\.\s+', '', linea_strip)
                p = doc.add_paragraph(style="List Number")
                _agregar_texto_con_negritas(p, texto_item)
            else:
                p = doc.add_paragraph()
                _agregar_texto_con_negritas(p, linea_strip)

        doc.save(ruta)
        return None

    elif ext == ".xlsx":
        if openpyxl is None:
            return "Falta instalar la librería openpyxl."
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Datos"
        filas_escritas = 0

        for linea in contenido.splitlines():
            linea_strip = linea.strip()
            if not linea_strip:
                continue
            if linea_strip.startswith("[HOJA:") and linea_strip.endswith("]"):
                nombre_hoja = linea_strip[6:-1].strip()[:31]
                if filas_escritas == 0:
                    ws.title = nombre_hoja
                else:
                    ws = wb.create_sheet(title=nombre_hoja)
                    filas_escritas = 0
                continue

            separador = "|" if "|" in linea_strip else (";" if ";" in linea_strip else ",")
            celdas = [c.strip() for c in linea_strip.split(separador)]
            ws.append(celdas)
            filas_escritas += 1
            if filas_escritas == 1:
                for cell in ws[1]:
                    cell.font = Font(bold=True)

        for hoja in wb.worksheets:
            for col in hoja.columns:
                max_len = max((len(str(c.value or "")) for c in col), default=10)
                hoja.column_dimensions[col[0].column_letter].width = min(max_len + 4, 45)

        wb.save(ruta)
        return None

    else:
        with open(ruta, "w", encoding="utf-8") as f:
            f.write(contenido)
        return None

def gestionar_archivo(modo, especificacion):
    """
    Crea o edita cualquier archivo (.docx, .xlsx, .txt, .py, .md, etc.).
    Formato esperado de especificacion: 'nombre_o_ruta | descripcion_o_cambios'
    """
    if "|" in especificacion:
        ref_archivo, instruccion = [x.strip() for x in especificacion.split("|", 1)]
    else:
        ref_archivo, instruccion = especificacion.strip(), "Generar contenido completo según lo pedido."

    es_edicion = (modo == "editar")
    ruta = _resolver_ruta_archivo(ref_archivo, es_edicion=es_edicion)

    # Si no puso extensión al crear, asumimos .docx si menciona word o .txt por defecto
    if not os.path.splitext(ruta)[1]:
        ruta += ".docx" if "word" in instruccion.lower() else ".txt"

    print(f"\n📄 [ARCHIVO - {modo.upper()}]: {ruta}")

    contenido_previo = ""
    if es_edicion:
        if not os.path.exists(ruta):
            return f"No encontré el archivo '{os.path.basename(ruta)}' en el Escritorio ni en Documentos."
        contenido_previo, err = _leer_archivo_existente(ruta)
        if err:
            return f"No pude leer el archivo: {err}"

    ext = os.path.splitext(ruta)[1].lower()
    if ext == ".docx":
        reglas_formato = (
            "Escribe el documento completo bien redactado y estructurado usando formato Markdown limpio "
            "(# para título principal, ## para subtítulos, - para listas con viñetas y **texto** para negritas). "
            "No incluyas bloques de código ```."
        )
    elif ext == ".xlsx":
        reglas_formato = (
            "Escribe los datos en formato de tabla separados por '|' (una fila por línea, la primera línea debe ser el encabezado). "
            "Si necesitas varias hojas, usa '[HOJA: Nombre]' antes de las filas de cada hoja."
        )
    else:
        reglas_formato = (
            "Escribe ÚNICAMENTE el contenido exacto del archivo (código fuente, texto plano, JSON, HTML, etc.) "
            "sin envolverlo en bloques ``` ni añadir explicaciones."
        )

    client_archivo = OpenAI(api_key=os.getenv("DEEPSEEK_KEY"), base_url="https://api.deepseek.com/v1")

    if es_edicion:
        prompt_user = (
            f"Archivo: {os.path.basename(ruta)}\n"
            f"Instrucción de edición del usuario: {instruccion}\n\n"
            f"=== CONTENIDO ACTUAL DEL ARCHIVO ===\n{contenido_previo}\n\n"
            f"=== REGLAS ===\n{reglas_formato}\n"
            "Devuelve un JSON con dos claves: 'contenido' (el archivo completo ya modificado) y 'abrir' (booleano, true si conviene abrirlo ahora)."
        )
    else:
        prompt_user = (
            f"Archivo a crear: {os.path.basename(ruta)}\n"
            f"Contenido solicitado por el usuario: {instruccion}\n\n"
            f"=== REGLAS ===\n{reglas_formato}\n"
            "Devuelve un JSON con dos claves: 'contenido' (el contenido completo del archivo) y 'abrir' (booleano, true si es un documento visual como Word/Excel o si el usuario pidió abrirlo)."
        )

    try:
        resp = client_archivo.chat.completions.create(
            model="deepseek-chat",
            messages=[
                {"role": "system", "content": "Eres un generador experto de archivos y documentos. Respondes estrictamente en formato JSON válido."},
                {"role": "user", "content": prompt_user}
            ],
            response_format={"type": "json_object"}
        )
        datos = json.loads(resp.choices[0].message.content)
        contenido_final = datos.get("contenido", "")
        abrir_despues = datos.get("abrir", ext in (".docx", ".xlsx"))

        if not contenido_final:
            return "No pude generar contenido válido para el archivo."

        error_escritura = _escribir_archivo(ruta, contenido_final)
        if error_escritura:
            return f"Error al guardar el archivo: {error_escritura}"

        if abrir_despues:
            try:
                os.startfile(ruta)
            except Exception:
                pass

        ubicacion = "en tu Escritorio" if os.path.dirname(ruta) == RUTA_ESCRITORIO else f"en {os.path.dirname(ruta)}"
        accion_txt = "actualizado" if es_edicion else "creado"
        return f"Archivo '{os.path.basename(ruta)}' {accion_txt} correctamente {ubicacion}."

    except PermissionError:
        return f"No pude guardar '{os.path.basename(ruta)}' porque está abierto en otro programa. Ciérralo e inténtalo de nuevo."
    except Exception as e:
        return f"Ocurrió un error al procesar el archivo: {e}"

# ==========================================================
# CONTROL DE PROGRAMAS Y SISTEMA
# ==========================================================

def abrir_programa_o_web(objetivo):
    """Abre cualquier programa instalado en el PC, página web o búsqueda directa."""
    objetivo_limpio = objetivo.strip()
    clave = objetivo_limpio.lower()
    print(f"\n🚀 [ABRIENDO]: {objetivo_limpio}")

    if clave.startswith("http://") or clave.startswith("https://") or clave.startswith("www."):
        url = objetivo_limpio if clave.startswith("http") else f"https://{objetivo_limpio}"
        webbrowser.open(url)
        return

    if clave.startswith("youtube:"):
        busqueda = urllib.parse.quote(objetivo_limpio.split(":", 1)[1].strip())
        webbrowser.open(f"https://www.youtube.com/results?search_query={busqueda}")
        return
    if clave.startswith("google:"):
        busqueda = urllib.parse.quote(objetivo_limpio.split(":", 1)[1].strip())
        webbrowser.open(f"https://www.google.com/search?q={busqueda}")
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

    for nombre_prog, ruta in PROGRAMAS_INSTALADOS.items():
        if clave in nombre_prog:
            os.startfile(ruta)
            return

    try:
        os.system(f"start {objetivo_limpio}")
    except Exception as e:
        print(f"⚠️ No pude abrir '{objetivo_limpio}': {e}")

def ejecutar_accion(accion):
    accion = accion.strip().lower()
    print(f"\n🖐️ [ACCIÓN EJECUTADA]: {accion}")
    
    if accion == "subir_volumen":
        pyautogui.press("volumeup", presses=5)
    elif accion == "bajar_volumen":
        pyautogui.press("volumedown", presses=5)
    elif accion == "silenciar":
        pyautogui.press("volumemute")
    elif accion == "pausar_musica":
        pyautogui.press("playpause")
    elif accion == "siguiente_cancion":
        pyautogui.press("nexttrack")
    elif accion == "anterior_cancion":
        pyautogui.press("prevtrack")
    elif accion == "cerrar_ventana":
        pyautogui.hotkey("alt", "f4")
    elif accion == "minimizar_todo":
        pyautogui.hotkey("win", "d")
    elif accion == "cerrar_asistente":
        pass
    else:
        print(f"⚠️ Acción no reconocida: {accion}")