import os
import re
import ast
import json
import time
import shutil
import difflib
import subprocess
from datetime import datetime
import config
from config import get_brain_client
from nucleo.rutas import normalizar_ruta_usuario

BASE_DIR = getattr(config, "BASE_DIR", os.getcwd())
RUTA_ESCRITORIO = getattr(config, "RUTA_ESCRITORIO", os.path.join(os.path.expanduser("~"), "Desktop"))
RUTA_DOCUMENTOS = getattr(config, "RUTA_DOCUMENTOS", os.path.join(os.path.expanduser("~"), "Documents"))
RUTA_DESCARGAS = getattr(config, "RUTA_DESCARGAS", os.path.join(os.path.expanduser("~"), "Downloads"))
RUTA_USUARIO = os.path.expanduser("~")
MODELO_IA = getattr(config, "MODELO_IA", os.getenv("MODELO_IA", "deepseek-chat"))

ARCHIVO_ESTADO_SESION = os.path.join(BASE_DIR, ".alicia_sesion.json")
DIRECTORIO_TRABAJO_ACTIVO = None
HISTORIAL_CAMBIOS_SESION = []
HISTORIAL_BACKUPS = []

# Caché de índice de archivos y perfil técnico por directorio
_CACHE_INDICE_PROYECTO = {"raiz": None, "ts": 0.0, "entradas": []}
_CACHE_PERFIL_PROYECTO = {"raiz": None, "ts": 0.0, "resumen": ""}

CARPETAS_IGNORADAS = {
    "node_modules", ".git", "__pycache__", ".venv", "venv", "env",
    "dist", "build", ".next", ".nuxt", ".pytest_cache", "coverage",
    ".alicia_backups", ".idea", ".vscode", ".gradle", "target",
}

ARCHIVOS_ESPECIALES_VALIDOS = {
    "dockerfile", "makefile", "procfile", "jenkinsfile", "vagrantfile",
    ".gitignore", ".dockerignore", ".gitattributes", ".env", ".env.example",
    ".env.local", ".env.production", ".eslintrc", ".prettierrc", ".babelrc",
    ".npmrc", ".editorconfig", "requirements.txt", "package.json",
    "pyproject.toml", "tsconfig.json", "cargo.toml", "go.mod", "pom.xml",
}

EXTENSIONES_CODIGO = {
    ".py", ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs",
    ".html", ".css", ".scss", ".sass", ".less",
    ".json", ".yaml", ".yml", ".toml", ".xml", ".ini", ".cfg",
    ".sql", ".sh", ".bat", ".ps1", ".md", ".txt", ".env", ".example",
    ".java", ".kt", ".go", ".rs", ".c", ".cpp", ".h", ".hpp",
    ".cs", ".php", ".rb", ".swift", ".dart", ".vue", ".svelte", ".prisma",
}


def _invalidar_cache_proyecto():
    _CACHE_INDICE_PROYECTO["ts"] = 0.0
    _CACHE_PERFIL_PROYECTO["ts"] = 0.0


def _obtener_indice_proyecto(raiz):
    ahora = time.time()
    raiz_abs = os.path.abspath(raiz)
    if (
        _CACHE_INDICE_PROYECTO["raiz"] == raiz_abs
        and (ahora - _CACHE_INDICE_PROYECTO["ts"]) < 8.0
    ):
        return _CACHE_INDICE_PROYECTO["entradas"]

    entradas = []
    for root, dirs, files in os.walk(raiz_abs):
        dirs[:] = sorted(d for d in dirs if d not in CARPETAS_IGNORADAS)
        for d in dirs:
            entradas.append(("dir", os.path.join(root, d)))
        for f in sorted(files):
            entradas.append(("file", os.path.join(root, f)))

    _CACHE_INDICE_PROYECTO["raiz"] = raiz_abs
    _CACHE_INDICE_PROYECTO["ts"] = ahora
    _CACHE_INDICE_PROYECTO["entradas"] = entradas
    return entradas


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
    global DIRECTORIO_TRABAJO_ACTIVO, HISTORIAL_CAMBIOS_SESION
    if ruta_carpeta and os.path.isdir(ruta_carpeta):
        nueva_abs = os.path.abspath(ruta_carpeta)
        if DIRECTORIO_TRABAJO_ACTIVO != nueva_abs:
            HISTORIAL_CAMBIOS_SESION = []
        DIRECTORIO_TRABAJO_ACTIVO = nueva_abs
        _invalidar_cache_proyecto()
        _guardar_estado_sesion()
    return DIRECTORIO_TRABAJO_ACTIVO


