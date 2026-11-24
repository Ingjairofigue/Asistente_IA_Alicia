import os
import re
import subprocess
from config import BASE_DIR, RUTA_ESCRITORIO, RUTA_DOCUMENTOS, RUTA_DESCARGAS
from habilidades.programador import normalizar_ruta_usuario, fijar_directorio_trabajo, obtener_directorio_trabajo

RUTA_USUARIO = os.path.expanduser("~")

COMANDOS_BLOQUEADOS = (
    r"\bformat\b",
    r"\bshutdown\b",
    r"\breboot\b",
    r"\bdel\s+/[sqf]",
    r"\brmdir\s+/s",
    r"\brm\s+-rf\s+[/\\~]",
    r"\breg\s+(delete|add)\b",
    r"\bnet\s+user\b",
    r"\btaskkill\s+/f\s+/im\s+(explorer|svchost|wininit|csrss)",
    r"\btaskkill\b.*(?:/im\s+python|python\.exe)",
)

def _resolver_directorio_trabajo(directorio):
    activo = obtener_directorio_trabajo()
    if not directorio or not directorio.strip():
        return activo or BASE_DIR

    ruta = normalizar_ruta_usuario(os.path.expandvars(directorio.strip().strip('"').strip("'")))
    if os.path.isabs(ruta):
        return ruta if os.path.isdir(ruta) else None

    raices = [r for r in (activo, RUTA_USUARIO, BASE_DIR, RUTA_ESCRITORIO, RUTA_DOCUMENTOS, RUTA_DESCARGAS) if r]
    for raiz in raices:
        candidato = os.path.join(raiz, ruta)
        if os.path.isdir(candidato):
            return candidato

    return None

def _es_comando_seguro(comando):
    cmd_lower = comando.strip().lower()
    for patron in COMANDOS_BLOQUEADOS:
        if re.search(patron, cmd_lower):
            return False, f"Comando bloqueado por política de seguridad ({patron})."
    return True, ""

def ejecutar_comando_dev(comando, directorio="", timeout_seg=45, segundo_plano=False):
    seguro, motivo = _es_comando_seguro(comando)
    if not seguro:
        return f"❌ {motivo}"

    cwd = _resolver_directorio_trabajo(directorio)
    if not cwd:
        activo = obtener_directorio_trabajo() or BASE_DIR
        return f"❌ No encontré la carpeta '{directorio}'. Permanezco dentro de '{activo}'."

    # WHY: Si aún no hay carpeta activa y entramos a un proyecto externo, queda anclada automáticamente
    if not obtener_directorio_trabajo() and os.path.abspath(cwd) != os.path.abspath(BASE_DIR):
        fijar_directorio_trabajo(cwd)

    # WHY: Impide que Git escale hacia C:\Users\LENOVO\.git y confunda el repositorio del proyecto
    env = os.environ.copy()
    env["GIT_CEILING_DIRECTORIES"] = os.path.dirname(os.path.abspath(cwd))

    print(f"\n🛠️ [TERMINAL DEV] ({os.path.basename(cwd)}): {comando}")

    try:
        if segundo_plano:
            flags = subprocess.CREATE_NEW_CONSOLE if os.name == "nt" else 0
            proc = subprocess.Popen(
                comando,
                cwd=cwd,
                shell=True,
                env=env,
                creationflags=flags
            )
            return f"🚀 Proceso iniciado en segundo plano (PID {proc.pid}) dentro de '{cwd}': {comando}"

        proceso = subprocess.run(
            comando,
            cwd=cwd,
            shell=True,
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=min(int(timeout_seg), 90)
        )

        stdout = (proceso.stdout or "").strip()
        stderr = (proceso.stderr or "").strip()

        bloques = [f"Directorio: {cwd}", f"Código de salida: {proceso.returncode}"]
        if stdout:
            bloques.append(f"--- SALIDA ---\n{stdout[-4500:]}")
        if stderr:
            bloques.append(f"--- ERRORES / STDERR ---\n{stderr[-2500:]}")
        if not stdout and not stderr:
            bloques.append("(Comando completado sin salida en consola)")

        return "\n".join(bloques)

    except subprocess.TimeoutExpired:
        return f"⏱️ El comando superó el límite de {timeout_seg} segundos y fue detenido."
    except Exception as e:
        return f"❌ Error ejecutando comando en terminal: {e}"