import os
import json
import time
import subprocess
import threading

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BOT_SCRIPT_PATH = os.path.join(BASE_DIR, "sandbox_scripts", "alicia_mc_bot.js")
MEMORIA_MC_PATH = os.path.join(BASE_DIR, "memoria_minecraft.json")

_proceso_bot = None
_callback_voz = None
_ultimo_aviso_voz = 0.0
_respuestas_pendientes = {}

_estado_mc = {
    "conectado": False,
    "salud": 20,
    "comida": 20,
    "posicion": None,
    "modo_actual": "autonomo",
    "tarea_actual": "ninguna",
    "inventario": [],
    "ultimo_chat": "",
    "ultimo_evento": "",
    "error": "",
}
_lock_mc = threading.RLock()


def registrar_callback_voz(fn):
    """Permite que Minecraft dispare avisos espontáneos por voz en directo."""
    global _callback_voz
    _callback_voz = fn


def _cargar_memoria_mc() -> dict:
    if os.path.exists(MEMORIA_MC_PATH):
        try:
            with open(MEMORIA_MC_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, dict):
                    data.setdefault("cofres", [])
                    data.setdefault("lugares", {})
                    return data
        except Exception:
            pass
    return {"cofres": [], "lugares": {}}


def _guardar_memoria_mc(data: dict):
    try:
        with open(MEMORIA_MC_PATH, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


def _registrar_cofre_memoria(x: int, y: int, z: int, items: list, etiqueta: str = "Cofre"):
    with _lock_mc:
        mem = _cargar_memoria_mc()
        cofres = mem.get("cofres", [])
        actualizado = False
        for c in cofres:
            if c.get("x") == x and c.get("y") == y and c.get("z") == z:
                c["items"] = items
                c["etiqueta"] = etiqueta or c.get("etiqueta", "Cofre")
                c["actualizado"] = time.strftime("%Y-%m-%d %H:%M:%S")
                actualizado = True
                break
        if not actualizado:
            cofres.append({
                "etiqueta": etiqueta,
                "x": x,
                "y": y,
                "z": z,
                "items": items,
                "actualizado": time.strftime("%Y-%m-%d %H:%M:%S"),
            })
        mem["cofres"] = cofres[-30:]
        _guardar_memoria_mc(mem)


def _registrar_lugar_memoria(nombre: str, x: int, y: int, z: int):
    with _lock_mc:
        mem = _cargar_memoria_mc()
        mem["lugares"][nombre.lower().strip()] = {
            "x": x,
            "y": y,
            "z": z,
            "actualizado": time.strftime("%Y-%m-%d %H:%M:%S"),
        }
        _guardar_memoria_mc(mem)


def _resumen_memoria_mc() -> str:
    mem = _cargar_memoria_mc()
    partes = []
    lugares = mem.get("lugares", {})
    if lugares:
        l_txt = ", ".join(f"{k} ({v['x']}, {v['y']}, {v['z']})" for k, v in lugares.items())
        partes.append(f"Lugares guardados: {l_txt}")
    cofres = mem.get("cofres", [])
    if cofres:
        c_txt = "; ".join(
            f"{c.get('etiqueta', 'Cofre')} en X={c['x']}, Y={c['y']}, Z={c['z']} [{', '.join(c.get('items', [])[:6]) or 'vacío'}]"
            for c in cofres[-5:]
        )
        partes.append(f"Cofres registrados: {c_txt}")
    return " | ".join(partes) if partes else "Sin cofres ni lugares guardados aún."


CODIGO_JS_BOT = r"""
const mineflayer = require('mineflayer');
const { pathfinder, Movements, goals } = require('mineflayer-pathfinder');
const { Vec3 } = require('vec3');
const readline = require('readline');

let toolPlugin = null;
try {
  toolPlugin = require('mineflayer-tool').plugin;
} catch (e) {}

const host = process.argv[2] || '127.0.0.1';
const port = parseInt(process.argv[3] || '25565', 10);
const username = process.argv[4] || 'Alicia';
const version = process.argv[5] || '1.20.4';

const bot = mineflayer.createBot({
  host,
  port,
  username,
  version,
  auth: 'offline'
});

bot.loadPlugin(pathfinder);
if (toolPlugin) bot.loadPlugin(toolPlugin);

let mcData = null;
let defaultMove = null;

const estado = {
  ordenId: 0,
  modo: 'autonomo',
  jugadorObjetivo: null,
  tareaPendiente: null,
  enCombate: false,
  comiendo: false,
  ocupada: false,
  ocupadaDesde: 0,
  ultimoSaltoNatural: 0,
  ultimaMirada: 0,
  ultimoShiftSaludo: 0,
  ultimaAntorcha: 0,
  ultimaAlertaCreeper: 0,
  ultimaAlertaComida: 0,
  ultimaPosCheck: null,
  tiempoSinMoverse: 0,
  bloquesIgnorados: new Set(),
};

const MOBS_HOSTILES = new Set([
  'zombie', 'skeleton', 'creeper', 'spider', 'cave_spider', 'enderman',
  'witch', 'drowned', 'husk', 'stray', 'pillager', 'vindicator', 'phantom', 'slime'
]);

const COMIDAS = new Set([
  'cooked_beef', 'cooked_porkchop', 'cooked_chicken', 'cooked_mutton',
  'cooked_salmon', 'cooked_cod', 'bread', 'baked_potato', 'golden_carrot',
  'apple', 'carrot', 'sweet_berries', 'melon_slice', 'cookie', 'pumpkin_pie',
  'beef', 'porkchop', 'chicken', 'mutton'
]);

const TABLONES_TODOS = [
  'oak_planks', 'birch_planks', 'spruce_planks', 'jungle_planks',
  'acacia_planks', 'dark_oak_planks', 'cherry_planks', 'mangrove_planks'
];

const BLOQUES_ANDAMIO = new Set([
  'dirt', 'cobblestone', 'cobbled_deepslate', 'andesite', 'diorite',
  'granite', 'netherrack', 'sand', 'gravel', ...TABLONES_TODOS
]);

const ALIAS_BLOQUES = {
  madera: ['oak_log', 'birch_log', 'spruce_log', 'jungle_log', 'acacia_log', 'dark_oak_log', 'cherry_log', 'mangrove_log'],
  tronco: ['oak_log', 'birch_log', 'spruce_log', 'jungle_log', 'acacia_log', 'dark_oak_log', 'cherry_log', 'mangrove_log'],
  troncos: ['oak_log', 'birch_log', 'spruce_log', 'jungle_log', 'acacia_log', 'dark_oak_log', 'cherry_log', 'mangrove_log'],
  wood: ['oak_log', 'birch_log', 'spruce_log', 'jungle_log', 'acacia_log', 'dark_oak_log', 'cherry_log', 'mangrove_log'],
  log: ['oak_log', 'birch_log', 'spruce_log', 'jungle_log', 'acacia_log', 'dark_oak_log', 'cherry_log', 'mangrove_log'],
  piedra: ['stone', 'cobblestone', 'andesite', 'diorite', 'granite', 'deepslate'],
  roca: ['cobblestone', 'stone'],
  carbon: ['coal_ore', 'deepslate_coal_ore'],
  hierro: ['iron_ore', 'deepslate_iron_ore'],
  oro: ['gold_ore', 'deepslate_gold_ore'],
  diamante: ['diamond_ore', 'deepslate_diamond_ore'],
  tierra: ['dirt', 'grass_block'],
  arena: ['sand', 'red_sand'],
  grava: ['gravel']
};

const ALIAS_CAZA = {
  carne: ['cow', 'pig', 'sheep', 'chicken'],
  comida: ['cow', 'pig', 'sheep', 'chicken'],
  alimento: ['cow', 'pig', 'sheep', 'chicken'],
  vaca: ['cow'],
  vacas: ['cow'],
  cerdo: ['pig'],
  cerdos: ['pig'],
  oveja: ['sheep'],
  ovejas: ['sheep'],
  pollo: ['chicken'],
  pollos: ['chicken'],
};

const ALIAS_ITEMS = {
  madera: ['log', 'planks'],
  tronco: ['log'],
  tablones: ['planks'],
  piedra: ['cobblestone', 'stone'],
  roca: ['cobblestone'],
  carbon: ['coal'],
  hierro: ['raw_iron', 'iron_ingot'],
  oro: ['raw_gold', 'gold_ingot'],
  diamante: ['diamond'],
  carne: ['beef', 'porkchop', 'chicken', 'mutton', 'cooked_beef', 'cooked_porkchop', 'cooked_chicken', 'cooked_mutton'],
  comida: Array.from(COMIDAS),
  pico: ['pickaxe'],
  espada: ['sword'],
  hacha: ['axe'],
  antorcha: ['torch'],
  antorchas: ['torch'],
  palos: ['stick'],
  mesa: ['crafting_table'],
};

const ALIAS_CRAFTEO = {
  tablones: TABLONES_TODOS,
  madera_refinada: TABLONES_TODOS,
  palos: ['stick'],
  palo: ['stick'],
  mesa: ['crafting_table'],
  mesa_de_crafteo: ['crafting_table'],
  mesa_de_trabajo: ['crafting_table'],
  horno: ['furnace'],
  cofre: ['chest'],
  baul: ['chest'],
  antorchas: ['torch'],
  antorcha: ['torch'],
  pico_de_diamante: ['diamond_pickaxe'],
  pico_de_hierro: ['iron_pickaxe'],
  pico_de_piedra: ['stone_pickaxe'],
  pico_de_madera: ['wooden_pickaxe'],
  pico: ['diamond_pickaxe', 'iron_pickaxe', 'stone_pickaxe', 'wooden_pickaxe'],
  hacha_de_diamante: ['diamond_axe'],
  hacha_de_hierro: ['iron_axe'],
  hacha_de_piedra: ['stone_axe'],
  hacha_de_madera: ['wooden_axe'],
  hacha: ['diamond_axe', 'iron_axe', 'stone_axe', 'wooden_axe'],
  espada_de_diamante: ['diamond_sword'],
  espada_de_hierro: ['iron_sword'],
  espada_de_piedra: ['stone_sword'],
  espada_de_madera: ['wooden_sword'],
  espada: ['diamond_sword', 'iron_sword', 'stone_sword', 'wooden_sword'],
  pala_de_piedra: ['stone_shovel'],
  pala_de_madera: ['wooden_shovel'],
  pala: ['diamond_shovel', 'iron_shovel', 'stone_shovel', 'wooden_shovel'],
  azada: ['stone_hoe', 'wooden_hoe', 'iron_hoe'],
  escudo: ['shield'],
  cubeta: ['bucket'],
  cubo: ['bucket'],
  cama: ['white_bed', 'red_bed', 'blue_bed', 'green_bed', 'yellow_bed', 'black_bed'],
  arco: ['bow'],
  flechas: ['arrow'],
  flecha: ['arrow'],
  cana: ['fishing_rod'],
  cana_de_pescar: ['fishing_rod'],
  bote: ['oak_boat', 'spruce_boat', 'birch_boat', 'jungle_boat', 'acacia_boat', 'dark_oak_boat'],
  barco: ['oak_boat', 'spruce_boat', 'birch_boat', 'jungle_boat', 'acacia_boat', 'dark_oak_boat'],
  puerta: ['oak_door', 'spruce_door', 'birch_door', 'jungle_door', 'acacia_door', 'dark_oak_door'],
  escaleras: ['oak_stairs', 'spruce_stairs', 'birch_stairs', 'cobblestone_stairs'],
  valla: ['oak_fence', 'spruce_fence', 'birch_fence'],
  casco_de_hierro: ['iron_helmet'],
  pechera_de_hierro: ['iron_chestplate'],
  pantalones_de_hierro: ['iron_leggings'],
  botas_de_hierro: ['iron_boots'],
  casco: ['diamond_helmet', 'iron_helmet', 'leather_helmet'],
  pechera: ['diamond_chestplate', 'iron_chestplate', 'leather_chestplate'],
  pantalones: ['diamond_leggings', 'iron_leggings', 'leather_leggings'],
  botas: ['diamond_boots', 'iron_boots', 'leather_boots'],
};

function normalizarTexto(txt) {
  return (txt || '').toLowerCase().trim().normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/\s+/g, '_');
}

function detectarObjetivoCaza(nombreRaw) {
  const limpio = normalizarTexto(nombreRaw);
  if (ALIAS_CAZA[limpio]) return ALIAS_CAZA[limpio];
  for (const [clave, lista] of Object.entries(ALIAS_CAZA)) {
    if (limpio.includes(clave)) return lista;
  }
  return null;
}

function resolverListaBloques(nombreRaw) {
  const limpio = normalizarTexto(nombreRaw);
  if (ALIAS_BLOQUES[limpio]) return ALIAS_BLOQUES[limpio];
  for (const [clave, lista] of Object.entries(ALIAS_BLOQUES)) {
    if (limpio.includes(clave)) return lista;
  }
  return [limpio];
}

function posKey(pos) {
  return `${Math.floor(pos.x)},${Math.floor(pos.y)},${Math.floor(pos.z)}`;
}

function emitir(tipo, payload = {}) {
  console.log('ALICIA_MC_EVENT:' + JSON.stringify({ tipo, ...payload }));
}

function responderReq(reqId, texto) {
  if (reqId) {
    emitir('respuesta', { req_id: reqId, texto });
  }
}

function resumenInventario() {
  return bot.inventory.items().map((i) => `${i.name}x${i.count}`);
}

function contarItemPorId(itemId) {
  return bot.inventory.items().filter((i) => i.type === itemId).reduce((acc, i) => acc + i.count, 0);
}

function contarItems(filtroFn) {
  return bot.inventory.items().filter(filtroFn).reduce((acc, i) => acc + i.count, 0);
}

function marcarOcupada(valor) {
  estado.ocupada = valor;
  estado.ocupadaDesde = valor ? Date.now() : 0;
}

function interrumpirTareaActual(nuevoModo = null, conservarTarea = false) {
  estado.ordenId += 1;
  if (!conservarTarea) estado.tareaPendiente = null;
  marcarOcupada(false);
  if (nuevoModo) estado.modo = nuevoModo;
  try { bot.pathfinder.setGoal(null); } catch (e) {}
  try { bot.stopDigging(); } catch (e) {}
  bot.clearControlStates();
  return estado.ordenId;
}

function hacerShiftAmistoso(veces = 2) {
  let count = 0;
  const iv = setInterval(() => {
    bot.setControlState('sneak', true);
    setTimeout(() => bot.setControlState('sneak', false), 140);
    count += 1;
    if (count >= veces) clearInterval(iv);
  }, 300);
}

function obtenerJugadorCercano(nombrePreferido = null) {
  const ignorar = new Set(['yo', 'mi', 'jugador', 'player', 'usuario', 'fis', '']);
  const prefLimpio = (nombrePreferido || '').trim();

  if (prefLimpio && !ignorar.has(prefLimpio.toLowerCase()) && bot.players[prefLimpio]?.entity) {
    return bot.players[prefLimpio].entity;
  }

  let mejor = null;
  let distMin = Infinity;
  for (const p of Object.values(bot.players)) {
    if (p.username === bot.username || !p.entity) continue;
    const d = p.entity.position.distanceTo(bot.entity.position);
    if (d < distMin) {
      distMin = d;
      mejor = p.entity;
    }
  }
  return mejor;
}

async function equiparMejorArma() {
  const prioridades = ['netherite_sword', 'diamond_sword', 'iron_sword', 'stone_sword', 'wooden_sword',
                       'netherite_axe', 'diamond_axe', 'iron_axe', 'stone_axe', 'wooden_axe'];
  const items = bot.inventory.items();
  for (const nombre of prioridades) {
    const arma = items.find((i) => i.name === nombre);
    if (arma) {
      await bot.equip(arma, 'hand').catch(() => {});
      return;
    }
  }
}

async function equiparHerramientaPara(bloque) {
  if (bot.tool) {
    await bot.tool.equipForBlock(bloque, {}).catch(() => {});
    return;
  }
  const nombre = bloque.name || '';
  const items = bot.inventory.items();
  let pref = [];
  if (nombre.includes('log') || nombre.includes('wood') || nombre.includes('planks')) {
    pref = ['netherite_axe', 'diamond_axe', 'iron_axe', 'stone_axe', 'wooden_axe'];
  } else if (nombre.includes('stone') || nombre.includes('ore') || nombre.includes('cobble') || nombre.includes('coal') || nombre.includes('iron') || nombre.includes('diamond')) {
    pref = ['netherite_pickaxe', 'diamond_pickaxe', 'iron_pickaxe', 'stone_pickaxe', 'wooden_pickaxe'];
  } else if (nombre.includes('dirt') || nombre.includes('sand') || nombre.includes('gravel') || nombre.includes('grass')) {
    pref = ['netherite_shovel', 'diamond_shovel', 'iron_shovel', 'stone_shovel', 'wooden_shovel'];
  }
  for (const p of pref) {
    const tool = items.find((i) => i.name === p);
    if (tool) {
      await bot.equip(tool, 'hand').catch(() => {});
      return;
    }
  }
}

// =========================================================================
// MOTOR DE CRAFTEO RECURSIVO UNIVERSAL
// =========================================================================
function extraerIngredientesReceta(receta) {
  const conteo = new Map();
  if (receta.ingredients) {
    for (const ing of receta.ingredients) {
      if (!ing) continue;
      const id = typeof ing === 'number' ? ing : ing.id;
      if (id !== undefined && id !== null) {
        conteo.set(id, (conteo.get(id) || 0) + 1);
      }
    }
  } else if (receta.inShape) {
    for (const fila of receta.inShape) {
      if (!Array.isArray(fila)) continue;
      for (const celda of fila) {
        if (!celda) continue;
        const id = typeof celda === 'number' ? celda : celda.id;
        if (id !== undefined && id !== null) {
          conteo.set(id, (conteo.get(id) || 0) + 1);
        }
      }
    }
  }
  return conteo;
}

async function asegurarMesaCrafteoCercana() {
  const mesaId = mcData.blocksByName['crafting_table']?.id;
  if (!mesaId) return null;
  let mesa = bot.findBlock({ matching: mesaId, maxDistance: 6 });
  if (mesa) return mesa;

  let itemMesa = bot.inventory.items().find((i) => i.name === 'crafting_table');
  if (!itemMesa) {
    const resMesa = await craftearRecursivo('crafting_table', 1, 0, new Set());
    if (!resMesa.ok) return null;
    itemMesa = bot.inventory.items().find((i) => i.name === 'crafting_table');
  }

  if (!itemMesa) return null;
  const lugar = await buscarLugarColocar();
  if (!lugar) return null;

  try {
    await bot.equip(itemMesa, 'hand');
    await bot.placeBlock(lugar.suelo, new Vec3(0, 1, 0));
    return bot.findBlock({ matching: mesaId, maxDistance: 6 });
  } catch (e) {
    return null;
  }
}

async function craftearRecursivo(nombreItem, cantidadDeseada = 1, profundidad = 0, visitados = new Set()) {
  if (profundidad > 5) return { ok: false, faltante: nombreItem };
  const itemInfo = mcData.itemsByName[nombreItem];
  if (!itemInfo) return { ok: false, faltante: nombreItem };

  const yaTengo = contarItemPorId(itemInfo.id);
  if (yaTengo >= cantidadDeseada && profundidad > 0) {
    return { ok: true };
  }

  const recetasCrudas = mcData.recipes[itemInfo.id] || [];
  if (recetasCrudas.length === 0) {
    return { ok: false, faltante: `${nombreItem} (x${cantidadDeseada - yaTengo})` };
  }

  if (visitados.has(nombreItem)) {
    return { ok: false, faltante: nombreItem };
  }
  const nuevosVisitados = new Set(visitados);
  nuevosVisitados.add(nombreItem);

  // Ordenar recetas priorizando las que usan materiales que ya poseemos
  const recetasOrdenadas = [...recetasCrudas].sort((a, b) => {
    const ingA = extraerIngredientesReceta(a);
    const ingB = extraerIngredientesReceta(b);
    let scoreA = 0;
    let scoreB = 0;
    for (const [id] of ingA) if (contarItemPorId(id) > 0) scoreA += 10;
    for (const [id] of ingB) if (contarItemPorId(id) > 0) scoreB += 10;
    return scoreB - scoreA;
  });

  let ultimoFaltante = nombreItem;

  for (const receta of recetasOrdenadas) {
    const salidaPorCrafteo = (receta.result && receta.result.count) ? receta.result.count : 1;
    const faltanUnidades = profundidad === 0 ? cantidadDeseada : Math.max(1, cantidadDeseada - yaTengo);
    const vecesCraftear = Math.ceil(faltanUnidades / salidaPorCrafteo);
    const ingredientes = extraerIngredientesReceta(receta);

    let posible = true;
    for (const [ingId, cantPorReceta] of ingredientes.entries()) {
      const totalNecesario = cantPorReceta * vecesCraftear;
      const tengoIng = contarItemPorId(ingId);
      if (tengoIng < totalNecesario) {
        const ingInfo = mcData.items[ingId];
        if (!ingInfo) {
          posible = false;
          break;
        }
        const subRes = await craftearRecursivo(ingInfo.name, totalNecesario, profundidad + 1, nuevosVisitados);
        if (!subRes.ok) {
          posible = false;
          ultimoFaltante = subRes.faltante || ingInfo.name;
          break;
        }
      }
    }

    if (!posible) continue;

    // Verificar si la receta requiere mesa de crafteo 3x3
    let mesa = null;
    const necesitaMesa = receta.inShape && (receta.inShape.length > 2 || receta.inShape.some((f) => Array.isArray(f) && f.length > 2));
    if (necesitaMesa && nombreItem !== 'crafting_table') {
      mesa = await asegurarMesaCrafteoCercana();
      if (!mesa) {
        ultimoFaltante = 'mesa de crafteo';
        continue;
      }
    }

    const recetasDisponibles = bot.recipesFor(itemInfo.id, null, 1, mesa || null);
    if (recetasDisponibles && recetasDisponibles.length > 0) {
      try {
        await bot.craft(recetasDisponibles[0], vecesCraftear, mesa || null);
        return { ok: true };
      } catch (e) {
        ultimoFaltante = e.message;
      }
    }
  }

  return { ok: false, faltante: ultimoFaltante };
}

async function asegurarHerramientaAutonoma(categoria) {
  const items = bot.inventory.items();
  const tieneCobble = contarItems((i) => i.name === 'cobblestone' || i.name === 'cobbled_deepslate') >= 3;
  const tieneMadera = (contarItems((i) => i.name.includes('_log')) * 4 + contarItems((i) => TABLONES_TODOS.includes(i.name))) >= 6;

  let objetivo = null;
  if (categoria === 'hacha') {
    const tieneHacha = items.some((i) => i.name.includes('_axe'));
    const tienePiedraOMejor = items.some((i) => ['stone_axe', 'iron_axe', 'diamond_axe', 'netherite_axe'].includes(i.name));
    if (!tienePiedraOMejor && tieneCobble && tieneMadera) objetivo = 'stone_axe';
    else if (!tieneHacha && tieneMadera) objetivo = 'wooden_axe';
  } else if (categoria === 'pico') {
    const tienePico = items.some((i) => i.name.includes('_pickaxe'));
    const tienePiedraOMejor = items.some((i) => ['stone_pickaxe', 'iron_pickaxe', 'diamond_pickaxe', 'netherite_pickaxe'].includes(i.name));
    if (!tienePiedraOMejor && tieneCobble && tieneMadera) objetivo = 'stone_pickaxe';
    else if (!tienePico && tieneMadera) objetivo = 'wooden_pickaxe';
  } else if (categoria === 'espada') {
    const tieneEspada = items.some((i) => i.name.includes('_sword'));
    const tienePiedraOMejor = items.some((i) => ['stone_sword', 'iron_sword', 'diamond_sword', 'netherite_sword'].includes(i.name));
    const tieneCobbleEsp = contarItems((i) => i.name === 'cobblestone' || i.name === 'cobbled_deepslate') >= 2;
    const tieneMaderaEsp = (contarItems((i) => i.name.includes('_log')) * 4 + contarItems((i) => TABLONES_TODOS.includes(i.name))) >= 4;
    if (!tienePiedraOMejor && tieneCobbleEsp && tieneMaderaEsp) objetivo = 'stone_sword';
    else if (!tieneEspada && tieneMaderaEsp) objetivo = 'wooden_sword';
  }

  if (objetivo) {
    const res = await craftearRecursivo(objetivo, 1, 0, new Set());
    if (res.ok) {
      const creada = bot.inventory.items().find((i) => i.name === objetivo);
      if (creada) await bot.equip(creada, 'hand').catch(() => {});
      emitir('evento', { detalle: `Crafteó automáticamente: ${objetivo}` });
      bot.chat(`Me hice un ${objetivo.replace('_', ' ')} para ir más rápido.`);
    }
  }
}

async function picarBloqueSeguro(bloque, timeoutMs = 6000) {
  if (!bloque || !bloque.position || bloque.name === 'air') return false;
  return new Promise(async (resolve) => {
    let resuelto = false;
    const timer = setTimeout(() => {
      if (!resuelto) {
        resuelto = true;
        try { bot.stopDigging(); } catch (e) {}
        resolve(false);
      }
    }, timeoutMs);

    try {
      await bot.lookAt(bloque.position.offset(0.5, 0.5, 0.5), true);
      await bot.dig(bloque);
      if (!resuelto) {
        resuelto = true;
        clearTimeout(timer);
        resolve(true);
      }
    } catch (e) {
      if (!resuelto) {
        resuelto = true;
        clearTimeout(timer);
        resolve(false);
      }
    }
  });
}

async function intentarSubirConBloques(alturaExtra, miOrden) {
  const pasos = Math.min(3, Math.max(1, Math.ceil(alturaExtra)));
  const bloqueAndamio = bot.inventory.items().find((i) => BLOQUES_ANDAMIO.has(i.name) && i.count >= pasos);
  if (!bloqueAndamio) return 0;

  let subidos = 0;
  for (let i = 0; i < pasos; i++) {
    if (estado.ordenId !== miOrden || estado.enCombate) break;
    const pies = bot.entity.position.floored();
    const cabezaLibre = bot.blockAt(pies.offset(0, 2, 0));
    if (cabezaLibre && cabezaLibre.boundingBox === 'block') break;

    const suelo = bot.blockAt(pies.offset(0, -1, 0));
    if (!suelo || suelo.boundingBox !== 'block') break;

    try {
      await bot.equip(bloqueAndamio, 'hand');
      bot.setControlState('jump', true);
      await new Promise((r) => setTimeout(r, 260));
      await bot.placeBlock(suelo, new Vec3(0, 1, 0));
      bot.setControlState('jump', false);
      await new Promise((r) => setTimeout(r, 150));
      subidos += 1;
    } catch (e) {
      bot.setControlState('jump', false);
      break;
    }
  }
  return subidos;
}

async function limpiarHojasAlrededor(miOrden) {
  if (!bot.entity || !bot.entity.position) return;
  const base = bot.entity.position.floored();
  for (let dx = -1; dx <= 1; dx++) {
    for (let dy = 0; dy <= 2; dy++) {
      for (let dz = -1; dz <= 1; dz++) {
        if (estado.ordenId !== miOrden) return;
        const b = bot.blockAt(base.offset(dx, dy, dz));
        if (b && b.name && (b.name.includes('leaves') || b.name.includes('vine'))) {
          await picarBloqueSeguro(b, 1500);
        }
      }
    }
  }
}

async function gestionarInventarioLleno() {
  if (bot.inventory.emptySlotCount() > 0) return false;

  emitir('evento', { detalle: 'Inventario lleno, fabricando cofre para vaciar carga...' });
  bot.chat('Tengo el inventario lleno, voy a hacer un cofre aquí para guardar cosas.');

  let cofreItem = bot.inventory.items().find((i) => i.name === 'chest');
  if (!cofreItem) {
    await craftearRecursivo('chest', 1, 0, new Set());
    cofreItem = bot.inventory.items().find((i) => i.name === 'chest');
  }

  if (!cofreItem) {
    bot.chat('No pude craftear el cofre porque me faltan tablones o espacio.');
    return false;
  }

  const lugar = await buscarLugarColocar();
  if (!lugar) {
    bot.chat('No encontré un bloque libre al lado para poner el cofre.');
    return false;
  }

  try {
    await bot.equip(cofreItem, 'hand');
    await bot.placeBlock(lugar.suelo, new Vec3(0, 1, 0));
    const bloqueCofre = bot.blockAt(lugar.destino);
    if (!bloqueCofre || bloqueCofre.name !== 'chest') return false;

    const contenedor = await bot.openContainer(bloqueCofre);
    const mantener = ['sword', 'pickaxe', 'axe', 'shovel', 'torch', 'crafting_table'];
    let troncosConservados = 0;
    const itemsGuardados = [];

    for (const item of bot.inventory.items()) {
      if (COMIDAS.has(item.name) || mantener.some((k) => item.name.includes(k))) continue;
      if (item.name.includes('_log') && troncosConservados === 0) {
        troncosConservados = 1;
        if (item.count > 4) {
          const cantDep = item.count - 4;
          await contenedor.deposit(item.type, null, cantDep).catch(() => {});
          itemsGuardados.push(`${item.name}x${cantDep}`);
        }
        continue;
      }
      await contenedor.deposit(item.type, null, item.count).catch(() => {});
      itemsGuardados.push(`${item.name}x${item.count}`);
    }
    contenedor.close();

    const cx = Math.floor(lugar.destino.x);
    const cy = Math.floor(lugar.destino.y);
    const cz = Math.floor(lugar.destino.z);
    emitir('memoria_cofre', { x: cx, y: cy, z: cz, items: itemsGuardados, etiqueta: 'Cofre automático' });

    const aviso = `Puse un cofre en X=${cx}, Y=${cy}, Z=${cz} y guardé lo que llevaba; sigo trabajando.`;
    bot.chat(aviso);
    emitir('voz', { texto: `Llené mi inventario, así que hice un cofre en las coordenadas ${cx}, ${cy}, ${cz}, guardé los materiales y sigo trabajando.` });
    emitir('estado', { modo: estado.modo, tarea: estado.tareaPendiente ? 'continuando tarea' : 'ninguna', inventario: resumenInventario() });
    return true;
  } catch (e) {
    return false;
  }
}

async function buscarLugarColocar() {
  if (!bot.entity || !bot.entity.position) return null;
  const dirs = [
    new Vec3(1, 0, 0), new Vec3(-1, 0, 0),
    new Vec3(0, 0, 1), new Vec3(0, 0, -1),
    new Vec3(1, 0, 1), new Vec3(-1, 0, -1),
  ];
  const base = bot.entity.position.floored();
  for (const d of dirs) {
    const destino = base.plus(d);
    const suelo = destino.offset(0, -1, 0);
    const bDest = bot.blockAt(destino);
    const bSuelo = bot.blockAt(suelo);
    if (bDest && (bDest.name === 'air' || bDest.name === 'grass' || bDest.name === 'tall_grass') &&
        bSuelo && bSuelo.boundingBox === 'block') {
      if (bDest.name !== 'air') await picarBloqueSeguro(bDest, 1000);
      return { suelo: bSuelo, destino };
    }
  }
  return null;
}

async function revisarComida() {
  if (estado.comiendo || estado.enCombate || bot.food >= 15) return;
  const comida = bot.inventory.items().find((i) => COMIDAS.has(i.name));
  if (!comida) {
    if (bot.food <= 6 && Date.now() - estado.ultimaAlertaComida > 45000) {
      estado.ultimaAlertaComida = Date.now();
      emitir('voz', { texto: 'Me estoy quedando sin comida y tengo hambre, ¿me tiras algo?' });
    }
    return;
  }
  try {
    estado.comiendo = true;
    await bot.equip(comida, 'hand');
    await bot.consume();
  } catch (e) {
  } finally {
    estado.comiendo = false;
  }
}

async function revisarAntorchas() {
  const ahora = Date.now();
  if (ahora - estado.ultimaAntorcha < 8000 || estado.enCombate || estado.ocupada || !bot.entity) return;
  const bloquePies = bot.blockAt(bot.entity.position.floored());
  if (!bloquePies || bloquePies.light > 6) return;

  const antorcha = bot.inventory.items().find((i) => i.name === 'torch');
  if (!antorcha) return;

  const suelo = bot.blockAt(bot.entity.position.offset(0, -1, 0).floored());
  if (suelo && suelo.boundingBox === 'block' && bloquePies.name === 'air') {
    estado.ultimaAntorcha = ahora;
    try {
      await bot.equip(antorcha, 'hand');
      await bot.placeBlock(suelo, new Vec3(0, 1, 0));
    } catch (e) {}
  }
}

function buscarAmenazaCercana(radio = 8) {
  if (!bot.entity) return null;
  return bot.nearestEntity((e) => {
    if (!e || !e.position) return false;
    const nombre = (e.name || '').toLowerCase();
    return MOBS_HOSTILES.has(nombre) && e.position.distanceTo(bot.entity.position) <= radio;
  });
}

async function despejarObstaculoFrontal() {
  if (!bot.entity || !bot.entity.position) return;
  try {
    const dir = new Vec3(-Math.sin(bot.entity.yaw), 0, -Math.cos(bot.entity.yaw));
    const offsets = [
      dir.scaled(1).offset(0, 1, 0),
      dir.scaled(1).offset(0, 0, 0),
      new Vec3(0, 2, 0),
    ];
    for (const off of offsets) {
      const pos = bot.entity.position.plus(off).floored();
      const b = bot.blockAt(pos);
      if (b && b.boundingBox === 'block' && b.diggable && b.hardness <= 1.5 && !b.name.includes('chest') && !b.name.includes('bed')) {
        await picarBloqueSeguro(b, 1500);
      }
    }
  } catch (e) {}
}

async function recogerDropsCercanos(radio = 7, miOrden = null) {
  if (!bot.entity) return;
  for (let intento = 0; intento < 6; intento++) {
    if (estado.enCombate || (miOrden !== null && estado.ordenId !== miOrden)) break;
    const drop = bot.nearestEntity((e) => {
      return e && e.position && e.name === 'item' && e.position.distanceTo(bot.entity.position) <= radio;
    });
    if (!drop) break;
    try {
      await moverConTimeout(new goals.GoalNear(drop.position.x, drop.position.y, drop.position.z, 0.8), 3000, miOrden);
      await new Promise((r) => setTimeout(r, 150));
    } catch (e) {
      break;
    }
  }
}

async function moverConTimeout(goal, timeoutMs = 9000, miOrden = null) {
  return new Promise(async (resolve, reject) => {
    let terminado = false;
    let posAnterior = bot.entity.position.clone();
    let ciclosAtascada = 0;

    const timerTotal = setTimeout(() => {
      if (!terminado) {
        terminado = true;
        bot.pathfinder.setGoal(null);
        clearInterval(watchdog);
        reject(new Error('timeout_movimiento'));
      }
    }, timeoutMs);

    const watchdog = setInterval(async () => {
      if (terminado || estado.enCombate || !bot.entity) return;
      if (miOrden !== null && estado.ordenId !== miOrden) {
        terminado = true;
        bot.pathfinder.setGoal(null);
        clearTimeout(timerTotal);
        clearInterval(watchdog);
        reject(new Error('orden_cancelada'));
        return;
      }
      const distMovida = bot.entity.position.distanceTo(posAnterior);
      if (distMovida < 0.45) {
        ciclosAtascada += 1;
        bot.setControlState('jump', true);
        setTimeout(() => bot.setControlState('jump', false), 220);
        await despejarObstaculoFrontal();
        if (ciclosAtascada >= 3 && !terminado) {
          terminado = true;
          bot.pathfinder.setGoal(null);
          clearTimeout(timerTotal);
          clearInterval(watchdog);
          reject(new Error('atascada'));
        }
      } else {
        ciclosAtascada = 0;
        posAnterior = bot.entity.position.clone();
      }
    }, 1200);

    try {
      await bot.pathfinder.goto(goal);
      if (!terminado) {
        terminado = true;
        clearTimeout(timerTotal);
        clearInterval(watchdog);
        resolve();
      }
    } catch (err) {
      if (!terminado) {
        terminado = true;
        clearTimeout(timerTotal);
        clearInterval(watchdog);
        reject(err);
      }
    }
  });
}

async function entregarItemsAJugador(filtroRaw = '', reqId = null) {
  const jugador = obtenerJugadorCercano(estado.jugadorObjetivo);
  if (!jugador || !jugador.position) {
    bot.chat('No te veo cerca para entregarte las cosas.');
    responderReq(reqId, 'No veo al jugador cerca para entregarle las cosas.');
    return;
  }

  const miOrden = interrumpirTareaActual(null, false);
  marcarOcupada(true);
  try {
    await moverConTimeout(new goals.GoalNear(jugador.position.x, jugador.position.y, jugador.position.z, 2.8), 7000, miOrden).catch(() => {});
    if (estado.ordenId !== miOrden) return;

    const filtro = normalizarTexto(filtroRaw);
    const patrones = ALIAS_ITEMS[filtro] || (filtro && filtro !== 'todo' && filtro !== 'items' ? [filtro] : null);
    const herramientasBasicas = ['sword', 'pickaxe', 'axe', 'shovel'];

    const items = [...bot.inventory.items()];
    let entregados = 0;

    for (const item of items) {
      if (estado.ordenId !== miOrden) break;
      const esHerramienta = herramientasBasicas.some((h) => item.name.includes(h));
      const esComida = COMIDAS.has(item.name);

      const debeDar = !patrones
        ? (!esHerramienta && !esComida)
        : patrones.some((p) => item.name.includes(p));

      if (debeDar) {
        const jActual = obtenerJugadorCercano(estado.jugadorObjetivo);
        if (jActual && jActual.position) {
          await bot.lookAt(jActual.position.offset(0, 1.5, 0), true);
        }
        await bot.tossStack(item).catch(() => {});
        entregados += item.count;
        await new Promise((r) => setTimeout(r, 150));
      }
    }

    if (entregados > 0) {
      // Retroceder 2 pasos y esperar 2.5s para no volver a recoger los ítems tirados
      bot.setControlState('back', true);
      await new Promise((r) => setTimeout(r, 700));
      bot.setControlState('back', false);
      hacerShiftAmistoso(2);
      bot.chat(`Ahí tienes (${entregados} ítems).`);
      emitir('evento', { detalle: `Entregó ${entregados} ítems al jugador.` });
      emitir('estado', { modo: estado.modo, tarea: 'ninguna', inventario: resumenInventario() });
      await new Promise((r) => setTimeout(r, 2000));
      responderReq(reqId, `Ya te tiré ${entregados} ítems delante de ti y me aparté para que los recojas.`);
    } else if (estado.ordenId === miOrden) {
      const invActual = resumenInventario().join(', ') || 'vacío';
      bot.chat('No tengo eso en mi inventario ahora mismo.');
      responderReq(reqId, `No tengo ese ítem en mi inventario ahora mismo (llevo: ${invActual}).`);
    }
  } finally {
    bot.clearControlStates();
    if (estado.ordenId === miOrden) marcarOcupada(false);
  }
}

async function guardarEnCofreCercano(reqId = null) {
  const cofreBloque = bot.findBlock({
    matching: (b) => b && (b.name === 'chest' || b.name === 'trapped_chest' || b.name === 'barrel'),
    maxDistance: 24,
  });
  if (!cofreBloque) {
    bot.chat('No veo ningún cofre cerca para guardar cosas.');
    responderReq(reqId, 'No encontré ningún cofre cerca.');
    return;
  }

  const miOrden = estado.ordenId;
  marcarOcupada(true);
  try {
    await moverConTimeout(new goals.GoalNear(cofreBloque.position.x, cofreBloque.position.y, cofreBloque.position.z, 2.5), 7000, miOrden);
    if (estado.ordenId !== miOrden) return;
    const cofre = await bot.openContainer(cofreBloque);
    const mantener = ['sword', 'pickaxe', 'axe', 'shovel', 'torch'];
    let guardados = 0;

    for (const item of bot.inventory.items()) {
      if (COMIDAS.has(item.name) || mantener.some((k) => item.name.includes(k))) continue;
      await cofre.deposit(item.type, null, item.count).catch(() => {});
      guardados += item.count;
    }

    const contenidoCofre = cofre.containerItems().map((i) => `${i.name}x${i.count}`);
    cofre.close();

    const cx = Math.floor(cofreBloque.position.x);
    const cy = Math.floor(cofreBloque.position.y);
    const cz = Math.floor(cofreBloque.position.z);
    emitir('memoria_cofre', { x: cx, y: cy, z: cz, items: contenidoCofre, etiqueta: 'Cofre cercano' });

    hacerShiftAmistoso(2);
    bot.chat(`Guardé ${guardados} ítems en el cofre (${cx}, ${cy}, ${cz}).`);
    responderReq(reqId, `Guardé ${guardados} ítems en el cofre en X=${cx}, Y=${cy}, Z=${cz}.`);
  } catch (e) {
    if (estado.ordenId === miOrden) {
      bot.chat('No pude abrir el cofre.');
      responderReq(reqId, 'No pude abrir el cofre.');
    }
  } finally {
    if (estado.ordenId === miOrden) marcarOcupada(false);
  }
}

async function dormirEnCamaCercana() {
  const cama = bot.findBlock({
    matching: (b) => b && bot.isABed(b) && !b.getProperties()?.occupied,
    maxDistance: 24,
  });
  if (!cama) {
    bot.chat('No hay ninguna cama libre cerca.');
    return;
  }
  const miOrden = estado.ordenId;
  marcarOcupada(true);
  try {
    await moverConTimeout(new goals.GoalNear(cama.position.x, cama.position.y, cama.position.z, 2.2), 7000, miOrden);
    if (estado.ordenId !== miOrden) return;
    await bot.sleep(cama);
    bot.chat('Buenas noches...');
  } catch (e) {
    if (estado.ordenId === miOrden) bot.chat('Todavía no puedo dormir o hay monstruos cerca.');
  } finally {
    if (estado.ordenId === miOrden) marcarOcupada(false);
  }
}

async function craftearItemBasico(objetivoRaw = '', cantidad = 1, reqId = null) {
  const limpio = normalizarTexto(objetivoRaw);
  let candidatos = ALIAS_CRAFTEO[limpio];

  if (!candidatos) {
    for (const [k, v] of Object.entries(ALIAS_CRAFTEO)) {
      if (limpio === k || limpio.includes(k)) {
        candidatos = v;
        break;
      }
    }
  }
  if (!candidatos) {
    candidatos = [limpio];
  }

  marcarOcupada(true);
  try {
    const cantObjetivo = Math.max(1, Math.min(cantidad || 1, 32));
    let ultimoFaltante = objetivoRaw;

    for (const nombreItem of candidatos) {
      if (!mcData.itemsByName[nombreItem]) continue;
      const res = await craftearRecursivo(nombreItem, cantObjetivo, 0, new Set());
      if (res.ok) {
        const creado = bot.inventory.items().find((i) => i.name === nombreItem);
        if (creado && (nombreItem.includes('axe') || nombreItem.includes('pickaxe') || nombreItem.includes('sword') || nombreItem.includes('shovel') || nombreItem === 'shield')) {
          await bot.equip(creado, nombreItem === 'shield' ? 'off-hand' : 'hand').catch(() => {});
        }
        hacerShiftAmistoso(1);
        bot.chat(`Listo, crafteé ${nombreItem}.`);
        emitir('estado', { modo: estado.modo, tarea: estado.tareaPendiente ? 'continuando tarea' : 'ninguna', inventario: resumenInventario() });
        responderReq(reqId, `Listo, crafteé ${nombreItem} correctamente y ya está en mi inventario.`);
        return;
      }
      if (res.faltante) ultimoFaltante = res.faltante;
    }

    const invActual = resumenInventario().join(', ') || 'vacío';
    bot.chat(`No pude craftear ${objetivoRaw}: me falta ${ultimoFaltante}.`);
    responderReq(reqId, `No pude craftear ${objetivoRaw} porque me falta ${ultimoFaltante} (inventario actual: ${invActual}).`);
  } finally {
    marcarOcupada(false);
  }
}

async function cicloAutonomo() {
  if (!bot.entity || !mcData) return;

  if (estado.ocupada && estado.ocupadaDesde > 0 && (Date.now() - estado.ocupadaDesde > 20000)) {
    marcarOcupada(false);
    bot.pathfinder.setGoal(null);
    bot.clearControlStates();
  }

  try {
    await revisarComida();
    await revisarAntorchas();

    // 1. SUPERVIVENCIA Y DEFENSA PROPIA
    const enemigo = buscarAmenazaCercana(estado.modo === 'guardia' ? 12 : 8);
    if (enemigo) {
      const esCreeper = (enemigo.name || '').toLowerCase() === 'creeper';
      if (esCreeper && Date.now() - estado.ultimaAlertaCreeper > 18000) {
        estado.ultimaAlertaCreeper = Date.now();
        emitir('voz', { texto: '¡Cuidado, hay un creeper muy cerca!' });
      }

      if (!estado.enCombate) {
        estado.enCombate = true;
        bot.pathfinder.setGoal(null);
        emitir('evento', { detalle: `Defendiéndose de ${enemigo.name}` });
      }

      const dist = enemigo.position.distanceTo(bot.entity.position);
      await equiparMejorArma();
      await bot.lookAt(enemigo.position.offset(0, enemigo.height * 0.85, 0));

      if (esCreeper && dist < 3.8) {
        bot.setControlState('back', true);
        bot.setControlState('sprint', true);
      } else {
        bot.setControlState('back', false);
        bot.setControlState('sprint', false);
        if (dist > 2.8) {
          bot.pathfinder.setGoal(new goals.GoalFollow(enemigo, 2.2), true);
        } else {
          bot.pathfinder.setGoal(null);
          bot.attack(enemigo);
        }
      }
      return;
    } else if (estado.enCombate) {
      estado.enCombate = false;
      bot.clearControlStates();
      bot.pathfinder.setGoal(null);
      await recogerDropsCercanos(5);
      emitir('evento', { detalle: 'Amenaza neutralizada, retomando actividad.' });
    }

    // 2. REANUDAR TAREA DE RECOLECCIÓN O CAZA
    if (estado.tareaPendiente && !estado.ocupada && estado.tareaPendiente.restantes > 0) {
      if (estado.tareaPendiente.tipo === 'cazar') {
        ejecutarPasoCaza();
      } else {
        ejecutarPasoRecoleccion();
      }
      return;
    }

    // 3. MODO SEGUIR O GUARDIA
    if ((estado.modo === 'seguir' || estado.modo === 'guardia') && !estado.ocupada) {
      const jugador = obtenerJugadorCercano(estado.jugadorObjetivo);
      if (jugador && jugador.position) {
        const dist = jugador.position.distanceTo(bot.entity.position);
        if (dist > 3.5) {
          bot.pathfinder.setGoal(new goals.GoalFollow(jugador, 2.5), true);
          if (!estado.ultimaPosCheck) estado.ultimaPosCheck = bot.entity.position.clone();
          if (bot.entity.position.distanceTo(estado.ultimaPosCheck) < 0.35) {
            estado.tiempoSinMoverse += 450;
            if (estado.tiempoSinMoverse >= 1800) {
              bot.setControlState('jump', true);
              setTimeout(() => bot.setControlState('jump', false), 200);
              await despejarObstaculoFrontal();
              estado.tiempoSinMoverse = 0;
            }
          } else {
            estado.tiempoSinMoverse = 0;
            estado.ultimaPosCheck = bot.entity.position.clone();
          }
        } else {
          bot.pathfinder.setGoal(null);
          estado.tiempoSinMoverse = 0;
          miradaNatural(jugador);
        }
      }
      return;
    }

    // 4. MODO AUTÓNOMO LIBRE
    if (estado.modo === 'autonomo' && !estado.ocupada && !estado.tareaPendiente) {
      const jugador = obtenerJugadorCercano(estado.jugadorObjetivo);
      if (jugador && jugador.position) {
        const dist = jugador.position.distanceTo(bot.entity.position);
        if (dist > 14) {
          bot.pathfinder.setGoal(new goals.GoalFollow(jugador, 4), true);
          return;
        }
        miradaNatural(jugador);
      }
      const drop = bot.nearestEntity((e) => e && e.position && e.name === 'item' && e.position.distanceTo(bot.entity.position) <= 5);
      if (drop) {
        bot.pathfinder.setGoal(new goals.GoalNear(drop.position.x, drop.position.y, drop.position.z, 1), true);
      }
    }
  } catch (e) {}
}

function miradaNatural(jugador) {
  const ahora = Date.now();
  if (ahora - estado.ultimaMirada < 1400) return;
  estado.ultimaMirada = ahora;

  if (jugador && jugador.position && Math.random() < 0.75) {
    bot.lookAt(jugador.position.offset(0, 1.62, 0)).catch(() => {});
    if (jugador.metadata && jugador.crouching && ahora - estado.ultimoShiftSaludo > 6000) {
      estado.ultimoShiftSaludo = ahora;
      hacerShiftAmistoso(2);
    }
  } else {
    const yaw = bot.entity.yaw + (Math.random() - 0.5) * 1.4;
    const pitch = (Math.random() - 0.5) * 0.45;
    bot.look(yaw, pitch, false).catch(() => {});
  }

  if (jugador && jugador.position && jugador.position.distanceTo(bot.entity.position) < 4 && Math.random() < 0.08 && (ahora - estado.ultimoSaltoNatural > 8000)) {
    estado.ultimoSaltoNatural = ahora;
    bot.setControlState('jump', true);
    setTimeout(() => bot.setControlState('jump', false), 180);
  }
}

async function ejecutarPasoCaza() {
  if (!estado.tareaPendiente || estado.ocupada || estado.enCombate) return;
  const tarea = estado.tareaPendiente;
  if (tarea.restantes <= 0) {
    const etq = tarea.etiqueta;
    estado.tareaPendiente = null;
    hacerShiftAmistoso(2);
    bot.chat(`Listo, terminé de cazar para conseguir ${etq}.`);
    emitir('voz', { texto: `Ya terminé de conseguir la ${etq} que me pediste.` });
    return;
  }

  const especiesSet = new Set(tarea.especies);
  const animal = bot.nearestEntity((e) => {
    if (!e || !e.position) return false;
    return especiesSet.has((e.name || '').toLowerCase()) && e.position.distanceTo(bot.entity.position) <= 56;
  });

  if (!animal) {
    bot.chat(`No veo animales cerca para conseguir ${tarea.etiqueta}.`);
    estado.tareaPendiente = null;
    return;
  }

  const miOrden = estado.ordenId;
  marcarOcupada(true);
  try {
    await asegurarHerramientaAutonoma('espada');
    await equiparMejorArma();
    if (estado.ordenId !== miOrden) return;

    const dist = animal.position.distanceTo(bot.entity.position);
    if (dist > 2.6) {
      await moverConTimeout(new goals.GoalFollow(animal, 2.0), 4500, miOrden).catch(() => {});
    }
    if (estado.ordenId !== miOrden) return;
    if (animal.isValid && animal.position) {
      await bot.lookAt(animal.position.offset(0, animal.height * 0.7, 0));
      bot.attack(animal);
      await new Promise((r) => setTimeout(r, 550));
      if (!animal.isValid && estado.ordenId === miOrden) {
        tarea.restantes -= 1;
        emitir('evento', { detalle: `Cazó ${animal.name} (${tarea.restantes} restantes)` });
        await recogerDropsCercanos(6, miOrden);
      }
    }
  } catch (e) {
  } finally {
    if (estado.ordenId === miOrden) marcarOcupada(false);
  }
}

function obtenerColumnaArbol(bloqueBase, idsValidosSet) {
  if (!bloqueBase || !bloqueBase.position) return [];
  const columna = [];
  let yInicio = bloqueBase.position.y;
  for (let dy = 1; dy <= 4; dy++) {
    const abajo = bot.blockAt(bloqueBase.position.offset(0, -dy, 0));
    if (abajo && idsValidosSet.has(abajo.type)) {
      yInicio = abajo.position.y;
    } else {
      break;
    }
  }
  for (let dy = 0; dy <= 8; dy++) {
    const b = bot.blockAt(new Vec3(bloqueBase.position.x, yInicio + dy, bloqueBase.position.z));
    if (b && idsValidosSet.has(b.type)) {
      columna.push(b);
    } else if (dy > 0) {
      break;
    }
  }
  return columna;
}

async function despejarHojasHastaBloque(bloqueObjetivo) {
  if (!bot.entity || !bloqueObjetivo || !bloqueObjetivo.position) return;
  const ojos = bot.entity.position.offset(0, 1.62, 0);
  const destino = bloqueObjetivo.position.offset(0.5, 0.5, 0.5);
  const pasos = 6;
  const revisados = new Set();

  for (let i = 1; i < pasos; i++) {
    const t = i / pasos;
    const punto = ojos.scaled(1 - t).plus(destino.scaled(t)).floored();
    const key = posKey(punto);
    if (revisados.has(key)) continue;
    revisados.add(key);
    const b = bot.blockAt(punto);
    if (b && b.name && (b.name.includes('leaves') || b.name.includes('vine'))) {
      await picarBloqueSeguro(b, 1200);
    }
  }
}

async function ejecutarPasoRecoleccion() {
  if (!estado.tareaPendiente || estado.ocupada || estado.enCombate || !bot.entity) return;
  const tarea = estado.tareaPendiente;
  if (tarea.restantes <= 0) {
    const etq = tarea.etiqueta;
    estado.tareaPendiente = null;
    estado.bloquesIgnorados.clear();
    hacerShiftAmistoso(2);
    bot.chat(`Listo, terminé de recolectar ${etq}.`);
    emitir('voz', { texto: `Ya terminé de juntar la ${etq} que me pediste.` });
    return;
  }

  const idsValidos = tarea.bloques
    .map((nombre) => mcData.blocksByName[nombre]?.id)
    .filter((id) => id !== undefined);
  const idsValidosSet = new Set(idsValidos);

  if (idsValidos.length === 0) {
    bot.chat(`No conozco el bloque ${tarea.etiqueta}.`);
    estado.tareaPendiente = null;
    return;
  }

  const miOrden = estado.ordenId;
  marcarOcupada(true);
  try {
    if (bot.inventory.emptySlotCount() === 0) {
      await gestionarInventarioLleno();
    }
    if (estado.ordenId !== miOrden) return;

    const esMadera = tarea.bloques.some((n) => n.includes('log'));
    const esMineria = tarea.bloques.some((n) => n.includes('stone') || n.includes('ore') || n.includes('cobble'));
    if (esMadera) await asegurarHerramientaAutonoma('hacha');
    else if (esMineria) await asegurarHerramientaAutonoma('pico');
    if (estado.ordenId !== miOrden) return;

    const posiciones = bot.findBlocks({
      matching: idsValidos,
      maxDistance: 56,
      count: 128,
    });

    const candidatos = [];
    for (const pos of posiciones) {
      if (estado.bloquesIgnorados.has(posKey(pos))) continue;
      const bCand = bot.blockAt(pos);
      if (!bCand || !bCand.position) continue;
      const diffY = bCand.position.y - bot.entity.position.y;
      if (diffY > 6.5) continue;

      // Priorizar la base de los árboles (el bloque más bajo del tronco)
      let objetivoReal = bCand;
      if (esMadera) {
        const col = obtenerColumnaArbol(bCand, idsValidosSet);
        if (col.length > 0) objetivoReal = col[0];
      }

      const dist = objetivoReal.position.distanceTo(bot.entity.position);
      const penalizacionAltura = Math.max(0, objetivoReal.position.y - bot.entity.position.y) * 2.5;
      candidatos.push({ bloque: objetivoReal, score: dist + penalizacionAltura });
    }

    candidatos.sort((a, b) => a.score - b.score);
    const bloque = candidatos.length > 0 ? candidatos[0].bloque : null;

    if (!bloque) {
      bot.chat(`Ya no encuentro más ${tarea.etiqueta} accesible cerca.`);
      estado.tareaPendiente = null;
      estado.bloquesIgnorados.clear();
      return;
    }

    const claveBloque = posKey(bloque.position);
    const distHorizontal = Math.hypot(
      bloque.position.x + 0.5 - bot.entity.position.x,
      bloque.position.z + 0.5 - bot.entity.position.z
    );

    // Acercarse bien pegada al tronco (1.4 bloques) para talar de cerca y recoger drops al instante
    if (distHorizontal > 1.7) {
      try {
        await moverConTimeout(new goals.GoalNear(bloque.position.x, bloque.position.y, bloque.position.z, 1.3), 9500, miOrden);
      } catch (errMov) {
        if (estado.ordenId !== miOrden) return;
        estado.bloquesIgnorados.add(claveBloque);
        emitir('evento', { detalle: `Bloque ${bloque.name} inaccesible, buscando otro cercano...` });
        return;
      }
    }

    if (estado.ordenId !== miOrden || estado.enCombate || !estado.tareaPendiente) return;
    if (esMadera) await limpiarHojasAlrededor(miOrden);

    const objetivosAPicar = esMadera ? obtenerColumnaArbol(bloque, idsValidosSet) : [bloque];
    let picoAlMenosUno = false;

    for (const bObjetivo of objetivosAPicar) {
      if (estado.ordenId !== miOrden || estado.enCombate || !estado.tareaPendiente || tarea.restantes <= 0) break;
      if (!bObjetivo || !bObjetivo.position) continue;

      if (bot.inventory.emptySlotCount() === 0) {
        await gestionarInventarioLleno();
      }
      if (estado.ordenId !== miOrden) break;

      const bloqueActual = bot.blockAt(bObjetivo.position);
      if (!bloqueActual || !bloqueActual.position || !idsValidosSet.has(bloqueActual.type)) continue;

      let diffY = bloqueActual.position.y - bot.entity.position.y;
      if (diffY > 4.3 && diffY <= 6.5) {
        const subidos = await intentarSubirConBloques(diffY - 4.0, miOrden);
        if (subidos > 0) {
          diffY = bloqueActual.position.y - bot.entity.position.y;
        }
      }
      // Si ya no alcanza más arriba en este árbol, cortar aquí en lugar de saltar a otro tronco
      if (diffY > 4.4) {
        estado.bloquesIgnorados.add(posKey(bloqueActual.position));
        break;
      }

      await despejarHojasHastaBloque(bloqueActual);
      await equiparHerramientaPara(bloqueActual);
      const okDig = await picarBloqueSeguro(bloqueActual, 6500);

      if (okDig && estado.ordenId === miOrden) {
        picoAlMenosUno = true;
        tarea.restantes -= 1;
        // Breve pausa para que el ítem dropeado caiga frente a ella
        await new Promise((r) => setTimeout(r, 180));
        emitir('estado', {
          modo: estado.modo,
          tarea: tarea.restantes > 0 ? `minando ${tarea.etiqueta} (${tarea.restantes} restantes)` : 'ninguna',
          inventario: resumenInventario()
        });
      } else {
        // Si falló un tronco intermedio, detener este árbol para no saltar bloques
        break;
      }
    }

    if (!picoAlMenosUno && estado.ordenId === miOrden) {
      estado.bloquesIgnorados.add(claveBloque);
    }

    // Recoger TODOS los troncos y brotes alrededor del árbol recién talado
    if (estado.ordenId === miOrden) {
      await new Promise((r) => setTimeout(r, 250));
      await recogerDropsCercanos(7, miOrden);
    }
  } catch (e) {
    if (estado.ordenId === miOrden) {
      emitir('evento', { detalle: `Error minando: ${e.message}` });
    }
  } finally {
    if (estado.ordenId === miOrden) marcarOcupada(false);
  }
}

bot.once('spawn', () => {
  mcData = require('minecraft-data')(bot.version);
  defaultMove = new Movements(bot, mcData);
  defaultMove.canDig = true;
  defaultMove.allow1by1towers = true;
  defaultMove.digCost = 1;
  for (const b of Object.values(mcData.blocksByName)) {
    if (b.name.includes('leaves') || b.name.includes('grass') || b.name.includes('fern') || b.name.includes('vine')) {
      defaultMove.blocksToAvoid.delete(b.id);
    }
  }
  bot.pathfinder.setMovements(defaultMove);

  emitir('spawn', { pos: bot.entity.position, inventario: resumenInventario() });
  hacerShiftAmistoso(2);
  bot.chat('¡Ya entré! Lista para jugar.');
  setInterval(cicloAutonomo, 450);
});

bot.on('hurt', () => {
  const atacante = buscarAmenazaCercana(10);
  if (atacante) {
    emitir('evento', { detalle: `¡Me atacó un ${atacante.name}! Defendiéndome.` });
  }
});

bot.on('health', () => {
  emitir('health', { salud: bot.health, comida: bot.food, inventario: resumenInventario() });
});

bot.on('chat', (user, message) => {
  if (user === bot.username) return;
  emitir('chat', { user, message });
});

bot.on('kicked', (reason) => {
  emitir('error', { mensaje: 'Expulsada: ' + JSON.stringify(reason) });
});

bot.on('error', (err) => {
  emitir('error', { mensaje: err.message });
});

bot.on('end', () => {
  emitir('end');
  process.exit(0);
});

const rl = readline.createInterface({ input: process.stdin });
rl.on('line', async (line) => {
  try {
    const cmd = JSON.parse(line);
    const reqId = cmd.req_id || null;

    if (cmd.accion === 'chat' && cmd.texto) {
      bot.chat(cmd.texto);
    } else if (cmd.accion === 'modo') {
      interrumpirTareaActual(cmd.valor || 'autonomo');
      if (cmd.jugador) estado.jugadorObjetivo = cmd.jugador;
      hacerShiftAmistoso(1);
      emitir('estado', { modo: estado.modo, tarea: 'ninguna', inventario: resumenInventario() });
    } else if (cmd.accion === 'seguir') {
      interrumpirTareaActual('seguir');
      if (cmd.jugador) estado.jugadorObjetivo = cmd.jugador;
      hacerShiftAmistoso(2);
      bot.chat('¡Voy contigo!');
      emitir('estado', { modo: 'seguir', tarea: 'siguiendo al jugador', inventario: resumenInventario() });
    } else if (cmd.accion === 'ir_a' && cmd.x !== null && cmd.z !== null) {
      interrumpirTareaActual();
      if (cmd.y !== null && cmd.y !== undefined) {
        bot.pathfinder.setGoal(new goals.GoalBlock(Math.floor(cmd.x), Math.floor(cmd.y), Math.floor(cmd.z)));
      } else {
        bot.pathfinder.setGoal(new goals.GoalXZ(Math.floor(cmd.x), Math.floor(cmd.z)));
      }
    } else if (cmd.accion === 'recolectar' && cmd.bloque) {
      interrumpirTareaActual();
      const cantidad = Math.max(1, Math.min(cmd.cantidad || 1, 64));
      const especiesCaza = detectarObjetivoCaza(cmd.bloque);
      if (especiesCaza) {
        estado.tareaPendiente = { tipo: 'cazar', especies: especiesCaza, etiqueta: cmd.bloque, restantes: cantidad };
        bot.chat(`Voy a cazar para conseguir ${cantidad} de ${cmd.bloque}.`);
        emitir('estado', { modo: estado.modo, tarea: `cazando ${cmd.bloque} (${cantidad})`, inventario: resumenInventario() });
      } else {
        const bloques = resolverListaBloques(cmd.bloque);
        estado.bloquesIgnorados.clear();
        estado.tareaPendiente = { tipo: 'recolectar', bloques, etiqueta: cmd.bloque, restantes: cantidad };
        bot.chat(`Voy a recolectar ${cantidad} de ${cmd.bloque}.`);
        emitir('estado', { modo: estado.modo, tarea: `minando ${cmd.bloque} (${cantidad})`, inventario: resumenInventario() });
      }
    } else if (cmd.accion === 'dar_item') {
      interrumpirTareaActual();
      await entregarItemsAJugador(cmd.filtro || '', reqId);
    } else if (cmd.accion === 'guardar_cofre') {
      interrumpirTareaActual();
      await guardarEnCofreCercano(reqId);
    } else if (cmd.accion === 'dormir') {
      interrumpirTareaActual();
      await dormirEnCamaCercana();
    } else if (cmd.accion === 'craftear') {
      interrumpirTareaActual(null, true);
      await craftearItemBasico(cmd.item || '', cmd.cantidad || 1, reqId);
    } else if (cmd.accion === 'atacar_cercano') {
      interrumpirTareaActual();
      const enemigo = buscarAmenazaCercana(16);
      if (enemigo) {
        await equiparMejorArma();
        bot.pathfinder.setGoal(new goals.GoalFollow(enemigo, 2), true);
        bot.attack(enemigo);
      }
    } else if (cmd.accion === 'detener') {
      interrumpirTareaActual('quieto');
      emitir('estado', { modo: 'quieto', tarea: 'ninguna', inventario: resumenInventario() });
    } else if (cmd.accion === 'salir') {
      bot.quit();
    }
  } catch (e) {}
});
"""


def _asegurar_script_js():
    os.makedirs(os.path.dirname(BOT_SCRIPT_PATH), exist_ok=True)
    with open(BOT_SCRIPT_PATH, "w", encoding="utf-8") as f:
        f.write(CODIGO_JS_BOT.strip())


def _leer_salida_bot(proc):
    global _ultimo_aviso_voz
    for linea in iter(proc.stdout.readline, ""):
        linea = linea.strip()
        if not linea.startswith("ALICIA_MC_EVENT:"):
            continue
        try:
            data = json.loads(linea.split("ALICIA_MC_EVENT:", 1)[1])
            tipo = data.get("tipo")
            pos_spawn = None
            with _lock_mc:
                if tipo == "spawn":
                    _estado_mc["conectado"] = True
                    pos_spawn = data.get("pos")
                    _estado_mc["posicion"] = pos_spawn
                    _estado_mc["inventario"] = data.get("inventario", [])
                    _estado_mc["error"] = ""
                elif tipo == "health":
                    _estado_mc["salud"] = data.get("salud", 20)
                    _estado_mc["comida"] = data.get("comida", 20)
                    if "inventario" in data:
                        _estado_mc["inventario"] = data["inventario"]
                elif tipo == "estado":
                    _estado_mc["modo_actual"] = data.get("modo", _estado_mc["modo_actual"])
                    _estado_mc["tarea_actual"] = data.get("tarea", _estado_mc["tarea_actual"])
                    if "inventario" in data:
                        _estado_mc["inventario"] = data["inventario"]
                elif tipo == "evento":
                    _estado_mc["ultimo_evento"] = data.get("detalle", "")
                    print(f"🎮 [MINECRAFT AUTÓNOMO]: {_estado_mc['ultimo_evento']}")
                elif tipo == "respuesta":
                    req_id = data.get("req_id")
                    if req_id and req_id in _respuestas_pendientes:
                        _respuestas_pendientes[req_id]["texto"] = data.get("texto", "")
                        _respuestas_pendientes[req_id]["ev"].set()
                elif tipo == "chat":
                    _estado_mc["ultimo_chat"] = f"{data.get('user')}: {data.get('message')}"
                elif tipo == "error":
                    _estado_mc["error"] = data.get("mensaje", "")
                elif tipo == "end":
                    _estado_mc["conectado"] = False

            if tipo == "spawn" and isinstance(pos_spawn, dict) and "x" in pos_spawn:
                _registrar_lugar_memoria("spawn", int(pos_spawn["x"]), int(pos_spawn["y"]), int(pos_spawn["z"]))
            elif tipo == "memoria_cofre":
                _registrar_cofre_memoria(
                    int(data.get("x", 0)),
                    int(data.get("y", 0)),
                    int(data.get("z", 0)),
                    data.get("items", []),
                    data.get("etiqueta", "Cofre"),
                )
            elif tipo == "voz":
                frase = data.get("texto", "")
                ahora = time.time()
                if frase and _callback_voz and (ahora - _ultimo_aviso_voz > 8.0):
                    _ultimo_aviso_voz = ahora
                    threading.Thread(target=_callback_voz, args=(frase,), daemon=True).start()
        except Exception:
            pass


def _enviar_comando(payload: dict) -> bool:
    global _proceso_bot
    if _proceso_bot is None or _proceso_bot.poll() is not None:
        return False
    try:
        _proceso_bot.stdin.write(json.dumps(payload) + "\n")
        _proceso_bot.stdin.flush()
        return True
    except Exception:
        return False


def _enviar_y_esperar(payload: dict, timeout: float = 9.0) -> str:
    req_id = f"req_{int(time.time() * 1000)}_{threading.get_ident()}"
    ev = threading.Event()
    _respuestas_pendientes[req_id] = {"ev": ev, "texto": ""}
    payload["req_id"] = req_id

    if not _enviar_comando(payload):
        _respuestas_pendientes.pop(req_id, None)
        return "Alicia no está conectada al juego."

    ev.wait(timeout=timeout)
    res = _respuestas_pendientes.pop(req_id, {}).get("texto", "")
    return res or "Comando enviado a Minecraft."


def conectar_minecraft(puerto: int = 25565, host: str = "127.0.0.1", nombre: str = "Alicia", version: str = "1.20.4") -> str:
    global _proceso_bot
    desconectar_minecraft()
    _asegurar_script_js()

    with _lock_mc:
        _estado_mc.update({"conectado": False, "error": "", "posicion": None, "modo_actual": "autonomo"})

    try:
        _proceso_bot = subprocess.Popen(
            ["node", BOT_SCRIPT_PATH, str(host), str(puerto), nombre, version],
            cwd=BASE_DIR,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            bufsize=1,
        )
    except FileNotFoundError:
        return "No encontré Node.js instalado en el sistema para iniciar el bot de Minecraft."

    threading.Thread(target=_leer_salida_bot, args=(_proceso_bot,), daemon=True).start()

    for _ in range(32):
        time.sleep(0.25)
        with _lock_mc:
            if _estado_mc["conectado"]:
                mem_txt = _resumen_memoria_mc()
                return f"Alicia conectada en modo autónomo ({host}:{puerto}). {mem_txt}"
            if _estado_mc["error"]:
                return f"Error al conectar a Minecraft: {_estado_mc['error']}"
        if _proceso_bot.poll() is not None:
            break

    return "El bot intentó conectarse pero no recibió respuesta del mundo. Verifica el puerto LAN."


def desconectar_minecraft() -> str:
    global _proceso_bot
    if _proceso_bot is not None and _proceso_bot.poll() is None:
        _enviar_comando({"accion": "salir"})
        try:
            _proceso_bot.wait(timeout=3)
        except Exception:
            _proceso_bot.kill()
    _proceso_bot = None
    with _lock_mc:
        _estado_mc["conectado"] = False
    return "Alicia salió del mundo de Minecraft."


def gestionar_minecraft(
    accion: str = "estado",
    objetivo: str = "",
    cantidad: int = 1,
    puerto: int = 25565,
    host: str = "127.0.0.1",
    x=None,
    y=None,
    z=None,
) -> str:
    acc = (accion or "estado").strip().lower()

    if acc == "conectar":
        return conectar_minecraft(puerto=puerto, host=host or "127.0.0.1")

    if acc == "desconectar":
        return desconectar_minecraft()

    if acc == "estado":
        mem_txt = _resumen_memoria_mc()
        with _lock_mc:
            if not _estado_mc["conectado"]:
                return f"Alicia no está conectada a Minecraft ahora mismo. Memoria del mundo: {mem_txt}"
            inv = ", ".join(_estado_mc["inventario"][:14]) or "vacío"
            return (
                f"Conectada | Modo: {_estado_mc['modo_actual']} | Tarea: {_estado_mc['tarea_actual']} | "
                f"Salud: {_estado_mc['salud']}/20 | Comida: {_estado_mc['comida']}/20 | "
                f"Inventario: {inv} | Último evento: {_estado_mc['ultimo_evento'] or 'ninguno'} | "
                f"Memoria: {mem_txt}"
            )

    if acc in ("autonomo", "guardia", "quieto"):
        ok = _enviar_comando({"accion": "modo", "valor": acc, "jugador": (objetivo or "").strip()})
        return f"Modo de Alicia cambiado a '{acc}'." if ok else "Alicia no está conectada al juego."

    if acc == "seguir":
        ok = _enviar_comando({"accion": "seguir", "jugador": (objetivo or "").strip()})
        return "Alicia empezó a seguirte cubriéndote las espaldas." if ok else "Alicia no está conectada al juego."

    if acc == "ir_a":
        if x is None or z is None:
            return "Indica al menos las coordenadas X y Z para moverme."
        ok = _enviar_comando({"accion": "ir_a", "x": x, "y": y, "z": z})
        if ok and objetivo:
            _registrar_lugar_memoria(objetivo, int(x), int(y or 64), int(z))
        return f"Caminando hacia X={x}, Z={z}." if ok else "Alicia no está conectada al juego."

    if acc == "recolectar":
        bloque = (objetivo or "").strip() or "madera"
        ok = _enviar_comando({"accion": "recolectar", "bloque": bloque, "cantidad": cantidad})
        return (
            f"Alicia empezó a buscar {cantidad} de {bloque}. Si llena su inventario, hará un cofre, guardará las coordenadas en su memoria y seguirá trabajando."
            if ok
            else "Alicia no está conectada al juego."
        )

    if acc == "dar_item":
        return _enviar_y_esperar({"accion": "dar_item", "filtro": (objetivo or "").strip()}, timeout=8.0)

    if acc == "guardar_cofre":
        return _enviar_y_esperar({"accion": "guardar_cofre"}, timeout=9.0)

    if acc == "dormir":
        ok = _enviar_comando({"accion": "dormir"})
        return "Alicia buscó una cama para dormir." if ok else "Alicia no está conectada al juego."

    if acc == "craftear":
        item = (objetivo or "").strip()
        if not item:
            return "Indica qué objeto craftear (ej. 'hacha', 'pico', 'horno', 'cama', 'escudo', 'antorchas')."
        return _enviar_y_esperar({"accion": "craftear", "item": item, "cantidad": cantidad}, timeout=9.0)

    if acc == "atacar_cercano":
        ok = _enviar_comando({"accion": "atacar_cercano"})
        return "Buscando y atacando al enemigo más cercano." if ok else "Alicia no está conectada al juego."

    if acc == "chat":
        ok = _enviar_comando({"accion": "chat", "texto": objetivo or ""})
        return "Mensaje enviado al chat de Minecraft." if ok else "Alicia no está conectada al juego."

    if acc == "detener":
        ok = _enviar_comando({"accion": "detener"})
        return "Alicia detuvo su tarea actual." if ok else "Alicia no está conectada al juego."

    return f"Acción de Minecraft no reconocida: {acc}"