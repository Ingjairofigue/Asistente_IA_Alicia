import os
import re
import json
from openai import OpenAI
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.chart import BarChart, LineChart, PieChart, AreaChart, Reference
from openpyxl.chart.label import DataLabelList
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import docx
from docx.shared import Inches
from config import DEEPSEEK_KEY, DEEPSEEK_URL, MODELO_IA, MODELO_RAZONADOR
from habilidades.archivos import resolver_ruta_archivo
from habilidades.aprendizaje import obtener_aprendizajes

PALETA_COLORES = ["#38bdf8", "#818cf8", "#f472b6", "#34d399", "#fbbf24", "#a78bfa"]

def _extraer_json(texto):
    """Extrae JSON válido incluso si el modelo razonador añade bloques markdown."""
    texto = texto.strip()
    try:
        return json.loads(texto)
    except json.JSONDecodeError:
        match = re.search(r'\{.*\}', texto, re.DOTALL)
        if match:
            return json.loads(match.group(0))
        raise ValueError("No se pudo interpretar la estructura JSON de los datos.")

def _limpiar_y_desaturar_datos(spec):
    """Ordena, limita a máximo 6 categorías (Top 5 + Otros) y acorta textos largos."""
    encabezados = [str(h)[:24] for h in spec.get("encabezados", [])]
    filas_raw = spec.get("filas", [])
    orden = spec.get("ordenar", "descendente").lower()

    filas = []
    for f in filas_raw:
        if not f or len(f) < 2:
            continue
        etiqueta = str(f[0]).strip()
        if len(etiqueta) > 22:
            etiqueta = etiqueta[:20].rstrip() + "…"
        fila_limpia = [etiqueta]
        for val in f[1:len(encabezados)]:
            try:
                num = float(str(val).replace(",", "").replace("%", "").strip())
                fila_limpia.append(int(num) if num.is_integer() else round(num, 2))
            except (ValueError, TypeError):
                fila_limpia.append(0)
        filas.append(fila_limpia)

    if orden in ("descendente", "ascendente") and len(filas) > 1:
        reverso = (orden == "descendente")
        try:
            filas.sort(key=lambda x: float(x[1]), reverse=reverso)
        except (ValueError, TypeError, IndexError):
            pass

    # Regla anti-saturación: máximo 6 filas (Top 5 + Otros) si no es serie cronológica
    if orden != "ninguno" and len(filas) > 6:
        top5 = filas[:5]
        resto = filas[5:]
        num_cols = len(top5[0])
        fila_otros = ["Otros"] + [
            round(sum(float(r[c]) for r in resto), 2) for c in range(1, num_cols)
        ]
        fila_otros = [
            int(v) if isinstance(v, float) and v.is_integer() else v for v in fila_otros
        ]
        filas = top5 + [fila_otros]

    spec["encabezados"] = encabezados
    spec["filas"] = filas
    return spec