def obtener_directorio_trabajo():
    return DIRECTORIO_TRABAJO_ACTIVO


def detectar_contexto_proyecto(raiz=None):
    """Detecta stack tecnológico, dependencias principales y rama Git del proyecto activo."""
    objetivo = raiz or DIRECTORIO_TRABAJO_ACTIVO
    if not objetivo or not os.path.isdir(objetivo):
        return "Sin proyecto fijado aún."

    ahora = time.time()
    raiz_abs = os.path.abspath(objetivo)
    if (
        _CACHE_PERFIL_PROYECTO["raiz"] == raiz_abs
        and (ahora - _CACHE_PERFIL_PROYECTO["ts"]) < 20.0
    ):
        return _CACHE_PERFIL_PROYECTO["resumen"]

    detalles = []

    # Rama Git actual
    if os.path.isdir(os.path.join(raiz_abs, ".git")):
        try:
            res_git = subprocess.run(
                ["git", "rev-parse", "--abbrev-ref", "HEAD"],
                cwd=raiz_abs,
                capture_output=True,
                text=True,
                timeout=3,
            )
            if res_git.returncode == 0 and res_git.stdout.strip():
                detalles.append(f"Rama Git: {res_git.stdout.strip()}")
        except Exception:
            pass

    # Node / JS / TS
    pkg_json = os.path.join(raiz_abs, "package.json")
    if os.path.isfile(pkg_json):
        try:
            with open(pkg_json, "r", encoding="utf-8", errors="ignore") as f:
                pkg = json.load(f)
            deps = list(pkg.get("dependencies", {}).keys())[:12]
            dev_deps = list(pkg.get("devDependencies", {}).keys())[:8]
            scripts = list(pkg.get("scripts", {}).keys())[:8]
            if deps:
                detalles.append(f"Node deps: {', '.join(deps)}")
            if dev_deps:
                detalles.append(f"Node devDeps: {', '.join(dev_deps)}")
            if scripts:
                detalles.append(f"Scripts npm: {', '.join(scripts)}")
        except Exception:
            detalles.append("Proyecto Node.js (package.json)")

    if os.path.isfile(os.path.join(raiz_abs, "tsconfig.json")):
        detalles.append("TypeScript habilitado (tsconfig.json)")

    # Python
    req_txt = os.path.join(raiz_abs, "requirements.txt")
    if os.path.isfile(req_txt):
        try:
            with open(req_txt, "r", encoding="utf-8", errors="ignore") as f:
                paquetes = [
                    re.split(r"[=<>!~\[]", l.strip())[0].strip()
                    for l in f.readlines()
                    if l.strip() and not l.strip().startswith("#")
                ][:14]
            if paquetes:
                detalles.append(f"Python requirements: {', '.join(paquetes)}")
        except Exception:
            pass

    pyproject = os.path.join(raiz_abs, "pyproject.toml")
    if os.path.isfile(pyproject):
        detalles.append("Python moderno (pyproject.toml)")

    # Otros stacks
    for archivo_cfg, etiqueta in (
        ("go.mod", "Go Module"),
        ("Cargo.toml", "Rust Cargo"),
        ("pom.xml", "Java Maven"),
        ("build.gradle", "Java/Kotlin Gradle"),
        ("Dockerfile", "Docker"),
        ("docker-compose.yml", "Docker Compose"),
        ("prisma/schema.prisma", "Prisma ORM"),
    ):
        if os.path.isfile(os.path.join(raiz_abs, archivo_cfg)):
            detalles.append(etiqueta)

    resumen = " | ".join(detalles) if detalles else "Proyecto general sin manifiesto estándar en raíz."
    _CACHE_PERFIL_PROYECTO["raiz"] = raiz_abs
    _CACHE_PERFIL_PROYECTO["ts"] = ahora
    _CACHE_PERFIL_PROYECTO["resumen"] = resumen
    return resumen


