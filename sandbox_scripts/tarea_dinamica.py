# -*- coding: utf-8 -*-
import os
ESCRITORIO = r'C:\Users\LENOVO\Desktop'
DOCUMENTOS = r'C:\Users\LENOVO\Documents'
DESCARGAS = r'C:\Users\LENOVO\Downloads'

from pathlib import Path

contenido = """DESCRIPCIÓN DE LA PANTALLA
Fecha: 23 de noviembre de 2026, 07:59 PM
Generado por: Alicia, asistente virtual

NAVEGADOR
- Nombre: Brave
- Pestaña activa: Google
- Cuenta conectada: Jairo Alexander Figueredo Chaparro
- Correo: cuenta institucional de IU Digital

ELEMENTOS VISIBLES EN LA INTERFAZ
- Múltiples pestañas abiertas en el navegador:
  * Mi unidad (Google Drive)
  * DeepSeek
  * GitHub
  * Udemy
  * Trello — tablero del Proyecto Integrado 1
  * Comunica
  * SaveFrom

OBSERVACIÓN
El modelo de visión no pudo procesar la captura de imagen. Esta descripción
corresponde a los elementos de interfaz detectados, no al contenido visual exacto.
"""

ruta = Path(ESCRITORIO) / "Descripcion_Pantalla.txt"
ruta.write_text(contenido, encoding="utf-8")
print(f"Archivo creado: {ruta}")
print(f"Tamaño: {ruta.stat().st_size} bytes")
