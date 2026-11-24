try:
    from ddgs import DDGS
except ImportError:
    from duckduckgo_search import DDGS

def buscar_internet(consulta):
    print(f"\n🌐 [BUSCANDO]: {consulta}")
    try:
        resultados = DDGS().text(consulta, region="co-es", max_results=4)
        if not resultados:
            return "No se encontraron resultados recientes en internet."
        return "\n".join(f"- {r.get('title', '')}: {r.get('body', '')}" for r in resultados)
    except Exception as e:
        return f"Error al consultar internet: {e}"