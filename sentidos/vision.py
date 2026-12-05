import os
import io
import json
import base64
import ctypes
from ctypes import wintypes
import subprocess
import urllib.request
import urllib.error
from PIL import Image, ImageGrab, ImageDraw, ImageFont
from openai import OpenAI
import config

try:
    import uiautomation as auto
    USA_UIA_NATIVO = True
except ImportError:
    auto = None
    USA_UIA_NATIVO = False

# Activar conciencia de DPI para que captura, UI Automation y clic coincidan 1:1 en pantallas 125%/150%
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass

user32 = ctypes.windll.user32
dwmapi = getattr(ctypes.windll, "dwmapi", None)

GW_HWNDNEXT = 2
DWMWA_EXTENDED_FRAME_BOUNDS = 9

# Caché en memoria del modelo Gemini validado en tu cuenta
_MODELO_GEMINI_ACTIVO = None

TIPOS_UI_VALIDOS = {
    "ButtonControl": "Button",
    "EditControl": "Edit",
    "TabItemControl": "TabItem",
    "MenuItemControl": "MenuItem",
    "HyperlinkControl": "Hyperlink",
    "CheckBoxControl": "CheckBox",
    "RadioButtonControl": "RadioButton",
    "ComboBoxControl": "ComboBox",
    "ListItemControl": "ListItem",
}


def _obtener_titulo_ventana(hwnd):
    if not hwnd:
        return ""
    largo = user32.GetWindowTextLengthW(hwnd)
    if largo <= 0:
        return ""
    buf = ctypes.create_unicode_buffer(largo + 1)
    user32.GetWindowTextW(hwnd, buf, largo + 1)
    return buf.value.strip()


def _obtener_rect_ventana(hwnd):
    """Obtiene los límites reales visibles de una ventana (sin sombras invisibles de Windows)."""
    rect = wintypes.RECT()
    exito_dwm = False
    if dwmapi:
        res = dwmapi.DwmGetWindowAttribute(
            wintypes.HWND(hwnd),
            wintypes.DWORD(DWMWA_EXTENDED_FRAME_BOUNDS),
            ctypes.byref(rect),
            ctypes.sizeof(rect),
        )
        exito_dwm = res == 0
    if not exito_dwm:
        user32.GetWindowRect(hwnd, ctypes.byref(rect))
    return (int(rect.left), int(rect.top), int(rect.right), int(rect.bottom))


def obtener_ventana_objetivo():
    """Devuelve (hwnd, titulo, (left, top, right, bottom)) ignorando el HUD flotante de Alicia."""
    hwnd = user32.GetForegroundWindow()
    visitados = 0
    while hwnd and visitados < 25:
        visitados += 1
        titulo = _obtener_titulo_ventana(hwnd)
        visible = bool(user32.IsWindowVisible(hwnd))
        minimizada = bool(user32.IsIconic(hwnd))
        if visible and not minimizada and titulo and titulo != "Alicia IA":
            l, t, r, b = _obtener_rect_ventana(hwnd)
            if (r - l) > 120 and (b - t) > 80:
                return hwnd, titulo, (l, t, r, b)
        hwnd = user32.GetWindow(hwnd, GW_HWNDNEXT)

    ancho = user32.GetSystemMetrics(0)
    alto = user32.GetSystemMetrics(1)
    return 0, "Escritorio", (0, 0, ancho, alto)