def registrar_cambio_sesion(accion, ruta_archivo):
    _invalidar_cache_proyecto()
    base_ref = DIRECTORIO_TRABAJO_ACTIVO or BASE_DIR
    try:
        rel = (
            os.path.relpath(ruta_archivo, base_ref)
            if os.path.abspath(ruta_archivo).startswith(os.path.abspath(base_ref))
            else ruta_archivo
        )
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
        for _, ruta_item in _obtener_indice_proyecto(raiz_busqueda):
            if os.path.basename(ruta_item).lower() == objetivo_lower:
                return ruta_item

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
    """Valida sintaxis y ejecuta análisis estático rápido (ruff / node / json) si están disponibles."""
    ext = os.path.splitext(ruta)[1].lower()
    notas_calidad = []
    try:
        if ext == ".py":
            with open(ruta, "r", encoding="utf-8") as f:
                ast.parse(f.read(), filename=ruta)
            # Linter estático opcional con Ruff (detecta imports rotos, variables sin usar, bugs comunes)
            if shutil.which("ruff"):
                res_ruff = subprocess.run(
                    ["ruff", "check", "--select=E9,F63,F7,F82,F401,F841", "--output-format=concise", ruta],
                    capture_output=True,
                    text=True,
                    timeout=8,
                )
                salida_ruff = (res_ruff.stdout or "").strip()
                if res_ruff.returncode != 0 and salida_ruff:
                    notas_calidad.append(f"Advertencias Ruff:\n{salida_ruff[:450]}")
            msg = "Sintaxis Python verificada (AST OK)."
            if notas_calidad:
                msg += " " + " | ".join(notas_calidad)
            return True, msg

        elif ext in (".js", ".cjs", ".mjs"):
            res = subprocess.run(["node", "--check", ruta], capture_output=True, text=True, timeout=10)
            if res.returncode == 0:
                return True, "Sintaxis JavaScript verificada (Node OK)."
            return False, f"Error de sintaxis JS:\n{res.stderr.strip()[:600]}"

        elif ext in (".ts", ".tsx"):
            # Verificación rápida con TypeScript compiler si existe en el proyecto o sistema
            raiz_proj = DIRECTORIO_TRABAJO_ACTIVO or os.path.dirname(os.path.abspath(ruta))
            tsconfig = os.path.join(raiz_proj, "tsconfig.json")
            tsc_local = os.path.join(raiz_proj, "node_modules", ".bin", "tsc.cmd" if os.name == "nt" else "tsc")
            tsc_bin = tsc_local if os.path.isfile(tsc_local) else shutil.which("tsc")
            if tsc_bin and os.path.isfile(tsconfig):
                res_tsc = subprocess.run(
                    [tsc_bin, "--noEmit", "--pretty", "false"],
                    cwd=raiz_proj,
                    capture_output=True,
                    text=True,
                    timeout=18,
                )
                if res_tsc.returncode != 0:
                    nombre_arch = os.path.basename(ruta)
                    errores_arch = [
                        l for l in (res_tsc.stdout or "").splitlines()
                        if nombre_arch in l
                    ][:5]
                    if errores_arch:
                        return False, "Errores de tipos TypeScript:\n" + "\n".join(errores_arch)
                return True, "Tipos TypeScript verificados (tsc OK)."
            return True, "Archivo TypeScript guardado."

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


