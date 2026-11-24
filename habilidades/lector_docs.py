import os
import docx
import openpyxl
from config import RUTA_ESCRITORIO, RUTA_DOCUMENTOS, RUTA_DESCARGAS, BASE_DIR
from habilidades.archivos import resolver_ruta_archivo

try:
    from pypdf import PdfReader
except ImportError:
    PdfReader = None

EXTENSIONES_SOPORTADAS = (".pdf", ".docx", ".xlsx", ".csv", ".txt", ".md", ".py", ".json")

def listar_documentos_recientes(limite=12):
    carpetas = [RUTA_DESCARGAS, RUTA_ESCRITORIO, RUTA_DOCUMENTOS]
    encontrados = []
    for carpeta in carpetas:
        if not os.path.exists(carpeta):
            continue
        for arch in os.listdir(carpeta):
            ruta = os.path.join(carpeta, arch)
            if os.path.isfile(ruta) and arch.lower().endswith(EXTENSIONES_SOPORTADAS):
                encontrados.append((os.path.getmtime(ruta), arch, os.path.basename(carpeta)))
    encontrados.sort(reverse=True)
    if not encontrados:
        return "No encontré documentos recientes en Descargas, Escritorio ni Documentos."
    return "\n".join(f"- {nombre} (en {ubic})" for _, nombre, ubic in encontrados[:limite])

def leer_documento_profundo(referencia, consulta=""):
    if referencia.strip().lower() in ("listar", "recientes", "todos"):
        return listar_documentos_recientes()

    ruta = resolver_ruta_archivo(referencia, buscar_existente=True)
    if not os.path.exists(ruta):
        return f"No encontré el documento '{referencia}'. Archivos recientes disponibles:\n{listar_documentos_recientes(6)}"

    ext = os.path.splitext(ruta)[1].lower()
    print(f"\n📚 [LECTOR DOCUMENTOS]: Leyendo {os.path.basename(ruta)}...")

    try:
        if ext == ".pdf":
            if PdfReader is None:
                return "Falta instalar 'pypdf' (ejecuta: pip install pypdf) para leer archivos PDF."
            reader = PdfReader(ruta)
            total_pags = len(reader.pages)
            bloques = [f"[PDF: {os.path.basename(ruta)} | Total páginas: {total_pags}]"]
            for i, page in enumerate(reader.pages[:25], start=1):
                txt = (page.extract_text() or "").strip()
                if txt:
                    bloques.append(f"--- Página {i} ---\n{txt}")
            texto_completo = "\n\n".join(bloques)

        elif ext == ".docx":
            doc = docx.Document(ruta)
            partes = [f"[WORD: {os.path.basename(ruta)}]"]
            for p in doc.paragraphs:
                if p.text.strip():
                    partes.append(p.text.strip())
            for idx_t, tabla in enumerate(doc.tables, start=1):
                partes.append(f"--- Tabla {idx_t} ---")
                for fila in tabla.rows:
                    partes.append(" | ".join(c.text.strip() for c in fila.cells))
            texto_completo = "\n".join(partes)

        elif ext == ".xlsx":
            wb = openpyxl.load_workbook(ruta, data_only=True)
            partes = [f"[EXCEL: {os.path.basename(ruta)}]"]
            for hoja in wb.sheetnames:
                partes.append(f"--- Hoja: {hoja} ---")
                for fila in list(wb[hoja].iter_rows(values_only=True))[:120]:
                    if any(v is not None for v in fila):
                        partes.append(" | ".join("" if v is None else str(v) for v in fila))
            texto_completo = "\n".join(partes)

        else:
            with open(ruta, "r", encoding="utf-8", errors="replace") as f:
                texto_completo = f.read()

        if not texto_completo.strip():
            return f"El documento '{os.path.basename(ruta)}' no contiene texto extraíble."

        return texto_completo[:12000]
    except Exception as e:
        return f"Error al leer '{os.path.basename(ruta)}': {e}"