def _obtener_controles_ui_nativo(hwnd, titulo, max_controles):
    """Recorre el árbol UI Automation en memoria (< 60ms) sin lanzar subprocesos PowerShell."""
    controles = []
    with auto.UIAutomationInitializerInThread():
        raiz = auto.ControlFromHandle(hwnd)
        if not raiz:
            return {"ventana": titulo, "controles": []}

        cola = [(raiz, 0)]
        visitados = 0
        while cola and len(controles) < max_controles and visitados < 900:
            actual, prof = cola.pop(0)
            visitados += 1
            try:
                tipo_raw = actual.ControlTypeName
                if tipo_raw in TIPOS_UI_VALIDOS and not actual.IsOffscreen:
                    rect = actual.BoundingRectangle
                    w = rect.right - rect.left
                    h = rect.bottom - rect.top
                    if w >= 6 and h >= 6:
                        nombre = " ".join((actual.Name or "").split())
                        auto_id = " ".join((actual.AutomationId or "").split())
                        etiqueta = nombre or auto_id
                        if etiqueta:
                            controles.append({
                                "tipo": TIPOS_UI_VALIDOS[tipo_raw],
                                "nombre": etiqueta,
                                "x": int(rect.left + w / 2),
                                "y": int(rect.top + h / 2),
                                "w": int(w),
                                "h": int(h),
                            })
                if prof < 10:
                    for hijo in actual.GetChildren():
                        cola.append((hijo, prof + 1))
            except Exception:
                continue

    return {"ventana": titulo, "controles": controles}


def _obtener_controles_ui_powershell(hwnd, titulo, max_controles):
    script_ps = f"""
    Add-Type -AssemblyName UIAutomationClient
    Add-Type -AssemblyName UIAutomationTypes
    $hwnd = [IntPtr]{hwnd}
    $root = [System.Windows.Automation.AutomationElement]::FromHandle($hwnd)
    if ($null -eq $root) {{ exit 0 }}

    $cond = [System.Windows.Automation.Condition]::TrueCondition
    $all = $root.FindAll([System.Windows.Automation.TreeScope]::Descendants, $cond)

    $tiposValidos = @(
        'ControlType.Button', 'ControlType.Edit', 'ControlType.TabItem',
        'ControlType.MenuItem', 'ControlType.Hyperlink', 'ControlType.CheckBox',
        'ControlType.RadioButton', 'ControlType.ComboBox', 'ControlType.ListItem'
    )

    $lista = New-Object System.Collections.Generic.List[Object]
    foreach ($el in $all) {{
        if ($lista.Count -ge {max_controles}) {{ break }}
        try {{
            $ct = $el.Current.ControlType.ProgrammaticName
            if ($tiposValidos -notcontains $ct) {{ continue }}
            if ($el.Current.IsOffscreen) {{ continue }}
            $rect = $el.Current.BoundingRectangle
            if ($rect.Width -lt 6 -or $rect.Height -lt 6) {{ continue }}

            $nombre = ($el.Current.Name -replace '\\s+', ' ').Trim()
            $autoId = ($el.Current.AutomationId -replace '\\s+', ' ').Trim()
            if ([string]::IsNullOrWhiteSpace($nombre) -and [string]::IsNullOrWhiteSpace($autoId)) {{ continue }}

            $cx = [int]($rect.X + ($rect.Width / 2))
            $cy = [int]($rect.Y + ($rect.Height / 2))
            $lista.Add([PSCustomObject]@{{
                tipo = $ct.Replace('ControlType.', '')
                nombre = if ($nombre) {{ $nombre }} else {{ $autoId }}
                x = $cx
                y = $cy
                w = [int]$rect.Width
                h = [int]$rect.Height
            }})
        }} catch {{}}
    }}
    $lista | ConvertTo-Json -Compress
    """

    try:
        startupinfo = subprocess.STARTUPINFO()
        startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        res = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", script_ps],
            capture_output=True,
            text=True,
            timeout=3.5,
            startupinfo=startupinfo,
        )
        salida = (res.stdout or "").strip()
        if not salida:
            return {"ventana": titulo, "controles": []}
        datos = json.loads(salida)
        if isinstance(datos, dict):
            datos = [datos]
        return {"ventana": titulo, "controles": datos}
    except Exception:
        return {"ventana": titulo, "controles": []}


def obtener_controles_ui(max_controles=65):
    """Extrae controles interactivos de la ventana activa con sus coordenadas exactas mediante UI Automation."""
    hwnd, titulo, _ = obtener_ventana_objetivo()
    if not hwnd:
        return {"ventana": titulo, "controles": []}

    if USA_UIA_NATIVO:
        try:
            return _obtener_controles_ui_nativo(hwnd, titulo, max_controles)
        except Exception:
            pass

    return _obtener_controles_ui_powershell(hwnd, titulo, max_controles)


