import os
import re
import math
import sqlite3
from datetime import datetime
from collections import Counter
from config import ARCHIVO_MEMORIA, DB_MEMORIA

def _conectar():
    conn = sqlite3.connect(DB_MEMORIA)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS recuerdos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            contenido TEXT UNIQUE NOT NULL,
            fecha TEXT NOT NULL
        )
    """)
    conn.commit()
    return conn

def _migrar_txt_si_existe():
    if not os.path.exists(ARCHIVO_MEMORIA):
        return
    with _conectar() as conn:
        total = conn.execute("SELECT COUNT(*) FROM recuerdos").fetchone()[0]
        if total > 0:
            return
        with open(ARCHIVO_MEMORIA, "r", encoding="utf-8") as f:
            for linea in f:
                texto = linea.strip().lstrip("-").strip()
                if texto:
                    conn.execute(
                        "INSERT OR IGNORE INTO recuerdos (contenido, fecha) VALUES (?, ?)",
                        (texto, datetime.now().strftime("%Y-%m-%d %H:%M"))
                    )
        conn.commit()

def _tokenizar(texto):
    return re.findall(r'[a-záéíóúñü0-9]{3,}', texto.lower())

def guardar_recuerdo(texto):
    texto_limpio = texto.strip()
    if not texto_limpio:
        return "El recuerdo estaba vacío."
    _migrar_txt_si_existe()
    with _conectar() as conn:
        conn.execute(
            "INSERT OR IGNORE INTO recuerdos (contenido, fecha) VALUES (?, ?)",
            (texto_limpio, datetime.now().strftime("%Y-%m-%d %H:%M"))
        )
        conn.commit()
    with open(ARCHIVO_MEMORIA, "a", encoding="utf-8") as f:
        f.write(f"- {texto_limpio}\n")
    print(f"\n💾 [MEMORIA SQLite]: {texto_limpio}")
    return f"Recuerdo guardado: {texto_limpio}"

def buscar_recuerdos_relevantes(consulta="", limite=6):
    """Recupera los recuerdos más relevantes por similitud léxica + los más recientes."""
    _migrar_txt_si_existe()
    with _conectar() as conn:
        filas = conn.execute("SELECT id, contenido, fecha FROM recuerdos ORDER BY id DESC").fetchall()

    if not filas:
        return "Aún no tienes recuerdos guardados sobre el usuario."

    tokens_q = _tokenizar(consulta)
    if not tokens_q:
        seleccion = filas[:limite]
        return "\n".join(f"- {r[1]} ({r[2]})" for r in seleccion)

    # Ponderación TF-IDF ligera en Python puro
    docs = [_tokenizar(r[1]) for r in filas]
    num_docs = len(docs)
    df = Counter()
    for d in docs:
        df.update(set(d))

    puntuados = []
    for idx, (rec_id, contenido, fecha) in enumerate(filas):
        tf = Counter(docs[idx])
        score = 0.0
        for tok in tokens_q:
            if tok in tf:
                idf = math.log((num_docs + 1) / (df[tok] + 1)) + 1.0
                score += tf[tok] * idf
        # Pequeño impulso a recuerdos recientes
        score += 0.05 * (1.0 / (idx + 1))
        puntuados.append((score, contenido, fecha))

    puntuados.sort(key=lambda x: x[0], reverse=True)
    seleccion = puntuados[:limite]
    return "\n".join(f"- {c} ({f})" for _, c, f in seleccion)

def cargar_memoria():
    return buscar_recuerdos_relevantes("", limite=8)