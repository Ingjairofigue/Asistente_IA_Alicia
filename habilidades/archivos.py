import os
import re
import json
from openai import OpenAI
import docx
from docx.shared import Pt
import openpyxl
from openpyxl.styles import Font
from config import DEEPSEEK_KEY, DEEPSEEK_URL, MODELO_IA, BASE_DIR, RUTA_ESCRITORIO, RUTA_DOCUMENTOS, RUTA_DESCARGAS
from habilidades.aprendizaje import obtener_aprendizajes

def resolver_ruta_archivo(referencia, buscar_existente=False):
    ref = referencia.strip().strip('"').strip("'")
    if os.path.isabs(ref):
        return ref

    ref_norm = ref.replace("\\", "/")
    partes = ref_norm.split("/", 1)
    mapa = {
        "escritorio": RUTA_ESCRITORIO, "desktop": RUTA_ESCRITORIO,
        "documentos": RUTA_DOCUMENTOS, "documents": RUTA_DOCUMENTOS,
        "descargas": RUTA_DESCARGAS, "downloads": RUTA_DESCARGAS,
        "alis": BASE_DIR, "proyecto": BASE_DIR,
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

def _convertir_valor_excel(val_str):
    s = val_str.strip()
    if not s:
        return ""
    limpio = s.replace("$", "").replace(" ", "")
    if limpio.endswith("%"):
        try:
            num = float(limpio[:-1].replace(",", "."))
            return round(num / 100.0, 6)
        except ValueError:
            return s
    try:
        if "." in limpio and limpio.count(".") == 1 and len(limpio.split(".")[1]) != 3:
            return float(limpio)
        solo_digitos = limpio.replace(".", "").replace(",", "")
        if solo_digitos.lstrip("-").isdigit():
            if "," in limpio and "." not in limpio and len(limpio.split(",")[1]) != 3:
                return float(limpio.replace(",", "."))
            return int(solo_digitos)
    except ValueError:
        pass
    return s

def _leer_archivo(ruta):
    ext = os.path.splitext(ruta)[1].lower()
    if ext == ".docx":
        doc = docx.Document(ruta)
        lineas = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
        for tabla in doc.tables:
            for fila in tabla.rows:
                lineas.append(" | ".join(c.text.strip() for c in fila.cells))
        return "\n".join(lineas)
    elif ext == ".xlsx":
        wb = openpyxl.load_workbook(ruta, data_only=True)
        salida = []
        for hoja in wb.sheetnames:
            salida.append(f"[HOJA: {hoja}]")
            for fila in wb[hoja].iter_rows(values_only=True):
                if any(v is not None for v in fila):
                    salida.append(" | ".join("" if v is None else str(v) for v in fila))
        return "\n".join(salida)
    else:
        with open(ruta, "r", encoding="utf-8", errors="replace") as f:
            return f.read()

def _agregar_negritas_word(parrafo, texto):
    for parte in re.split(r'(\*\*.*?\*\*)', texto):
        if parte.startswith("**") and parte.endswith("**") and len(parte) > 4:
            parrafo.add_run(parte[2:-2]).bold = True
        else:
            parrafo.add_run(parte)

def _escribir_archivo(ruta, contenido):
    os.makedirs(os.path.dirname(os.path.abspath(ruta)), exist_ok=True)
    ext = os.path.splitext(ruta)[1].lower()

    if ext == ".docx":
        doc = docx.Document()
        doc.styles["Normal"].font.name = "Calibri"
        doc.styles["Normal"].font.size = Pt(11)
        for linea in contenido.splitlines():
            ls = linea.strip()
            if not ls:
                continue
            if ls.startswith("### "):
                doc.add_heading(ls[4:], level=3)
            elif ls.startswith("## "):
                doc.add_heading(ls[3:], level=2)
            elif ls.startswith("# "):
                doc.add_heading(ls[2:], level=1)
            elif ls.startswith(("- ", "* ")):
                p = doc.add_paragraph(style="List Bullet")
                _agregar_negritas_word(p, ls[2:])
            elif re.match(r'^\d+\.\s+', ls):
                p = doc.add_paragraph(style="List Number")
                _agregar_negritas_word(p, re.sub(r'^\d+\.\s+', '', ls))
            else:
                p = doc.add_paragraph()
                _agregar_negritas_word(p, ls)
        doc.save(ruta)

    elif ext == ".xlsx":
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Datos"
        filas = 0
        for linea in contenido.splitlines():
            ls = linea.strip()
            if not ls:
                continue
            if ls.startswith("[HOJA:") and ls.endswith("]"):
                nombre_hoja = ls[6:-1].strip()[:31]
                if filas == 0:
                    ws.title = nombre_hoja
                else:
                    ws = wb.create_sheet(title=nombre_hoja)
                    filas = 0
                continue
            sep = "|" if "|" in ls else (";" if ";" in ls else ",")
            celdas = [_convertir_valor_excel(c) for c in ls.split(sep)]
            ws.append(celdas)
            filas += 1
            if filas == 1:
                for cell in ws[1]:
                    cell.font = Font(bold=True)

        for hoja in wb.worksheets:
            for col in hoja.columns:
                max_len = max((len(str(c.value or "")) for c in col), default=10)
                hoja.column_dimensions[col[0].column_letter].width = min(max_len + 4, 42)
        wb.save(ruta)

    else:
        with open(ruta, "w", encoding="utf-8") as f:
            f.write(contenido)

def gestionar_archivo(modo, especificacion):
    if "|" in especificacion:
        ref_archivo, instruccion = [x.strip() for x in especificacion.split("|", 1)]
    else:
        ref_archivo, instruccion = especificacion.strip(), "Generar contenido completo."

    if modo == "eliminar":
        ruta = resolver_ruta_archivo(ref_archivo, buscar_existente=True)
        if not os.path.exists(ruta):
            return f"No encontré el archivo '{ref_archivo}' en tu Escritorio ni en Documentos."
        try:
            os.remove(ruta)
            return f"Archivo '{os.path.basename(ruta)}' eliminado correctamente."
        except PermissionError:
            return f"No pude eliminar '{os.path.basename(ruta)}' porque está abierto en otro programa."

    es_edicion = (modo == "editar")
    ruta = resolver_ruta_archivo(ref_archivo, buscar_existente=es_edicion)
    if not os.path.splitext(ruta)[1]:
        ruta += ".docx" if "word" in instruccion.lower() else ".txt"

    print(f"\n📄 [ARCHIVO - {modo.upper()}]: {ruta}")

    contenido_previo = ""
    if es_edicion:
        if not os.path.exists(ruta):
            return f"No encontré '{os.path.basename(ruta)}' en Escritorio ni en Documentos."
        contenido_previo = _leer_archivo(ruta)

    ext = os.path.splitext(ruta)[1].lower()
    if ext == ".docx":
        reglas = "Usa formato Markdown limpio (# título, ## subtítulo, - listas, **negritas**). Sin bloques ```."
    elif ext == ".xlsx":
        reglas = "Usa filas separadas por '|'. La primera fila debe ser el encabezado y las siguientes solo datos numéricos sin símbolos de texto innecesarios."
    else:
        reglas = "Escribe únicamente el contenido exacto del archivo sin bloques ``` ni explicaciones."

    reglas_aprendidas = obtener_aprendizajes("archivos")

    client = OpenAI(api_key=DEEPSEEK_KEY, base_url=DEEPSEEK_URL)
    prompt = (
        f"Archivo: {os.path.basename(ruta)}\n"
        f"Instrucción: {instruccion}\n"
        f"\n=== PREFERENCIAS APRENDIDAS ===\n{reglas_aprendidas}\n"
        + (f"\n=== CONTENIDO ACTUAL ===\n{contenido_previo}\n" if es_edicion else "")
        + f"\n=== REGLAS ===\n{reglas}\nDevuelve JSON con: 'contenido' (string) y 'abrir' (bool)."
    )

    try:
        resp = client.chat.completions.create(
            model=MODELO_IA,
            messages=[
                {"role": "system", "content": "Eres un generador preciso de archivos. Respondes solo en JSON válido."},
                {"role": "user", "content": prompt}
            ],
            response_format={"type": "json_object"}
        )
        datos = json.loads(resp.choices[0].message.content)
        contenido = datos.get("contenido", "")
        if not contenido:
            return "No pude generar contenido para el archivo."

        _escribir_archivo(ruta, contenido)
        if datos.get("abrir", ext in (".docx", ".xlsx")):
            try:
                os.startfile(ruta)
            except Exception:
                pass

        verbo = "actualizado" if es_edicion else "creado"
        return f"Archivo '{os.path.basename(ruta)}' {verbo} correctamente en {os.path.dirname(ruta)}."
    except PermissionError:
        return f"El archivo '{os.path.basename(ruta)}' está abierto. Ciérralo e inténtalo de nuevo."
    except Exception as e:
        return f"Error con el archivo: {e}"