def _dibujar_cuadricula_calibrada(img, offset_x, offset_y, escala):
    """Dibuja una cuadrícula ligera con coordenadas reales de pantalla para precisión visual."""
    copia = img.convert("RGBA")
    capa = Image.new("RGBA", copia.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(capa)
    w, h = copia.size

    paso = 160
    color_linea = (56, 189, 248, 55)
    color_etiqueta = (15, 23, 42, 185)
    color_texto = (125, 211, 252, 235)

    try:
        fuente = ImageFont.truetype("segoeui.ttf", 11)
    except Exception:
        fuente = ImageFont.load_default()

    for x in range(paso, w, paso):
        draw.line([(x, 0), (x, h)], fill=color_linea, width=1)
        real_x = int(offset_x + (x / escala))
        draw.rectangle([x + 2, 2, x + 44, 16], fill=color_etiqueta)
        draw.text((x + 4, 3), f"x:{real_x}", fill=color_texto, font=fuente)

    for y in range(paso, h, paso):
        draw.line([(0, y), (w, y)], fill=color_linea, width=1)
        real_y = int(offset_y + (y / escala))
        draw.rectangle([2, y + 2, 46, y + 16], fill=color_etiqueta)
        draw.text((4, y + 3), f"y:{real_y}", fill=color_texto, font=fuente)

    combinada = Image.alpha_composite(copia, capa).convert("RGB")
    return combinada


def capturar_contexto(modo="ventana_activa", con_cuadricula=True):
    """Captura la región solicitada y devuelve (imagen_pil, metadatos_dict)."""
    hwnd, titulo, (l, t, r, b) = obtener_ventana_objetivo()

    if modo == "pantalla_completa":
        ancho_s = user32.GetSystemMetrics(0)
        alto_s = user32.GetSystemMetrics(1)
        bbox = (0, 0, ancho_s, alto_s)
        titulo_ctx = "Pantalla completa"
    elif modo == "zoom_cursor":
        pt = wintypes.POINT()
        user32.GetCursorPos(ctypes.byref(pt))
        ancho_s = user32.GetSystemMetrics(0)
        alto_s = user32.GetSystemMetrics(1)
        radio = 320
        bbox = (
            max(0, pt.x - radio),
            max(0, pt.y - radio),
            min(ancho_s, pt.x + radio),
            min(alto_s, pt.y + radio),
        )
        titulo_ctx = f"Zoom alrededor del cursor ({pt.x}, {pt.y})"
    else:
        ancho_s = user32.GetSystemMetrics(0)
        alto_s = user32.GetSystemMetrics(1)
        bbox = (max(0, l), max(0, t), min(ancho_s, r), min(alto_s, b))
        titulo_ctx = titulo

    img = ImageGrab.grab(bbox=bbox, all_screens=True)
    orig_w, orig_h = img.size

    max_lado = 1440
    escala = 1.0
    if max(orig_w, orig_h) > max_lado:
        escala = max_lado / float(max(orig_w, orig_h))
        nuevo_tam = (int(orig_w * escala), int(orig_h * escala))
        img = img.resize(nuevo_tam, Image.Resampling.LANCZOS)

    if con_cuadricula:
        img = _dibujar_cuadricula_calibrada(img, bbox[0], bbox[1], escala)

    meta = {
        "ventana": titulo_ctx,
        "bbox": bbox,
        "escala": escala,
    }
    return img, meta


def _imagen_a_base64(img):
    buffer = io.BytesIO()
    img.save(buffer, format="JPEG", quality=84, optimize=True)
    return base64.b64encode(buffer.getvalue()).decode("utf-8")


def _descubrir_modelos_gemini(api_key):
    """Consulta la API de Gemini y ordena los modelos multimodales disponibles en tu clave."""
    global _MODELO_GEMINI_ACTIVO
    candidatos = []
    if _MODELO_GEMINI_ACTIVO:
        candidatos.append(_MODELO_GEMINI_ACTIVO)

    modelo_env = os.getenv("MODELO_VISION", "").strip()
    if modelo_env:
        nombre_norm = modelo_env if modelo_env.startswith("models/") else f"models/{modelo_env}"
        if nombre_norm not in candidatos:
            candidatos.append(nombre_norm)

    try:
        req = urllib.request.Request(
            "https://generativelanguage.googleapis.com/v1beta/models",
            headers={"x-goog-api-key": api_key},
            method="GET",
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode("utf-8"))

        excluidos = ("embedding", "imagen", "veo", "tts", "audio", "aqa", "bisect", "robotics", "gemma")
        flash_encontrados = []
        otros_encontrados = []

        for m in data.get("models", []):
            nombre = m.get("name", "")
            metodos = m.get("supportedGenerationMethods", [])
            if "generateContent" not in metodos:
                continue
            nl = nombre.lower()
            if any(ex in nl for ex in excluidos):
                continue
            if "flash" in nl:
                flash_encontrados.append(nombre)
            elif "gemini" in nl:
                otros_encontrados.append(nombre)

        flash_encontrados.sort(reverse=True)
        otros_encontrados.sort(reverse=True)

        for nombre in flash_encontrados + otros_encontrados:
            if nombre not in candidatos:
                candidatos.append(nombre)
    except Exception:
        pass

    for respaldo in (
        "models/gemini-2.5-flash",
        "models/gemini-3-flash-preview",
        "models/gemini-2.0-flash",
    ):
        if respaldo not in candidatos:
            candidatos.append(respaldo)

    return candidatos


def _llamar_vlm(prompt, b64_jpeg, max_tokens=900, temperatura=0.1):
    global _MODELO_GEMINI_ACTIVO
    gemini_key = (
        getattr(config, "GEMINI_API_KEY", None)
        or os.getenv("GEMINI_API_KEY")
        or os.getenv("GEMINI_KEY")
        or ""
    ).strip().strip('"').strip("'")

    api_key = (
        getattr(config, "VISION_API_KEY", None)
        or os.getenv("VISION_API_KEY")
        or gemini_key
        or getattr(config, "OPENAI_API_KEY", None)
        or os.getenv("OPENAI_API_KEY")
        or ""
    ).strip().strip('"').strip("'")

    if not api_key:
        raise RuntimeError("No hay GEMINI_KEY ni VISION_API_KEY configurada en .env")

    # API nativa REST de Google Gemini con encabezado x-goog-api-key
    if api_key.startswith("AIza") or api_key == gemini_key:
        modelos_gemini = _descubrir_modelos_gemini(api_key)
        ultimo_error = None

        for modelo_path in modelos_gemini:
            if not modelo_path.startswith("models/"):
                modelo_path = f"models/{modelo_path}"
            url = f"https://generativelanguage.googleapis.com/v1beta/{modelo_path}:generateContent"
            payload = {
                "contents": [
                    {
                        "parts": [
                            {"text": prompt},
                            {"inlineData": {"mimeType": "image/jpeg", "data": b64_jpeg}},
                        ]
                    }
                ],
                "generationConfig": {
                    "temperature": temperatura,
                    "maxOutputTokens": max_tokens,
                },
            }
            req = urllib.request.Request(
                url,
                data=json.dumps(payload).encode("utf-8"),
                headers={
                    "Content-Type": "application/json",
                    "x-goog-api-key": api_key,
                },
                method="POST",
            )
            try:
                with urllib.request.urlopen(req, timeout=25) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                candidatos = data.get("candidates", [])
                if candidatos:
                    partes = candidatos[0].get("content", {}).get("parts", [])
                    texto = "".join(p.get("text", "") for p in partes).strip()
                    if texto:
                        if _MODELO_GEMINI_ACTIVO != modelo_path:
                            _MODELO_GEMINI_ACTIVO = modelo_path
                            print(f"👁️ [VISIÓN]: Conectada con {modelo_path}")
                        return texto
            except urllib.error.HTTPError as he:
                detalle = he.read().decode("utf-8", errors="ignore")
                ultimo_error = f"HTTP {he.code} en {modelo_path}: {detalle[:220]}"
            except Exception as ex:
                ultimo_error = f"{modelo_path}: {ex}"

        raise RuntimeError(ultimo_error or "Gemini no devolvió respuesta visual.")

    # Proveedor OpenAI-compatible (OpenAI, OpenRouter, etc.)
    base_url = (
        getattr(config, "VISION_BASE_URL", None)
        or os.getenv("VISION_BASE_URL")
        or "https://api.openai.com/v1"
    )
    modelo = (
        getattr(config, "MODELO_VISION", None)
        or os.getenv("MODELO_VISION")
        or "gpt-4o-mini"
    )
    cliente = OpenAI(api_key=api_key, base_url=base_url, timeout=25.0)
    resp = cliente.chat.completions.create(
        model=modelo,
        messages=[
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64_jpeg}"}},
                ],
            }
        ],
        temperature=temperatura,
        max_tokens=max_tokens,
    )
    return (resp.choices[0].message.content or "").strip()