def _extraer_simbolos_archivo(ruta_f):
    """Extrae clases, funciones, interfaces y rutas de Python, JS/TS, Java, Go y SQL."""
    ext = os.path.splitext(ruta_f)[1].lower()
    try:
        if ext == ".py":
            with open(ruta_f, "r", encoding="utf-8", errors="ignore") as f:
                tree = ast.parse(f.read())
            clases = [n.name for n in tree.body if isinstance(n, ast.ClassDef)]
            funcs = [n.name for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
            partes = []
            if clases:
                partes.append(f"clases: {', '.join(clases[:5])}")
            if funcs:
                partes.append(f"funcs: {', '.join(funcs[:6])}")
            return " | ".join(partes)

        if ext in (".ts", ".tsx", ".js", ".jsx", ".mjs"):
            with open(ruta_f, "r", encoding="utf-8", errors="ignore") as f:
                contenido = f.read(16000)
            clases = re.findall(r"\b(?:export\s+)?(?:class|interface|type)\s+([A-Za-z0-9_]+)", contenido)
            funcs = re.findall(
                r"\b(?:export\s+(?:default\s+)?)?(?:async\s+)?function\s+([A-Za-z0-9_]+)|\bexport\s+const\s+([A-Za-z0-9_]+)\s*=",
                contenido,
            )
            nombres_fn = [a or b for a, b in funcs if (a or b)]
            rutas = re.findall(r"\b(?:app|router)\.(get|post|put|patch|delete)\s*\(\s*['\"]([^'\"]+)['\"]", contenido)
            partes = []
            if clases:
                partes.append(f"tipos/clases: {', '.join(dict.fromkeys(clases[:5]))}")
            if nombres_fn:
                partes.append(f"exports: {', '.join(dict.fromkeys(nombres_fn[:5]))}")
            if rutas:
                partes.append("rutas: " + ", ".join(f"{m.upper()} {p}" for m, p in rutas[:4]))
            return " | ".join(partes)

        if ext == ".sql":
            with open(ruta_f, "r", encoding="utf-8", errors="ignore") as f:
                contenido = f.read(16000)
            tablas = re.findall(r"CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?[`\"\[]?([A-Za-z0-9_]+)", contenido, re.IGNORECASE)
            if tablas:
                return f"tablas: {', '.join(dict.fromkeys(tablas[:6]))}"

        if ext in (".java", ".kt", ".go", ".rs"):
            with open(ruta_f, "r", encoding="utf-8", errors="ignore") as f:
                contenido = f.read(16000)
            tipos = re.findall(r"\b(?:class|interface|struct|enum|trait)\s+([A-Za-z0-9_]+)", contenido)
            if tipos:
                return f"tipos: {', '.join(dict.fromkeys(tipos[:6]))}"
    except Exception:
        pass
    return ""


def _recolectar_contexto_vecino(ruta_destino):
    """Recopila estructura del proyecto y fragmentos de archivos vecinos para evitar imports inventados."""
    raiz = DIRECTORIO_TRABAJO_ACTIVO or os.path.dirname(os.path.abspath(ruta_destino))
    if not os.path.isdir(raiz):
        return ""

    bloques = [f"Stack del proyecto: {detectar_contexto_proyecto(raiz)}"]

    # Archivos relativos del proyecto (máximo 45 rutas)
    rutas_rel = []
    for tipo, ruta_item in _obtener_indice_proyecto(raiz):
        if tipo == "file":
            rel = os.path.relpath(ruta_item, raiz)
            rutas_rel.append(rel)
            if len(rutas_rel) >= 45:
                break
    if rutas_rel:
        bloques.append("Archivos existentes en el proyecto:\n- " + "\n- ".join(rutas_rel))

    # Leer fragmentos cortos de archivos hermanos en la misma carpeta o manifiestos clave
    carpeta_destino = os.path.dirname(os.path.abspath(ruta_destino))
    candidatos = []
    if os.path.isdir(carpeta_destino):
        for nombre in sorted(os.listdir(carpeta_destino)):
            ruta_hermano = os.path.join(carpeta_destino, nombre)
            if (
                os.path.isfile(ruta_hermano)
                and os.path.abspath(ruta_hermano) != os.path.abspath(ruta_destino)
                and _es_archivo_codigo_o_config(nombre)
            ):
                candidatos.append(ruta_hermano)

    for cfg_name in ("package.json", "requirements.txt", "pyproject.toml", "prisma/schema.prisma"):
        ruta_cfg = os.path.join(raiz, cfg_name)
        if os.path.isfile(ruta_cfg) and ruta_cfg not in candidatos:
            candidatos.append(ruta_cfg)

    extractos = []
    for ruta_c in candidatos[:4]:
        try:
            with open(ruta_c, "r", encoding="utf-8", errors="ignore") as f:
                contenido = f.read(1800).strip()
            if contenido:
                rel_c = os.path.relpath(ruta_c, raiz)
                extractos.append(f"--- Referencia: {rel_c} ---\n{contenido}")
        except Exception:
            continue

    if extractos:
        bloques.append("Contexto de archivos relacionados en el proyecto:\n" + "\n\n".join(extractos))

    return "\n\n".join(bloques)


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
    for tipo, ruta_item in _obtener_indice_proyecto(base):
        nombre = os.path.basename(ruta_item)
        if consulta in nombre.lower():
            rel = os.path.relpath(ruta_item, base)
            if tipo == "dir":
                encontrados.append(f"📁 {rel}{os.sep}")
            else:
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
    for tipo, ruta_completa in _obtener_indice_proyecto(base):
        if tipo != "file":
            continue
        archivo = os.path.basename(ruta_completa)
        if not _es_archivo_codigo_o_config(archivo):
            continue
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

    perfil = detectar_contexto_proyecto(raiz)
    arbol = [
        f"🗺️ Arquitectura de '{os.path.basename(raiz)}' ({raiz}):",
        f"🧰 Perfil técnico: {perfil}",
    ]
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
            simbolos = _extraer_simbolos_archivo(ruta_f)
            detalle = f" ({simbolos})" if simbolos else ""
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

    contexto_proyecto = _recolectar_contexto_vecino(ruta)

    prompt_sistema = """Eres una Arquitecta de Software Principal especializada en código de alto rendimiento y producción en cualquier lenguaje.
Estándares obligatorios:
1. COHERENCIA CON EL PROYECTO: Respeta estrictamente las rutas, imports, nombres de modelos/campos y versiones de dependencias presentes en el contexto del proyecto.
2. DISEÑO Y ARQUITECTURA: Aplica principios SOLID, separación clara de responsabilidades, funciones pequeñas y bajo acoplamiento.
3. OPTIMIZACIÓN REAL: Elige estructuras de datos óptimas (sets/maps O(1) en lugar de búsquedas lineales O(n)), evita consultas N+1, libera recursos/conexiones y usa operaciones asíncronas no bloqueantes cuando corresponda.
4. SEGURIDAD Y ROBUSTEZ: Valida entradas en los bordes, parametriza consultas (cero SQL/Command injection), nunca quemes secretos y maneja excepciones de forma explícita.
5. ESTÁNDAR MODERNO DEL LENGUAJE: Usa tipado estricto y sintaxis idiomática moderna (Python 3.11+ type hints, TypeScript/ES2023+, Go, Rust, Java 21+, SQL optimizado).
6. CERO PEREZA: Prohibido dejar TODOs, placeholders, comentarios de relleno o código truncado. Devuelve ÚNICAMENTE el contenido exacto del archivo dentro de un bloque markdown de código."""

    prompt_usuario = (
        f"Archivo objetivo: {nombre_archivo}\n"
        f"Ruta: {ruta}\n"
        f"Especificaciones:\n{especificaciones}\n\n"
        f"=== CONTEXTO DEL PROYECTO ===\n{contexto_proyecto}"
    )
    if contenido_existente:
        prompt_usuario += f"\n\nContenido previo del archivo (si aplica actualizarlo):\n```\n{contenido_existente}\n```"

    try:
        cliente = get_brain_client()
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

    contenido_lf = contenido_orig.replace("\r\n", "\n")
    buscar_lf = bloque_buscar.replace("\r\n", "\n")
    reemplazar_lf = (bloque_reemplazar or "").replace("\r\n", "\n")

    nuevo_contenido = None

    if buscar_lf in contenido_lf:
        nuevo_contenido = contenido_lf.replace(buscar_lf, reemplazar_lf, 1)
    else:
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
        for tipo, ruta_f in _obtener_indice_proyecto(ruta):
            if tipo == "file" and _es_archivo_codigo_o_config(os.path.basename(ruta_f)):
                archivos_a_revisar.append(ruta_f)

    hallazgos = []
    patrones_riesgo = [
        (r"except\s*:", "Uso de 'except:' genérico sin capturar excepción específica"),
        (r"(?:password|secret|api_key|token)\s*=\s*['\"][^'\"]{6,}['\"]", "Posible credencial hardcodeada en el código"),
        (r"eval\s*\(", "Uso peligroso de eval()"),
        (r"SELECT\s+.*?\+\s*", "Posible concatenación insegura en consulta SQL"),
        (r"innerHTML\s*=", "Asignación directa a innerHTML (riesgo XSS)"),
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


def inspeccionar_git_proyecto(ruta_proyecto=""):
    """Muestra rama actual, archivos modificados y diff resumido del repositorio activo."""
    raiz = _resolver_ruta_codigo(ruta_proyecto, buscar_existente=True)
    if not os.path.isdir(raiz):
        return f"❌ No existe la carpeta '{ruta_proyecto}'."
    if not os.path.isdir(os.path.join(raiz, ".git")):
        return f"ℹ️ '{os.path.basename(raiz)}' aún no es un repositorio Git inicializado."

    try:
        st = subprocess.run(["git", "status", "-sb"], cwd=raiz, capture_output=True, text=True, timeout=8)
        diff = subprocess.run(["git", "diff", "--stat"], cwd=raiz, capture_output=True, text=True, timeout=8)
        log = subprocess.run(["git", "log", "-n", "3", "--oneline"], cwd=raiz, capture_output=True, text=True, timeout=8)
        partes = [
            f"🌿 Estado Git en '{os.path.basename(raiz)}':",
            (st.stdout or "").strip(),
        ]
        if diff.stdout and diff.stdout.strip():
            partes.append(f"Cambios sin commit:\n{diff.stdout.strip()}")
        if log.stdout and log.stdout.strip():
            partes.append(f"Últimos commits:\n{log.stdout.strip()}")
        return "\n\n".join(partes)
    except Exception as e:
        return f"❌ Error consultando Git: {e}"


def ejecutar_suite_tests(ruta_proyecto="", filtro=""):
    """Detecta y ejecuta la suite de pruebas del proyecto (pytest, npm test, go test, cargo test)."""
    raiz = _resolver_ruta_codigo(ruta_proyecto, buscar_existente=True)
    if not os.path.isdir(raiz):
        return f"❌ No existe la carpeta '{ruta_proyecto}'."

    cmd = None
    if os.path.isfile(os.path.join(raiz, "package.json")):
        cmd = ["npm", "test", "--", "--watchAll=false"] if not filtro else ["npm", "test", "--", filtro]
    elif os.path.isfile(os.path.join(raiz, "pytest.ini")) or os.path.isfile(os.path.join(raiz, "pyproject.toml")) or any(
        os.path.basename(r).startswith("test_") for _, r in _obtener_indice_proyecto(raiz)
    ):
        cmd = ["pytest", "-q"] + ([filtro] if filtro else [])
    elif os.path.isfile(os.path.join(raiz, "go.mod")):
        cmd = ["go", "test", "./..."]
    elif os.path.isfile(os.path.join(raiz, "Cargo.toml")):
        cmd = ["cargo", "test"]

    if not cmd:
        return f"ℹ️ No detecté una suite de tests estándar en '{os.path.basename(raiz)}'."

    try:
        res = subprocess.run(
            cmd,
            cwd=raiz,
            shell=(os.name == "nt" and cmd[0] == "npm"),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=60,
        )
        salida = ((res.stdout or "") + "\n" + (res.stderr or "")).strip()
        icono = "✅" if res.returncode == 0 else "❌"
        return f"{icono} Resultado tests ({' '.join(cmd)}):\n{salida[-3500:]}"
    except subprocess.TimeoutExpired:
        return "⏱️ La ejecución de tests superó el límite de 60 segundos."
    except Exception as e:
        return f"❌ Error ejecutando tests: {e}"


def gestionar_codigo(modo, ruta_archivo="", especificaciones="", bloque_buscar="", bloque_reemplazar=""):
    m = (modo or "").strip().lower()

    if m == "fijar_carpeta":
        ruta = _resolver_ruta_codigo(ruta_archivo, buscar_existente=True)
        if not os.path.isdir(ruta):
            return f"❌ No existe la carpeta '{ruta_archivo}'. Sigo en: '{DIRECTORIO_TRABAJO_ACTIVO or BASE_DIR}'."
        fijar_directorio_trabajo(ruta)
        perfil = detectar_contexto_proyecto(DIRECTORIO_TRABAJO_ACTIVO)
        return (
            f"📌 Carpeta de trabajo fijada en: '{DIRECTORIO_TRABAJO_ACTIVO}'.\n"
            f"🧰 Stack detectado: {perfil}"
        )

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

    elif m == "estado_git":
        return inspeccionar_git_proyecto(ruta_archivo)

    elif m == "ejecutar_tests":
        return ejecutar_suite_tests(ruta_archivo, especificaciones)

    return f"❌ Modo '{modo}' no reconocido en gestionar_codigo."