def _construir_excel_con_graficos(ruta, spec):
    """Crea un libro con hoja 'Dashboard' ejecutiva (sin cuadrícula) y hoja 'Datos'."""
    os.makedirs(os.path.dirname(os.path.abspath(ruta)), exist_ok=True)
    wb = openpyxl.Workbook()

    ws_dash = wb.active
    ws_dash.title = "Dashboard"
    ws_dash.views.sheetView[0].showGridLines = False

    ws_datos = wb.create_sheet(title=spec.get("nombre_hoja", "Datos")[:31])

    encabezados = spec.get("encabezados", [])
    filas = spec.get("filas", [])
    if not encabezados or not filas:
        raise ValueError("Faltan encabezados o filas de datos para graficar.")

    # Escribir tabla limpia en hoja Datos
    ws_datos.append(encabezados)
    for cell in ws_datos[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill(start_color="0F172A", end_color="0F172A", fill_type="solid")
        cell.alignment = Alignment(horizontal="center")

    for fila in filas:
        ws_datos.append(fila)

    for col in ws_datos.columns:
        max_len = max((len(str(c.value or "")) for c in col), default=10)
        ws_datos.column_dimensions[col[0].column_letter].width = min(max_len + 5, 32)

    # Título ejecutivo en Dashboard
    ws_dash["B2"] = spec.get("titulo_documento", "Panel Visual de Datos")
    ws_dash["B2"].font = Font(size=16, bold=True, color="0F172A")
    if spec.get("resumen"):
        ws_dash["B3"] = spec["resumen"]
        ws_dash["B3"].font = Font(size=10, italic=True, color="475569")

    num_filas = len(filas) + 1
    cats_ref = Reference(ws_datos, min_col=1, min_row=2, max_row=num_filas)

    graficas = spec.get("graficas", [])[:4]  # Máximo 4 gráficas para mantener claridad
    fila_actual = 5

    for idx_g, g in enumerate(graficas):
        tipo = g.get("tipo", "barras_verticales").lower()
        titulo = g.get("titulo", f"Gráfica {idx_g + 1}")
        cols_datos = [c for c in g.get("columnas_datos", [2]) if 2 <= c <= len(encabezados)] or [2]

        if "pastel" in tipo or "pie" in tipo or "torta" in tipo:
            chart = PieChart()
            chart.dataLabels = DataLabelList()
            chart.dataLabels.showPercent = True
            chart.dataLabels.showCatName = False  # Evita saturación; los nombres van en la leyenda
            chart.dataLabels.showVal = False
            chart.legend.position = "r"
        elif "linea" in tipo or "línea" in tipo or "line" in tipo:
            chart = LineChart()
            chart.style = 10
            if len(cols_datos) == 1:
                chart.legend = None
        elif "area" in tipo or "área" in tipo:
            chart = AreaChart()
            chart.style = 10
            if len(cols_datos) == 1:
                chart.legend = None
        else:
            chart = BarChart()
            chart.type = "bar" if "horizontal" in tipo else "col"
            chart.style = 10
            chart.grouping = "clustered"
            chart.dataLabels = DataLabelList()
            chart.dataLabels.showVal = True
            if len(cols_datos) == 1:
                chart.legend = None

        chart.title = titulo
        chart.width = 20
        chart.height = 12.5

        if not isinstance(chart, PieChart):
            chart.x_axis.title = g.get("eje_x", encabezados[0])
            chart.y_axis.title = g.get("eje_y", "Valor")
            chart.x_axis.delete = False
            chart.y_axis.delete = False

        for c_idx in cols_datos:
            data_ref = Reference(ws_datos, min_col=c_idx, min_row=1, max_row=num_filas)
            chart.add_data(data_ref, titles_from_data=True)

        chart.set_categories(cats_ref)

        # Cuadrícula amplia de 2 columnas sin solapamiento
        letra_celda = "B" if (idx_g % 2 == 0) else "N"
        ws_dash.add_chart(chart, f"{letra_celda}{fila_actual}")

        if idx_g % 2 == 1:
            fila_actual += 26

    wb.save(ruta)

def _construir_imagen_matplotlib(ruta_img, spec):
    os.makedirs(os.path.dirname(os.path.abspath(ruta_img)), exist_ok=True)
    encabezados = spec.get("encabezados", [])
    filas = spec.get("filas", [])
    graficas = spec.get("graficas", [])[:4]

    categorias = [str(f[0]) for f in filas]
    n = max(len(graficas), 1)

    plt.style.use("dark_background")
    fig, axes = plt.subplots(n, 1, figsize=(11, 5.8 * n), dpi=150)
    if n == 1:
        axes = [axes]

    fig.patch.set_facecolor("#0f172a")

    for ax, g in zip(axes, graficas):
        ax.set_facecolor("#1e293b")
        tipo = g.get("tipo", "barras_verticales").lower()
        titulo = g.get("titulo", "Gráfico")
        cols_datos = [c for c in g.get("columnas_datos", [2]) if 2 <= c <= len(encabezados)] or [2]
        c_idx = cols_datos[0]
        valores = [float(f[c_idx - 1]) for f in filas]
        etiqueta_serie = encabezados[c_idx - 1] if c_idx <= len(encabezados) else "Valor"

        if "pastel" in tipo or "pie" in tipo or "torta" in tipo:
            wedges, _, autotexts = ax.pie(
                valores, autopct="%1.1f%%",
                colors=PALETA_COLORES[:len(categorias)], startangle=140,
                pctdistance=0.75, textprops={"color": "#f8fafc", "fontsize": 9, "fontweight": "bold"}
            )
            ax.legend(wedges, categorias, loc="center left", bbox_to_anchor=(1, 0.5), frameon=False)
        elif "horizontal" in tipo:
            bars = ax.barh(categorias[::-1], valores[::-1], color=PALETA_COLORES[0], height=0.6)
            ax.bar_label(bars, fmt="{:,.0f}", padding=6, color="#e2e8f0", fontsize=9)
            ax.set_xlabel(g.get("eje_y", etiqueta_serie))
            ax.set_xlim(right=max(valores) * 1.18 if valores else 10)
        elif "linea" in tipo or "línea" in tipo or "line" in tipo:
            for i, col_i in enumerate(cols_datos):
                vals_i = [float(f[col_i - 1]) for f in filas]
                lbl_i = encabezados[col_i - 1] if col_i <= len(encabezados) else f"Serie {i+1}"
                ax.plot(categorias, vals_i, marker="o", linewidth=2.5, color=PALETA_COLORES[i % len(PALETA_COLORES)], label=lbl_i)
            if len(cols_datos) > 1:
                ax.legend(frameon=False)
            plt.setp(ax.get_xticklabels(), rotation=20, ha="right")
        else:
            bars = ax.bar(categorias, valores, color=PALETA_COLORES[:len(categorias)], width=0.55)
            ax.bar_label(bars, fmt="{:,.0f}", padding=5, color="#e2e8f0", fontsize=9)
            ax.set_ylabel(g.get("eje_y", etiqueta_serie))
            ax.set_ylim(top=max(valores) * 1.18 if valores else 10)
            plt.setp(ax.get_xticklabels(), rotation=20, ha="right")

        ax.set_title(titulo, fontsize=13, fontweight="bold", color="#f8fafc", pad=16)
        ax.grid(axis="y", linestyle="--", alpha=0.2)

    plt.tight_layout(pad=3.0)
    plt.savefig(ruta_img, facecolor=fig.get_facecolor(), bbox_inches="tight")
    plt.close(fig)

def _construir_word_con_grafico(ruta_docx, spec):
    ruta_temp_img = ruta_docx + "_temp_chart.png"
    _construir_imagen_matplotlib(ruta_temp_img, spec)

    doc = docx.Document()
    doc.add_heading(spec.get("titulo_documento", "Reporte Gráfico"), level=1)
    if spec.get("resumen"):
        doc.add_paragraph(spec["resumen"])

    doc.add_picture(ruta_temp_img, width=Inches(6.2))
    doc.add_heading("Tabla de Datos", level=2)

    encabezados = spec.get("encabezados", [])
    filas = spec.get("filas", [])
    tabla = doc.add_table(rows=1, cols=len(encabezados))
    tabla.style = "Light Grid Accent 1"
    for i, h in enumerate(encabezados):
        tabla.rows[0].cells[i].text = str(h)
    for fila in filas:
        row_cells = tabla.add_row().cells
        for i, val in enumerate(fila):
            row_cells[i].text = str(val)

    doc.save(ruta_docx)
    if os.path.exists(ruta_temp_img):
        os.remove(ruta_temp_img)

def _editar_graficos_excel(ruta, instruccion):
    wb = openpyxl.load_workbook(ruta)
    ws = wb["Dashboard"] if "Dashboard" in wb.sheetnames else wb.active

    if not ws._charts:
        return "Ese archivo Excel no tiene gráficos insertados para modificar."

    inst_lower = instruccion.lower()

    if any(w in inst_lower for w in ["elimina", "borra", "quita"]):
        if "todas" in inst_lower or "todos" in inst_lower or len(ws._charts) == 1:
            cantidad = len(ws._charts)
            ws._charts.clear()
            wb.save(ruta)
            return f"Eliminé {cantidad} gráfica(s) de '{os.path.basename(ruta)}'."
        else:
            ws._charts.pop()
            wb.save(ruta)
            return f"Eliminé la última gráfica de '{os.path.basename(ruta)}'."

    chart_actual = ws._charts[0]
    if "pastel" in inst_lower or "pie" in inst_lower or "torta" in inst_lower:
        nuevo = PieChart()
        nuevo.title = chart_actual.title
        nuevo.series = chart_actual.series
        nuevo.dataLabels = DataLabelList()
        nuevo.dataLabels.showPercent = True
        nuevo.dataLabels.showCatName = False
        nuevo.legend.position = "r"
        nuevo.width, nuevo.height = 20, 12.5
        ws._charts[0] = nuevo
    elif "linea" in inst_lower or "línea" in inst_lower:
        nuevo = LineChart()
        nuevo.title = chart_actual.title
        nuevo.series = chart_actual.series
        nuevo.x_axis = chart_actual.x_axis
        nuevo.y_axis = chart_actual.y_axis
        nuevo.width, nuevo.height = 20, 12.5
        ws._charts[0] = nuevo
    elif "barra" in inst_lower:
        nuevo = BarChart()
        nuevo.type = "bar" if "horizontal" in inst_lower else "col"
        nuevo.title = chart_actual.title
        nuevo.series = chart_actual.series
        nuevo.x_axis = chart_actual.x_axis
        nuevo.y_axis = chart_actual.y_axis
        nuevo.dataLabels = DataLabelList()
        nuevo.dataLabels.showVal = True
        nuevo.width, nuevo.height = 20, 12.5
        ws._charts[0] = nuevo

    wb.save(ruta)
    os.startfile(ruta)
    return f"Gráfica actualizada en '{os.path.basename(ruta)}'."

def gestionar_grafico(modo, especificacion):
    if "|" in especificacion:
        ref_archivo, instruccion = [x.strip() for x in especificacion.split("|", 1)]
    else:
        ref_archivo, instruccion = "graficas.xlsx", especificacion.strip()

    print(f"\n📊 [GRÁFICOS - {modo.upper()}]: {ref_archivo} -> {instruccion}")

    if modo == "eliminar":
        ruta = resolver_ruta_archivo(ref_archivo, buscar_existente=True)
        if not os.path.exists(ruta):
            return f"No encontré '{ref_archivo}' en tu Escritorio ni en Documentos."
        if ruta.lower().endswith(".xlsx") and ("hoja" in instruccion.lower() or "dentro" in instruccion.lower() or "gráfica" in instruccion.lower()):
            return _editar_graficos_excel(ruta, "eliminar " + instruccion)
        os.remove(ruta)
        return f"Archivo gráfico '{os.path.basename(ruta)}' eliminado correctamente."

    if modo == "editar":
        ruta = resolver_ruta_archivo(ref_archivo, buscar_existente=True)
        if not os.path.exists(ruta):
            return f"No encontré '{ref_archivo}' para editarlo."
        if ruta.lower().endswith(".xlsx") and any(k in instruccion.lower() for k in ["tipo", "pastel", "barra", "linea", "línea", "elimina", "quita"]) and "orden" not in instruccion.lower():
            try:
                return _editar_graficos_excel(ruta, instruccion)
            except PermissionError:
                return f"Cierra '{os.path.basename(ruta)}' en Excel antes de editarlo."

    ruta = resolver_ruta_archivo(ref_archivo, buscar_existente=(modo == "editar"))
    ext = os.path.splitext(ruta)[1].lower()
    if not ext:
        if "imagen" in instruccion.lower() or "png" in instruccion.lower():
            ruta += ".png"
        elif "word" in instruccion.lower() or "docx" in instruccion.lower():
            ruta += ".docx"
        else:
            ruta += ".xlsx"
        ext = os.path.splitext(ruta)[1].lower()

    reglas_aprendidas = obtener_aprendizajes("graficos")

    client = OpenAI(api_key=DEEPSEEK_KEY, base_url=DEEPSEEK_URL)
    prompt = f"""Diseña un conjunto de datos y visualizaciones limpias, minimalistas y fáciles de leer (cero saturación visual):
Petición del usuario: {instruccion}

=== REGLAS APRENDIDAS DEL USUARIO (OBLIGATORIO) ===
{reglas_aprendidas}

Responde ÚNICAMENTE con un objeto JSON válido (sin texto adicional) con esta estructura exacta:
{{
  "titulo_documento": "Título ejecutivo corto",
  "resumen": "Conclusión clave en 1 sola oración",
  "nombre_hoja": "Datos",
  "ordenar": "descendente | ascendente | ninguno",
  "encabezados": ["Categoría", "Serie Principal", "Serie Secundaria"],
  "filas": [
    ["Item 1", 120, 45],
    ["Item 2", 95, 30]
  ],
  "graficas": [
    {{
      "tipo": "barras_horizontales | barras_verticales | pastel | lineas",
      "titulo": "Título claro y corto",
      "eje_x": "Categoría",
      "eje_y": "Cantidad",
      "columnas_datos": [2]
    }}
  ]
}}
Criterios de diseño limpio:
1. Usa MÁXIMO 5 o 6 filas en total (agrupa el resto como "Otros") para evitar gráficas saturadas.
2. Usa etiquetas cortas en la primera columna (máximo 2 palabras).
3. Cada gráfica debe mostrar 1 sola métrica ('columnas_datos': [2] o [3]) para que sea clara y legible; usa "barras_horizontales" cuando compares lugares/departamentos y "pastel" solo para proporciones de máximo 5 elementos.
4. Usa "ordenar": "ninguno" SOLO si el eje X es tiempo (meses, años, días); en el resto usa "descendente".
"""
    try:
        print("🧠 Pensando diseño de gráficas con motor razonador...")
        try:
            resp = client.chat.completions.create(
                model=MODELO_RAZONADOR,
                messages=[{"role": "user", "content": prompt}]
            )
        except Exception:
            resp = client.chat.completions.create(
                model=MODELO_IA,
                messages=[{"role": "user", "content": prompt}]
            )

        spec = _extraer_json(resp.choices[0].message.content)
        spec = _limpiar_y_desaturar_datos(spec)

        if ext in (".png", ".jpg"):
            _construir_imagen_matplotlib(ruta, spec)
        elif ext == ".docx":
            _construir_word_con_grafico(ruta, spec)
        else:
            if not ruta.lower().endswith(".xlsx"):
                ruta = os.path.splitext(ruta)[0] + ".xlsx"
            _construir_excel_con_graficos(ruta, spec)

        os.startfile(ruta)
        cant = len(spec.get("graficas", [1]))
        return f"Creé '{os.path.basename(ruta)}' en tu Escritorio con un panel limpio de {cant} gráfica(s) y ya lo abrí."

    except PermissionError:
        return f"No pude guardar '{os.path.basename(ruta)}' porque está abierto. Ciérralo e inténtalo de nuevo."
    except Exception as e:
        return f"Ocurrió un error al generar las gráficas: {e}"