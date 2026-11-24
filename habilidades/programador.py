import os
import re
import ast
import json
import shutil
import difflib
import subprocess
from datetime import datetime
from openai import OpenAI
import config

BASE_DIR = getattr(config, "BASE_DIR", os.getcwd())
RUTA_ESCRITORIO = getattr(config, "RUTA_ESCRITORIO", os.path.join(os.path.expanduser("~"), "Desktop"))
RUTA_DOCUMENTOS = getattr(config, "RUTA_DOCUMENTOS", os.path.join(os.path.expanduser("~"), "Documents"))
RUTA_DESCARGAS = getattr(config, "RUTA_DESCARGAS", os.path.join(os.path.expanduser("~"), "Downloads"))
RUTA_USUARIO = os.path.expanduser("~")

BRAIN_API_KEY = getattr(config, "BRAIN_API_KEY", os.getenv("DEEPSEEK_API_KEY") or os.getenv("OPENAI_API_KEY", ""))
BRAIN_BASE_URL = getattr(config, "BRAIN_BASE_URL", os.getenv("BRAIN_BASE_URL", "https://api.deepseek.com/v1"))
MODELO_IA = getattr(config, "MODELO_IA", os.getenv("MODELO_IA", "deepseek-chat"))

ARCHIVO_ESTADO_SESION = os.path.join(BASE_DIR, ".alicia_sesion.json")
DIRECTORIO_TRABAJO_ACTIVO = None
HISTORIAL_CAMBIOS_SESION = []
HISTORIAL_BACKUPS = []

CARPETAS_IGNORADAS = {
    "node_modules", ".git", "__pycache__", ".venv", "venv", "env",
    "dist", "build", ".next", ".nuxt", ".pytest_cache", "coverage",
    ".alicia_backups", ".idea", ".vscode", ".gradle", "target"
}

ARCHIVOS_ESPECIALES_VALIDOS = {
    "dockerfile", "makefile", "procfile", "jenkinsfile", "vagrantfile",
    ".gitignore", ".dockerignore", ".gitattributes", ".env", ".env.example",
    ".env.local", ".env.production", ".eslintrc", ".prettierrc", ".babelrc",
    ".npmrc", ".editorconfig", "requirements.txt", "package.json"
}

EXTENSIONES_CODIGO = {
    ".py", ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs",
    ".html", ".css", ".scss", ".sass", ".less",
    ".json", ".yaml", ".yml", ".toml", ".xml", ".ini", ".cfg",
    ".sql", ".sh", ".bat", ".ps1", ".md", ".txt", ".env", ".example",
    ".java", ".kt", ".go", ".rs", ".c", ".cpp", ".h", ".hpp",
    ".cs", ".php", ".rb", ".swift", ".dart", ".vue", ".svelte", ".prisma"
}


def normalizar_ruta_usuario(texto):
    """Normaliza rutas dictadas o escritas con alias comunes en Windows."""
    if not texto:
        return ""
    limpia = texto.strip().strip('"').strip("'")
    limpia = os.path.expandvars(os.path.expanduser(limpia))

    reemplazos = (
        (r"^(?:escritorio|desktop)[\\/]+", RUTA_ESCRITORIO + os.sep),
        (r"^(?:documentos|documents)[\\/]+", RUTA_DOCUMENTOS + os.sep),
        (r"^(?:descargas|downloads)[\\/]+", RUTA_DESCARGAS + os.sep),
    )
    for patron, destino in reemplazos:
        if re.match(patron, limpia, flags=re.IGNORECASE):
            limpia = re.sub(patron, destino, limpia, count=1, flags=re.IGNORECASE)
            break

    return os.path.normpath(limpia)


def _cargar_estado_sesion():
    global DIRECTORIO_TRABAJO_ACTIVO, HISTORIAL_CAMBIOS_SESION, HISTORIAL_BACKUPS
    if not os.path.exists(ARCHIVO_ESTADO_SESION):
        return
    try:
        with open(ARCHIVO_ESTADO_SESION, "r", encoding="utf-8") as f:
            data = json.load(f)
        carpeta = data.get("directorio_activo")
        if carpeta and os.path.isdir(carpeta):
            DIRECTORIO_TRABAJO_ACTIVO = os.path.abspath(carpeta)
        HISTORIAL_CAMBIOS_SESION = data.get("cambios", [])[-25:]
        HISTORIAL_BACKUPS = [
            b for b in data.get("backups", [])[-30:]
            if os.path.exists(b.get("backup", ""))
        ]
    except Exception:
        pass


