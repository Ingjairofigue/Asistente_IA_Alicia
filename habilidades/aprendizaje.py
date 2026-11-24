import os
import json
from config import BASE_DIR

ARCHIVO_APRENDIZAJE = os.path.join(BASE_DIR, "aprendizaje.json")

REGLAS_BASE = {
    "graficos": [
        "Ordenar siempre los datos de mayor a menor cuando representen rankings, departamentos o categorías.",
        "Incluir etiquetas de valores o porcentajes visibles y títulos claros en cada eje."
    ],
    "archivos": [
        "Usar estructura profesional con encabezados claros, listas organizadas y buena redacción."
    ],
    "general": []
}

def _cargar_datos():
    if not os.path.exists(ARCHIVO_APRENDIZAJE):
        _guardar_datos(REGLAS_BASE)
        return dict(REGLAS_BASE)
    try:
        with open(ARCHIVO_APRENDIZAJE, "r", encoding="utf-8") as f:
            datos = json.load(f)
        for cat in REGLAS_BASE:
            datos.setdefault(cat, [])
        return datos
    except Exception:
        return dict(REGLAS_BASE)

def _guardar_datos(datos):
    with open(ARCHIVO_APRENDIZAJE, "w", encoding="utf-8") as f:
        json.dump(datos, f, ensure_ascii=False, indent=2)

def registrar_aprendizaje(categoria, regla):
    """Guarda una nueva regla o preferencia aprendida por experiencia."""
    cat = categoria.strip().lower()
    if cat not in ("graficos", "archivos", "general"):
        cat = "general"

    regla_limpia = regla.strip().rstrip(".") + "."
    datos = _cargar_datos()

    # Evitar duplicados exactos
    if not any(regla_limpia.lower() == r.lower() for r in datos[cat]):
        datos[cat].append(regla_limpia)
        _guardar_datos(datos)
        print(f"\n🎓 [NUEVO APRENDIZAJE - {cat.upper()}]: {regla_limpia}")

def obtener_aprendizajes(categoria):
    """Devuelve todas las reglas aprendidas para una habilidad específica."""
    datos = _cargar_datos()
    reglas = datos.get(categoria, []) + (datos.get("general", []) if categoria != "general" else [])
    if not reglas:
        return "Sin reglas adicionales."
    return "\n".join(f"- {r}" for r in reglas)