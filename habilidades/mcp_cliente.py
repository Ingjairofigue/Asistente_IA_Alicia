import os
import re
import json
import asyncio
import threading
from contextlib import AsyncExitStack
from dotenv import load_dotenv
from config import BASE_DIR

load_dotenv()

try:
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client
    MCP_DISPONIBLE = True
except ImportError:
    MCP_DISPONIBLE = False

RUTA_CONFIG_MCP = os.path.join(BASE_DIR, "mcp_servers.json")


class GestorMCP:
    def __init__(self):
        self.loop = None
        self.hilo = None
        self.exit_stack = None
        self.sesiones = {}
        self.herramientas_openai = []
        self.mapa_rutas = {}  # nombre_openai -> (servidor, nombre_real_mcp)
        self._iniciado = False

    def iniciar(self):
        if self._iniciado:
            return
        self._iniciado = True

        if not MCP_DISPONIBLE:
            print("⚠️ Librería 'mcp' no instalada. Ejecuta: pip install mcp")
            return

        if not os.path.exists(RUTA_CONFIG_MCP):
            return

        with open(RUTA_CONFIG_MCP, "r", encoding="utf-8") as f:
            config = json.load(f)

        servidores = {
            nombre: cfg
            for nombre, cfg in config.get("mcpServers", {}).items()
            if cfg.get("enabled", False)
        }
        if not servidores:
            return

        def _correr_loop():
            self.loop = asyncio.new_event_loop()
            asyncio.set_event_loop(self.loop)
            self.loop.run_until_complete(self._conectar_servidores(servidores))
            self.loop.run_forever()

        self.hilo = threading.Thread(target=_correr_loop, daemon=True)
        self.hilo.start()

    async def _conectar_un_servidor(self, nombre_srv, cfg):
        try:
            env_completo = os.environ.copy()
            for k, v in cfg.get("env", {}).items():
                env_completo[k] = os.path.expandvars(str(v))

            comando = "npx.cmd" if (os.name == "nt" and cfg["command"] == "npx") else cfg["command"]
            params = StdioServerParameters(
                command=comando,
                args=cfg.get("args", []),
                env=env_completo
            )

            read_stream, write_stream = await asyncio.wait_for(
                self.exit_stack.enter_async_context(stdio_client(params)),
                timeout=30
            )
            sesion = await self.exit_stack.enter_async_context(
                ClientSession(read_stream, write_stream)
            )
            await asyncio.wait_for(sesion.initialize(), timeout=20)
            self.sesiones[nombre_srv] = sesion

            respuesta_tools = await sesion.list_tools()
            for tool in respuesta_tools.tools:
                nombre_limpio = re.sub(r"[^a-zA-Z0-9_-]", "_", f"mcp__{nombre_srv}__{tool.name}")[:64]
                raw_schema = getattr(tool, "input_schema", None) or getattr(tool, "inputSchema", None)
                schema = dict(raw_schema) if raw_schema else {"type": "object", "properties": {}}
                schema.setdefault("type", "object")
                schema.setdefault("properties", {})

                self.mapa_rutas[nombre_limpio] = (nombre_srv, tool.name)
                self.herramientas_openai.append({
                    "type": "function",
                    "function": {
                        "name": nombre_limpio,
                        "description": f"[Plugin MCP {nombre_srv}] {tool.description or tool.name}",
                        "parameters": schema
                    }
                })
            print(f"🔌 [MCP]: Servidor '{nombre_srv}' conectado ({len(respuesta_tools.tools)} herramientas).")
        except Exception as e:
            print(f"⚠️ [MCP]: No se pudo iniciar '{nombre_srv}': {e}")

    async def _conectar_servidores(self, servidores):
        self.exit_stack = AsyncExitStack()
        tareas = [
            self._conectar_un_servidor(nombre_srv, cfg)
            for nombre_srv, cfg in servidores.items()
        ]
        await asyncio.gather(*tareas)

    def ejecutar_tool(self, nombre_openai, argumentos):
        if nombre_openai not in self.mapa_rutas or not self.loop:
            return f"Herramienta MCP '{nombre_openai}' no disponible."

        nombre_srv, nombre_real = self.mapa_rutas[nombre_openai]
        sesion = self.sesiones.get(nombre_srv)
        if not sesion:
            return f"La sesión MCP '{nombre_srv}' no está activa."

        async def _llamar():
            res = await asyncio.wait_for(sesion.call_tool(nombre_real, argumentos or {}), timeout=30)
            textos = []
            for item in getattr(res, "content", []):
                if hasattr(item, "text") and item.text:
                    textos.append(item.text)
                else:
                    textos.append(str(item))
            return "\n".join(textos).strip() or "Herramienta MCP ejecutada sin salida textual."

        try:
            futuro = asyncio.run_coroutine_threadsafe(_llamar(), self.loop)
            return futuro.result(timeout=35)[:8000]
        except Exception as e:
            return f"Error ejecutando plugin MCP '{nombre_real}': {e}"


gestor_mcp = GestorMCP()