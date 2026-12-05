import os
import re
from config import BASE_DIR, RUTA_USUARIO, RUTA_ESCRITORIO, RUTA_DOCUMENTOS, RUTA_DESCARGAS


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


def resolver_ruta_archivo(referencia, buscar_existente=False):
    """Convierte nombres naturales ('escritorio/carta.docx', 'notas.txt') en rutas absolutas reales."""
    ref = referencia.strip().strip('"').strip("'")
    if os.path.isabs(ref):
        return ref

    ref_norm = ref.replace("\\", "/")
    partes = ref_norm.split("/", 1)
    mapa = {
        "escritorio": RUTA_ESCRITORIO,
        "desktop": RUTA_ESCRITORIO,
        "documentos": RUTA_DOCUMENTOS,
        "documents": RUTA_DOCUMENTOS,
        "descargas": RUTA_DESCARGAS,
        "downloads": RUTA_DESCARGAS,
        "alis": BASE_DIR,
        "alicia": BASE_DIR,
        "proyecto": BASE_DIR,
        "usuario": RUTA_USUARIO,
    }
    if len(partes) == 2 and partes[0].lower() in mapa:
        return os.path.join(mapa[partes[0].lower()], partes[1])

    if buscar_existente:
        nombre_buscar = ref.lower()
        carpetas = [RUTA_ESCRITORIO, RUTA_DOCUMENTOS, RUTA_DESCARGAS, BASE_DIR]
        for carpeta in carpetas:
            candidato = os.path.join(carpeta, ref)
            if os.path.exists(candidato):
                return candidato
        for carpeta in carpetas:
            if not os.path.exists(carpeta):
                continue
            for arch in os.listdir(carpeta):
                ruta_cand = os.path.join(carpeta, arch)
                if nombre_buscar in arch.lower() and os.path.isfile(ruta_cand):
                    return ruta_cand

    return os.path.join(RUTA_ESCRITORIO, ref)