def _guardar_estado_sesion():
    try:
        with open(ARCHIVO_ESTADO_SESION, "w", encoding="utf-8") as f:
            json.dump({
                "directorio_activo": DIRECTORIO_TRABAJO_ACTIVO,
                "cambios": HISTORIAL_CAMBIOS_SESION[-25:],
                "backups": HISTORIAL_BACKUPS[-30:],
            }, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


def fijar_directorio_trabajo(ruta_carpeta):
    global DIRECTORIO_TRABAJO_ACTIVO
    if ruta_carpeta and os.path.isdir(ruta_carpeta):
        DIRECTORIO_TRABAJO_ACTIVO = os.path.abspath(ruta_carpeta)
        _guardar_estado_sesion()
    return DIRECTORIO_TRABAJO_ACTIVO


def obtener_directorio_trabajo():
    return DIRECTORIO_TRABAJO_ACTIVO


def registrar_cambio_sesion(accion, ruta_archivo):
    base_ref = DIRECTORIO_TRABAJO_ACTIVO or BASE_DIR
    try:
        rel = os.path.relpath(ruta_archivo, base_ref) if os.path.abspath(ruta_archivo).startswith(os.path.abspath(base_ref)) else ruta_archivo
    except ValueError:
        rel = ruta_archivo
    entrada = f"[{accion}] {rel}"
    if not HISTORIAL_CAMBIOS_SESION or HISTORIAL_CAMBIOS_SESION[-1] != entrada:
        HISTORIAL_CAMBIOS_SESION.append(entrada)
        _guardar_estado_sesion()


def obtener_resumen_sesion():
    if not HISTORIAL_CAMBIOS_SESION:
        return "Sin cambios registrados aún en esta sesión."
    return " | ".join(HISTORIAL_CAMBIOS_SESION[-10:])


_cargar_estado_sesion()


def _es_archivo_codigo_o_config(nombre_archivo):
    nombre_lower = nombre_archivo.lower()
    if nombre_lower.startswith(".") or nombre_lower in ARCHIVOS_ESPECIALES_VALIDOS:
        return True
    ext = os.path.splitext(nombre_lower)[1]
    return ext in EXTENSIONES_CODIGO


def _asegurar_nombre_archivo_exacto(ruta):
    """Evita que archivos ocultos o sin extensión (.gitignore, .env, Dockerfile) reciban '.txt'."""
    carpeta, nombre = os.path.split(ruta)
    nombre_lower = nombre.lower()
    if nombre_lower.endswith(".txt"):
        sin_txt = nombre[:-4]
        if sin_txt.startswith(".") or sin_txt.lower() in ARCHIVOS_ESPECIALES_VALIDOS:
            return os.path.join(carpeta, sin_txt)
    return ruta


def _resolver_ruta_codigo(ruta_ref, buscar_existente=False):
    if not ruta_ref or not ruta_ref.strip():
        return DIRECTORIO_TRABAJO_ACTIVO or BASE_DIR

    ruta_limpia = _asegurar_nombre_archivo_exacto(normalizar_ruta_usuario(ruta_ref))
    if os.path.isabs(ruta_limpia):
        return ruta_limpia

    raices = [
        r for r in (
            DIRECTORIO_TRABAJO_ACTIVO,
            RUTA_USUARIO,
            BASE_DIR,
            RUTA_ESCRITORIO,
            RUTA_DOCUMENTOS,
            RUTA_DESCARGAS,
        ) if r
    ]

    for raiz in raices:
        candidato = os.path.join(raiz, ruta_limpia)
        if os.path.exists(candidato):
            return candidato
        carpeta_padre = os.path.dirname(candidato)
        if os.path.isdir(carpeta_padre) and os.path.abspath(carpeta_padre) != os.path.abspath(raiz):
            return candidato

    if buscar_existente:
        raiz_busqueda = DIRECTORIO_TRABAJO_ACTIVO or BASE_DIR
        objetivo_lower = os.path.basename(ruta_limpia).lower()
        for root, dirs, files in os.walk(raiz_busqueda):
            dirs[:] = [d for d in dirs if d not in CARPETAS_IGNORADAS]
            for d in dirs:
                if d.lower() == objetivo_lower:
                    return os.path.join(root, d)
            for f in files:
                if f.lower() == objetivo_lower:
                    return os.path.join(root, f)

    base_destino = DIRECTORIO_TRABAJO_ACTIVO or BASE_DIR
    return os.path.join(base_destino, ruta_limpia)


def _crear_backup(ruta_archivo, accion="EDICION"):
    """Crea una copia de seguridad con marca de tiempo antes de modificar o sobrescribir."""
    if not os.path.isfile(ruta_archivo):
        return None
    raiz_backup = DIRECTORIO_TRABAJO_ACTIVO or os.path.dirname(os.path.abspath(ruta_archivo))
    carpeta_backups = os.path.join(raiz_backup, ".alicia_backups")
    os.makedirs(carpeta_backups, exist_ok=True)

    ts = datetime.now().strftime("%Y%m%d_%H%M%S_%f")[:18]
    nombre_seguro = os.path.basename(ruta_archivo).lstrip(".") or "archivo"
    ruta_bak = os.path.join(carpeta_backups, f"{ts}_{nombre_seguro}.bak")

    shutil.copy2(ruta_archivo, ruta_bak)
    HISTORIAL_BACKUPS.append({
        "original": os.path.abspath(ruta_archivo),
        "backup": os.path.abspath(ruta_bak),
        "accion": accion,
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    })
    _guardar_estado_sesion()
    return ruta_bak


def deshacer_ultimo_cambio(ruta_objetivo=""):
    """Restaura la última versión respaldada de un archivo."""
    if not HISTORIAL_BACKUPS:
        return "⚠️ No hay respaldos recientes disponibles para deshacer."

    indice_elegido = -1
    if ruta_objetivo and ruta_objetivo.strip():
        objetivo_norm = os.path.basename(ruta_objetivo.strip()).lower()
        for idx in range(len(HISTORIAL_BACKUPS) - 1, -1, -1):
            orig = HISTORIAL_BACKUPS[idx].get("original", "")
            if objetivo_norm in os.path.basename(orig).lower() and os.path.exists(HISTORIAL_BACKUPS[idx]["backup"]):
                indice_elegido = idx
                break
        if indice_elegido == -1:
            return f"⚠️ No encontré respaldos recientes para '{ruta_objetivo}'."

    registro = HISTORIAL_BACKUPS.pop(indice_elegido)
    ruta_orig = registro["original"]
    ruta_bak = registro["backup"]

    if not os.path.exists(ruta_bak):
        _guardar_estado_sesion()
        return f"⚠️ El archivo de respaldo ya no existe en disco para '{ruta_orig}'."

    os.makedirs(os.path.dirname(ruta_orig), exist_ok=True)
    shutil.copy2(ruta_bak, ruta_orig)
    _guardar_estado_sesion()
    registrar_cambio_sesion("RESTAURADO", ruta_orig)
    return f"↩️ Restaurado '{os.path.basename(ruta_orig)}' a su versión anterior ({registro['timestamp']})."


def validar_sintaxis_multilenguaje(ruta):
    ext = os.path.splitext(ruta)[1].lower()
    try:
        if ext == ".py":
            with open(ruta, "r", encoding="utf-8") as f:
                ast.parse(f.read(), filename=ruta)
            return True, "Sintaxis Python verificada (AST OK)."
        elif ext in (".js", ".cjs", ".mjs"):
            res = subprocess.run(["node", "--check", ruta], capture_output=True, text=True, timeout=10)
            if res.returncode == 0:
                return True, "Sintaxis JavaScript verificada (Node OK)."
            return False, f"Error de sintaxis JS:\n{res.stderr.strip()[:600]}"
        elif ext == ".json":
            with open(ruta, "r", encoding="utf-8") as f:
                json.load(f)
            return True, "JSON válido."
        return True, "Sintaxis básica aceptada."
    except SyntaxError as e:
        return False, f"SyntaxError en línea {e.lineno}: {e.msg}"
    except FileNotFoundError:
        return True, "Guardado (validador externo no disponible)."
    except Exception as e:
        return False, f"Error de validación: {e}"


def leer_codigo_numerado(ruta_archivo, rango=""):
    """Lee un archivo de código o configuración mostrando números de línea exactos."""
    ruta = _resolver_ruta_codigo(ruta_archivo, buscar_existente=True)
    if not os.path.isfile(ruta):
        return f"❌ No existe el archivo '{ruta_archivo}'."

    try:
        with open(ruta, "r", encoding="utf-8", errors="replace") as f:
            lineas = f.readlines()
    except Exception as e:
        return f"❌ No se pudo leer '{ruta}': {e}"

    total = len(lineas)
    inicio, fin = 1, min(total, 260)

    if rango and rango.strip():
        nums = [int(n) for n in re.findall(r"\d+", rango)]
        if len(nums) >= 2:
            inicio = max(1, min(nums[0], total))
            fin = max(inicio, min(nums[1], total))
        elif len(nums) == 1:
            inicio = max(1, min(nums[0], total))
            fin = min(total, inicio + 200)

    fragmento = [
        f"{idx:>4} | {lineas[idx - 1].rstrip(chr(10)).rstrip(chr(13))}"
        for idx in range(inicio, fin + 1)
    ]

    encabezado = f"📄 {ruta} (líneas {inicio}-{fin} de {total}):"
    nota_pie = ""
    if fin < total:
        nota_pie = f"\n... (quedan {total - fin} líneas; pide rango '{fin + 1}-{min(total, fin + 250)}' para continuar)"

    return f"{encabezado}\n" + "\n".join(fragmento) + nota_pie


def buscar_archivos_rapido(patron_nombre, subcarpeta=""):
    """Busca archivos o carpetas por nombre o extensión ignorando carpetas pesadas."""
    base = _resolver_ruta_codigo(subcarpeta, buscar_existente=True) if subcarpeta else (DIRECTORIO_TRABAJO_ACTIVO or BASE_DIR)
    if not os.path.isdir(base):
        return f"❌ No existe la carpeta '{base}'."

    consulta = (patron_nombre or "").strip().lower()
    if not consulta:
        return "❌ Indica el nombre, fragmento o extensión a buscar en 'especificaciones'."

    encontrados = []
    for root, dirs, files in os.walk(base):
        dirs[:] = [d for d in dirs if d not in CARPETAS_IGNORADAS]
        for d in dirs:
            if consulta in d.lower():
                rel = os.path.relpath(os.path.join(root, d), base)
                encontrados.append(f"📁 {rel}{os.sep}")
        for f in files:
            if consulta in f.lower():
                rel = os.path.relpath(os.path.join(root, f), base)
                encontrados.append(f"📄 {rel}")
        if len(encontrados) >= 60:
            break

    if not encontrados:
        return f"Sin archivos o carpetas que coincidan con '{patron_nombre}' dentro de '{base}'."
    return f"📂 {len(encontrados)} elemento(s) encontrado(s) en '{os.path.basename(base)}':\n" + "\n".join(encontrados[:60])


def buscar_en_codigo(patron, subcarpeta=""):
    """Busca texto o regex dentro de todos los archivos de código del proyecto."""
    base = _resolver_ruta_codigo(subcarpeta, buscar_existente=True) if subcarpeta else (DIRECTORIO_TRABAJO_ACTIVO or BASE_DIR)
    if not os.path.isdir(base):
        return f"❌ No existe la carpeta '{base}'."
    if not patron or not patron.strip():
        return "❌ Indica el texto o expresión regular a buscar en 'especificaciones'."

    try:
        regex = re.compile(patron.strip(), re.IGNORECASE)
    except re.error:
        regex = re.compile(re.escape(patron.strip()), re.IGNORECASE)

    coincidencias = []
    for root, dirs, files in os.walk(base):
        dirs[:] = [d for d in dirs if d not in CARPETAS_IGNORADAS]
        for archivo in files:
            if not _es_archivo_codigo_o_config(archivo):
                continue
            ruta_completa = os.path.join(root, archivo)
            try:
                with open(ruta_completa, "r", encoding="utf-8", errors="ignore") as f:
                    for num_linea, linea in enumerate(f, 1):
                        if regex.search(linea):
                            rel = os.path.relpath(ruta_completa, base)
                            coincidencias.append(f"{rel}:{num_linea}: {linea.strip()[:140]}")
                            if len(coincidencias) >= 50:
                                break
            except Exception:
                continue
        if len(coincidencias) >= 50:
            break

    if not coincidencias:
        return f"Sin coincidencias para '{patron}' dentro de '{base}'."
    return f"🔍 {len(coincidencias)} coincidencia(s) en '{os.path.basename(base)}':\n" + "\n".join(coincidencias)


def mapear_arquitectura_proyecto(ruta_proyecto=""):
    raiz = _resolver_ruta_codigo(ruta_proyecto, buscar_existente=True)
    if not os.path.isdir(raiz):
        return f"❌ No existe la carpeta '{ruta_proyecto}'."

    if os.path.abspath(raiz) != os.path.abspath(BASE_DIR):
        fijar_directorio_trabajo(raiz)

    arbol = [f"🗺️ Arquitectura de '{os.path.basename(raiz)}' ({raiz}):"]
    total_archivos = 0

    for root, dirs, files in os.walk(raiz):
        dirs[:] = sorted(d for d in dirs if d not in CARPETAS_IGNORADAS)
        nivel = root[len(raiz):].count(os.sep)
        if nivel > 4:
            dirs[:] = []
            continue

        sangria = "  " * nivel
        if nivel > 0:
            arbol.append(f"{sangria}📁 {os.path.basename(root)}/")

        for archivo in sorted(files):
            total_archivos += 1
            ruta_f = os.path.join(root, archivo)
            detalle = ""
            if archivo.endswith(".py"):
                try:
                    with open(ruta_f, "r", encoding="utf-8", errors="ignore") as f:
                        tree = ast.parse(f.read())
                    clases = [n.name for n in tree.body if isinstance(n, ast.ClassDef)]
                    funcs = [n.name for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
                    partes = []
                    if clases:
                        partes.append(f"clases: {', '.join(clases[:5])}")
                    if funcs:
                        partes.append(f"funcs: {', '.join(funcs[:6])}")
                    if partes:
                        detalle = f" ({' | '.join(partes)})"
                except Exception:
                    pass
            arbol.append(f"{sangria}  📄 {archivo}{detalle}")
            if len(arbol) >= 120:
                break
        if len(arbol) >= 120:
            arbol.append("... (árbol truncado a 120 entradas)")
            break

    arbol.append(f"Total archivos relevantes: {total_archivos}")
    return "\n".join(arbol)


def _limpiar_bloque_markdown(texto):
    limpio = texto.strip()
    patron = re.match(r"^```[a-zA-Z0-9_+-]*\s*\n(.*?)\n```$", limpio, flags=re.DOTALL)
    if patron:
        return patron.group(1)
    return limpio


def escribir_codigo_profesional(ruta_archivo, especificaciones):
    ruta = _resolver_ruta_codigo(ruta_archivo, buscar_existente=False)
    ruta = _asegurar_nombre_archivo_exacto(ruta)
    os.makedirs(os.path.dirname(os.path.abspath(ruta)), exist_ok=True)

    nombre_archivo = os.path.basename(ruta)
    contenido_existente = ""
    if os.path.isfile(ruta):
        _crear_backup(ruta, accion="SOBRESCRITURA")
        try:
            with open(ruta, "r", encoding="utf-8", errors="replace") as f:
                contenido_existente = f.read()[:6000]
        except Exception:
            pass

    prompt_sistema = """Eres una Arquitecta de Software Principal especializada en código de alto rendimiento y producción en cualquier lenguaje.
Estándares obligatorios:
1. DISEÑO Y ARQUITECTURA: Aplica principios SOLID, separación clara de responsabilidades, funciones pequeñas y bajo acoplamiento.
2. OPTIMIZACIÓN REAL: Elige estructuras de datos óptimas (sets/maps O(1) en lugar de búsquedas lineales O(n)), evita consultas N+1, libera recursos/conexiones y usa operaciones asíncronas no bloqueantes cuando corresponda.
3. SEGURIDAD Y ROBUSTEZ: Valida entradas en los bordes, parametriza consultas (cero SQL/Command injection), nunca quemes secretos y maneja excepciones de forma explícita.
4. ESTÁNDAR MODERNO DEL LENGUAJE: Usa tipado estricto y sintaxis idiomática moderna (Python 3.11+ type hints, TypeScript/ES2023+, Go, Rust, Java 21+, SQL optimizado).
5. CERO PEREZA: Prohibido dejar TODOs, placeholders, comentarios de relleno o código truncado. Devuelve ÚNICAMENTE el contenido exacto del archivo dentro de un bloque markdown de código."""

    prompt_usuario = f"Archivo objetivo: {nombre_archivo}\nRuta: {ruta}\nEspecificaciones:\n{especificaciones}"
    if contenido_existente:
        prompt_usuario += f"\n\nContenido previo del archivo (si aplica actualizarlo):\n```\n{contenido_existente}\n```"

    try:
        cliente = OpenAI(api_key=BRAIN_API_KEY, base_url=BRAIN_BASE_URL)
        resp = cliente.chat.completions.create(
            model=MODELO_IA,
            messages=[
                {"role": "system", "content": prompt_sistema},
                {"role": "user", "content": prompt_usuario},
            ],
            temperature=0.15,
        )
        codigo_generado = _limpiar_bloque_markdown(resp.choices[0].message.content or "")
        if not codigo_generado:
            return "❌ El generador devolvió contenido vacío."

        with open(ruta, "w", encoding="utf-8", newline="\n") as f:
            f.write(codigo_generado + ("\n" if not codigo_generado.endswith("\n") else ""))

        registrar_cambio_sesion("CREADO", ruta)
        valido, msg_val = validar_sintaxis_multilenguaje(ruta)
        estado_val = f"✅ {msg_val}" if valido else f"⚠️ {msg_val}"
        return f"✅ Archivo guardado en '{ruta}'. {estado_val}"

    except Exception as e:
        return f"❌ Error generando '{nombre_archivo}': {e}"


def editar_codigo_quirurgico(ruta_archivo, bloque_buscar, bloque_reemplazar):
    ruta = _resolver_ruta_codigo(ruta_archivo, buscar_existente=True)
    if not os.path.isfile(ruta):
        return f"❌ No existe el archivo '{ruta_archivo}'."
    if not bloque_buscar:
        return "❌ 'bloque_buscar' está vacío. Usa 'leer_codigo' primero para obtener las líneas exactas."

    with open(ruta, "r", encoding="utf-8", errors="replace") as f:
        contenido_orig = f.read()

    # Normalizar saltos de línea para evitar fallos CRLF vs LF
    contenido_lf = contenido_orig.replace("\r\n", "\n")
    buscar_lf = bloque_buscar.replace("\r\n", "\n")
    reemplazar_lf = (bloque_reemplazar or "").replace("\r\n", "\n")

    nuevo_contenido = None

    if buscar_lf in contenido_lf:
        nuevo_contenido = contenido_lf.replace(buscar_lf, reemplazar_lf, 1)
    else:
        # Búsqueda flexible ignorando espacios finales por línea
        lineas_archivo = contenido_lf.split("\n")
        lineas_buscar = [l.rstrip() for l in buscar_lf.strip("\n").split("\n")]
        n = len(lineas_buscar)

        if n > 0:
            for i in range(len(lineas_archivo) - n + 1):
                ventana = [l.rstrip() for l in lineas_archivo[i:i + n]]
                if ventana == lineas_buscar:
                    reemplazo_lineas = reemplazar_lf.strip("\n").split("\n") if reemplazar_lf != "" else []
                    resultado_lineas = lineas_archivo[:i] + reemplazo_lineas + lineas_archivo[i + n:]
                    nuevo_contenido = "\n".join(resultado_lineas)
                    break

    if nuevo_contenido is None:
        # Mostrar líneas más parecidas para que Alicia corrija al instante
        lineas_archivo = contenido_lf.split("\n")
        primera_linea = buscar_lf.strip().split("\n")[0].strip()
        pistas = []
        if primera_linea:
            cercanas = difflib.get_close_matches(primera_linea, [l.strip() for l in lineas_archivo if l.strip()], n=3, cutoff=0.45)
            for idx, l in enumerate(lineas_archivo, 1):
                if l.strip() in cercanas:
                    pistas.append(f"  Línea {idx}: {l}")
        detalle_pistas = ("\nLíneas similares encontradas:\n" + "\n".join(pistas[:5])) if pistas else ""
        return f"❌ No encontré el bloque exacto en '{os.path.basename(ruta)}'. Usa 'leer_codigo' para ver las líneas exactas.{detalle_pistas}"

    _crear_backup(ruta, accion="EDICION_QUIRURGICA")
    with open(ruta, "w", encoding="utf-8", newline="\n") as f:
        f.write(nuevo_contenido)

    registrar_cambio_sesion("EDITADO", ruta)
    valido, msg_val = validar_sintaxis_multilenguaje(ruta)
    estado_val = f"✅ {msg_val}" if valido else f"⚠️ {msg_val}"
    return f"🩺 Parche aplicado en '{os.path.basename(ruta)}' (backup guardado). {estado_val}"


def auditar_codigo(ruta_objetivo=""):
    ruta = _resolver_ruta_codigo(ruta_objetivo, buscar_existente=True)
    if not os.path.exists(ruta):
        return f"❌ No existe '{ruta_objetivo}'."

    archivos_a_revisar = []
    if os.path.isfile(ruta):
        archivos_a_revisar.append(ruta)
    else:
        for root, dirs, files in os.walk(ruta):
            dirs[:] = [d for d in dirs if d not in CARPETAS_IGNORADAS]
            for f in files:
                if _es_archivo_codigo_o_config(f):
                    archivos_a_revisar.append(os.path.join(root, f))

    hallazgos = []
    patrones_riesgo = [
        (r"except\s*:", "Uso de 'except:' genérico sin capturar excepción específica"),
        (r"(?:password|secret|api_key|token)\s*=\s*['\"][^'\"]{6,}['\"]", "Posible credencial hardcodeada en el código"),
        (r"eval\s*\(", "Uso peligroso de eval()"),
        (r"SELECT\s+.*?\+\s*", "Posible concatenación insegura en consulta SQL"),
    ]

    for arch in archivos_a_revisar[:60]:
        valido, msg = validar_sintaxis_multilenguaje(arch)
        rel = os.path.relpath(arch, DIRECTORIO_TRABAJO_ACTIVO or os.path.dirname(ruta))
        if not valido:
            hallazgos.append(f"❌ {rel}: {msg}")
        try:
            with open(arch, "r", encoding="utf-8", errors="ignore") as f:
                for num, linea in enumerate(f, 1):
                    for pat, desc in patrones_riesgo:
                        if re.search(pat, linea, flags=re.IGNORECASE):
                            hallazgos.append(f"⚠️ {rel}:{num} -> {desc}")
        except Exception:
            continue

    if not hallazgos:
        return f"✅ Auditoría limpia: {len(archivos_a_revisar)} archivo(s) revisado(s) sin errores de sintaxis ni riesgos críticos."
    return f"🔎 Auditoría ({len(hallazgos)} hallazgo(s)):\n" + "\n".join(hallazgos[:35])


def gestionar_codigo(modo, ruta_archivo="", especificaciones="", bloque_buscar="", bloque_reemplazar=""):
    m = (modo or "").strip().lower()

    if m == "fijar_carpeta":
        ruta = _resolver_ruta_codigo(ruta_archivo, buscar_existente=True)
        if not os.path.isdir(ruta):
            return f"❌ No existe la carpeta '{ruta_archivo}'. Sigo en: '{DIRECTORIO_TRABAJO_ACTIVO or BASE_DIR}'."
        fijar_directorio_trabajo(ruta)
        return f"📌 Carpeta de trabajo fijada en: '{DIRECTORIO_TRABAJO_ACTIVO}'. No saldré de aquí hasta que me lo indiques."

    elif m == "mapear_proyecto":
        return mapear_arquitectura_proyecto(ruta_archivo)

    elif m == "buscar_archivo":
        return buscar_archivos_rapido(especificaciones, ruta_archivo)

    elif m == "buscar_codigo":
        return buscar_en_codigo(especificaciones, ruta_archivo)

    elif m == "leer_codigo":
        return leer_codigo_numerado(ruta_archivo, especificaciones)

    elif m == "crear_archivo":
        return escribir_codigo_profesional(ruta_archivo, especificaciones)

    elif m == "editar_quirurgico":
        return editar_codigo_quirurgico(ruta_archivo, bloque_buscar, bloque_reemplazar)

    elif m == "auditar":
        return auditar_codigo(ruta_archivo)

    elif m == "deshacer_cambio":
        return deshacer_ultimo_cambio(ruta_archivo)

    return f"❌ Modo '{modo}' no reconocido en gestionar_codigo."