def _formatear_resumen_ui(info_ui, limite=35):
    controles = info_ui.get("controles", [])
    if not controles:
        return "Sin controles nativos expuestos."
    lineas = [
        f"- [{c['tipo']}] '{c['nombre']}' en ({c['x']}, {c['y']})"
        for c in controles[:limite]
    ]
    return "\n".join(lineas)


def leer_pantalla(pregunta="Describe qué hay en pantalla.", modo="ventana_activa"):
    """Analiza dinámicamente la ventana activa o pantalla usando UI Automation + Visión calibrada."""
    info_ui = obtener_controles_ui(max_controles=60)
    resumen_ui = _formatear_resumen_ui(info_ui)

    if modo == "inspeccionar_ui":
        return f"🪟 Ventana activa: {info_ui['ventana']}\nControles interactivos detectados:\n{resumen_ui}"

    img, meta = capturar_contexto(modo=modo, con_cuadricula=True)
    b64 = _imagen_a_base64(img)

    prompt_usuario = (
        f"Contexto visual: '{meta['ventana']}' (región pantalla {meta['bbox']}).\n"
        f"Controles UI detectados con coordenadas reales:\n{resumen_ui}\n\n"
        f"Pregunta del usuario: {pregunta}\n"
        "Responde de forma directa, precisa y concisa. Si identificas elementos interactivos, menciona su ubicación exacta."
    )

    try:
        return _llamar_vlm(prompt_usuario, b64, max_tokens=900, temperatura=0.1)
    except Exception as e:
        print(f"⚠️ [VISIÓN]: {e}")
        return (
            f"🪟 Ventana activa: '{info_ui['ventana']}' (error en modelo visual: {e}).\n"
            f"Controles visibles detectados:\n{resumen_ui}"
        )


