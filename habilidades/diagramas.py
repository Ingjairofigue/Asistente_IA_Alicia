import os
import re
import base64
import urllib.request
import urllib.error
from openai import OpenAI
from config import BRAIN_API_KEY, BRAIN_BASE_URL, MODELO_IA
from habilidades.archivos import resolver_ruta_archivo

def _limpiar_mermaid(texto):
    texto = texto.strip()
    bloque = re.search(r"```(?:mermaid)?\s*(.*?)```", texto, re.DOTALL | re.IGNORECASE)
    if bloque:
        return bloque.group(1).strip()
    return texto

def _descargar_png_mermaid(codigo_mermaid, ruta_salida):
    b64 = base64.urlsafe_b64encode(codigo_mermaid.encode("utf-8")).decode("ascii")
    url = f"https://mermaid.ink/img/{b64}?type=png&bgColor=FFFFFF"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=15) as resp:
        data = resp.read()
        if len(data) < 200:
            raise ValueError("La imagen generada está vacía.")
        os.makedirs(os.path.dirname(os.path.abspath(ruta_salida)), exist_ok=True)
        with open(ruta_salida, "wb") as f:
            f.write(data)

def crear_diagrama_visual(archivo, instruccion):
    ruta = resolver_ruta_archivo(archivo, buscar_existente=False)
    if not ruta.lower().endswith(".png"):
        ruta = os.path.splitext(ruta)[0] + ".png"

    print(f"\n📐 [DIAGRAMA UML]: Generando {os.path.basename(ruta)}...")

    client = OpenAI(api_key=BRAIN_API_KEY, base_url=BRAIN_BASE_URL, timeout=25.0)
    prompt = f"""Genera ÚNICAMENTE código válido en sintaxis Mermaid (sin bloques ``` ni explicaciones) para renderizar este diagrama:
Solicitud: {instruccion}

Reglas estrictas de sintaxis Mermaid para evitar errores de renderizado:
1. Usa 'classDiagram' para diagramas de clases UML, 'erDiagram' para entidad-relación, o 'flowchart TD' para flujos/arquitectura.
2. En 'classDiagram', NO uses paréntesis ni tildes ni caracteres especiales dentro de los atributos o nombres de clase (ej. escribe '+ObjectId idGenero' o '+String nombre', nunca '+idGenero (PK)').
3. Para relaciones en 'classDiagram' usa sintaxis estándar como: Genero "1" --> "0..*" Media : pertenece
4. Si piden disposición tipo estrella con una entidad central, declara primero la clase central y luego las entidades periféricas apuntando hacia ella.
"""
    try:
        resp = client.chat.completions.create(
            model=MODELO_IA,
            temperature=0.1,
            messages=[
                {"role": "system", "content": "Eres un arquitecto de software experto en sintaxis Mermaid v11. Devuelves solo el código puro."},
                {"role": "user", "content": prompt}
            ]
        )
        codigo = _limpiar_mermaid(resp.choices[0].message.content)

        try:
            _descargar_png_mermaid(codigo, ruta)
        except Exception:
            # Segundo intento pidiendo simplificar sintaxis si mermaid.ink rechazó algún carácter
            resp_fix = client.chat.completions.create(
                model=MODELO_IA,
                temperature=0.0,
                messages=[
                    {"role": "user", "content": f"Corrige cualquier error de sintaxis en este código Mermaid y devuélvelo limpio sin backticks:\n\n{codigo}"}
                ]
            )
            codigo_corregido = _limpiar_mermaid(resp_fix.choices[0].message.content)
            _descargar_png_mermaid(codigo_corregido, ruta)

        os.startfile(ruta)
        return f"Diagrama UML '{os.path.basename(ruta)}' generado en tu Escritorio y abierto en pantalla."
    except Exception as e:
        return f"No pude renderizar el diagrama a PNG ({e}). Puedes pedirme que lo guarde en formato .md."