import os
import sys
import subprocess
from config import BASE_DIR, RUTA_ESCRITORIO, RUTA_DOCUMENTOS, RUTA_DESCARGAS
from habilidades.archivos import resolver_ruta_archivo

SANDBOX_DIR = os.path.join(BASE_DIR, "sandbox_scripts")

PATRONES_BLOQUEADOS = (
    "shutil.rmtree",
    "os.system(",
    "format ",
    "del /f",
    "rmdir /s",
    "winreg",
    "ctypes.windll.user32.ExitWindowsEx",
)

def ejecutar_codigo_python(codigo, descripcion="Tarea dinámica", archivo_salida=""):
    print(f"\n🐍 [PYTHON AUTÓNOMO]: {descripcion}")

    codigo_limpio = codigo.strip()
    if codigo_limpio.startswith("```"):
        lineas = codigo_limpio.splitlines()
        if lineas[0].startswith("```"):
            lineas = lineas[1:]
        if lineas and lineas[-1].startswith("```"):
            lineas = lineas[:-1]
        codigo_limpio = "\n".join(lineas).strip()

    for patron in PATRONES_BLOQUEADOS:
        if patron in codigo_limpio:
            return f"Ejecución bloqueada por seguridad: contiene '{patron}'."

    os.makedirs(SANDBOX_DIR, exist_ok=True)
    ruta_script = os.path.join(SANDBOX_DIR, "tarea_dinamica.py")

    encabezado = (
        "# -*- coding: utf-8 -*-\n"
        "import os\n"
        f"ESCRITORIO = r'{RUTA_ESCRITORIO}'\n"
        f"DOCUMENTOS = r'{RUTA_DOCUMENTOS}'\n"
        f"DESCARGAS = r'{RUTA_DESCARGAS}'\n\n"
    )

    with open(ruta_script, "w", encoding="utf-8") as f:
        f.write(encabezado + codigo_limpio + "\n")

    try:
        resultado = subprocess.run(
            [sys.executable, ruta_script],
            cwd=SANDBOX_DIR,
            capture_output=True,
            text=True,
            timeout=25
        )

        salida = (resultado.stdout or "").strip()
        errores = (resultado.stderr or "").strip()

        if resultado.returncode != 0:
            return f"El script falló (código {resultado.returncode}):\n{errores[-1200:]}"

        if archivo_salida:
            ruta_out = resolver_ruta_archivo(archivo_salida, buscar_existente=True)
            if os.path.exists(ruta_out):
                os.startfile(ruta_out)
                return f"Script ejecutado con éxito. Archivo '{os.path.basename(ruta_out)}' abierto.\nSalida: {salida[:1000]}"

        return f"Script ejecutado correctamente.\nSalida:\n{salida[:6000]}" if salida else "Script ejecutado correctamente sin salida en consola."

    except subprocess.TimeoutExpired:
        return "El script superó el tiempo máximo permitido de 25 segundos y fue detenido."
    except Exception as e:
        return f"Error al ejecutar Python dinámico: {e}"