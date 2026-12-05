import os
import docx
import openpyxl
from config import RUTA_ESCRITORIO, RUTA_DOCUMENTOS, RUTA_DESCARGAS
from nucleo.rutas import resolver_ruta_archivo

try:
    from pypdf import PdfReader
except ImportError:
    PdfReader = None

try:
    from docling.document_converter import DocumentConverter
    DOCLING_DISPONIBLE = True
except ImportError:
    DocumentConverter = None
    DOCLING_DISPONIBLE = False

_CONVERSOR_DOCLING = None

EXTENSIONES_SOPORTADAS = (".pdf", ".docx", ".xlsx", ".pptx", ".html", ".csv", ".txt", ".md", ".py", ".json")
EXTENSIONES_DOCLING = (".pdf", ".docx", ".pptx", ".html")


def _obtener_conversor_docling():
    """Inicializa DocumentConverter una sola vez bajo demanda para no ralentizar el arranque."""
    global _CONVERSOR_DOCLING
    if not DOCLING_DISPONIBLE:
        return None
    if _CONVERSOR_DOCLING is None:
        print("🧠 [DOCLING]: Inicializando motor de análisis estructural de documentos...")
        _CONVERSOR_DOCLING = DocumentConverter()
    return _CONVERSOR_DOCLING


def _extraer_con_docling(ruta):
    """Convierte PDFs complejos, tablas y presentaciones a Markdown estructurado."""
    conversor = _obtener_conversor_docling()
    if conversor is None:
        return None
    resultado = conversor.convert(ruta)
    return resultado.document.export_to_markdown().strip()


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
    nombre_arch = os.path.basename(ruta)
    print(f"\n📚 [LECTOR DOCUMENTOS]: Leyendo {nombre_arch}...")

    try:
        texto_completo = ""

        # 1. Intentar extracción estructural avanzada con Docling para PDF, DOCX, PPTX y HTML
        if DOCLING_DISPONIBLE and ext in EXTENSIONES_DOCLING:
            try:
                md_docling = _extraer_con_docling(ruta)
                if md_docling:
                    texto_completo = f"[DOCUMENTO ESTRUCTURADO (Docling): {nombre_arch}]\n\n{md_docling}"
            except Exception as e_docling:
                print(f"⚠️ [DOCLING]: Fallback a lector clásico por error: {e_docling}")

        # 2. Lectores nativos ligeros / respaldo automático
        if not texto_completo:
            if ext == ".pdf":
                if PdfReader is None:
                    return "Falta instalar 'docling' o 'pypdf' para leer archivos PDF."
                reader = PdfReader(ruta)
                total_pags = len(reader.pages)
                bloques = [f"[PDF: {nombre_arch} | Total páginas: {total_pags}]"]
                for i, page in enumerate(reader.pages[:25], start=1):
                    txt = (page.extract_text() or "").strip()
                    if txt:
                        bloques.append(f"--- Página {i} ---\n{txt}")
                texto_completo = "\n\n".join(bloques)

            elif ext == ".docx":
                doc = docx.Document(ruta)
                partes = [f"[WORD: {nombre_arch}]"]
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
                partes = [f"[EXCEL: {nombre_arch}]"]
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
            return f"El documento '{nombre_arch}' no contiene texto extraíble."

        return texto_completo[:14000]
    except Exception as e:
        return f"Error al leer '{nombre_arch}': {e}"