def localizar_elemento_visual(objetivo):
    """Usa la cuadrícula calibrada + VLM para devolver coordenadas exactas (x, y) de un elemento visual."""
    img, meta = capturar_contexto(modo="ventana_activa", con_cuadricula=True)
    b64 = _imagen_a_base64(img)
    l, t, r, b = meta["bbox"]

    prompt = (
        f"Localiza el centro exacto del elemento: '{objetivo}'.\n"
        f"La imagen cubre la región de pantalla desde x={l}, y={t} hasta x={r}, y={b}, "
        "y tiene etiquetas azules con las coordenadas reales de pantalla.\n"
        "Devuelve ÚNICAMENTE un JSON válido con este formato exacto sin texto adicional:\n"
        '{"encontrado": true, "x": 540, "y": 320, "descripcion": "breve"}'
    )

    try:
        raw = _llamar_vlm(prompt, b64, max_tokens=200, temperatura=0.0)
        inicio = raw.find("{")
        fin = raw.rfind("}")
        if inicio != -1 and fin != -1:
            data = json.loads(raw[inicio:fin + 1])
            if data.get("encontrado") and "x" in data and "y" in data:
                return int(data["x"]), int(data["y"]), data.get("descripcion", objetivo)
    except Exception as e:
        print(f"⚠️ [VISIÓN LOCALIZAR]: {e}")

    return None