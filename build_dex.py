#!/usr/bin/env python3
"""
build_dex.py — Champions HUD, datos completos

Descarga los datos de Pokemon Showdown y arma un dex.json compacto con TODO lo
que la app necesita: stats base, tipos, habilidades, movimientos completos y
—lo mas importante— los learnsets, para que cada Pokemon solo ofrezca los
movimientos que de verdad puede aprender.

Que especies entran: las que existen en Champions. Eso no hay que adivinarlo —
sprite_index.json ya lo dice, porque se genero desde la categoria de sprites del
propio juego. Corre build_sprite_index.py primero.

Uso:
    pip install requests
    python build_sprite_index.py      # si todavia no lo corriste
    python build_dex.py
    cp dex.json ChampionsHUD/app/src/main/assets/

Salida tipica: ~400 KB. Datos de Pokemon Showdown (smogon), uso no comercial.
"""

import json
import re
from datetime import datetime, timezone
import sys
from pathlib import Path

import requests

BASE = "https://play.pokemonshowdown.com/data"
UA = {"User-Agent": "ChampionsHUD/0.4 (proyecto personal no comercial)"}

SPRITE_INDEX = Path("sprite_index.json")
OUT = Path("dex.json")
INSTALADO = Path(__file__).parent / "app/src/main/assets/dex.json"

# Categorias que el HUD entiende. El resto de los movimientos de estado entran
# igual, pero sin efecto modelado en el calculo.
TARGET_MAP = {
    "normal": 0, "any": 0, "adjacentFoe": 0, "randomNormal": 0,
    "allAdjacentFoes": 1, "allAdjacent": 2,
    "self": 3, "allySide": 3, "allyTeam": 3, "adjacentAlly": 3,
    "adjacentAllyOrSelf": 3, "all": 3, "foeSide": 1, "scripted": 0,
}


def get(name):
    print(f"  bajando {name} ...", end=" ", flush=True)
    r = requests.get(f"{BASE}/{name}", headers=UA, timeout=90)
    r.raise_for_status()
    print(f"{len(r.content)//1024} KB")
    return r.json()


# Cambios propios de Champions (potencia, precisión, PP, learnsets, legalidad).
# pokedex.json/moves.json/learnsets.json son los de Escarlata/Púrpura: sin esta
# capa el HUD ofrecía 11.348 pares especie-movimiento que en Champions no existen.
TABLA_CHAMPIONS = "teambuilder-tables.js"


def parse_teambuilder(js):
    """`exports.X = JSON.parse('...')` -> dict, deshaciendo el escape del literal JS."""
    ini = js.index("JSON.parse('") + len("JSON.parse('")
    fin = js.index("')", ini)
    return json.loads(re.sub(r"\\(.)", r"\1", js[ini:fin]))


def get_champions():
    print(f"  bajando {TABLA_CHAMPIONS} ...", end=" ", flush=True)
    r = requests.get(f"{BASE}/{TABLA_CHAMPIONS}", headers=UA, timeout=90)
    r.raise_for_status()
    r.encoding = "utf-8"
    tabla = parse_teambuilder(r.text)
    ch = tabla.get("champions")
    if not ch or not ch.get("learnsets") or not ch.get("overrideMoveData"):
        # Seguir con los datos genéricos sería volver al bug en silencio.
        print("FALLÓ")
        print("Showdown ya no publica la tabla «champions» con el formato esperado.",
              file=sys.stderr)
        sys.exit(1)
    print(f"{len(ch['learnsets'])} learnsets, {len(ch['overrideMoveData'])} movimientos ajustados")
    return ch


def pp_champions(m):
    """PP que muestra el juego: tope 20 de base y (pp/5+1)*4 (Wish 5 -> 8)."""
    pp = min(m.get("pp", 0), 20)
    return pp if m.get("noPPBoosts") else int((pp / 5 + 1) * 4)


def con_cambios(base, cambios):
    return {k: {**v, **cambios.get(k, {})} for k, v in base.items()}


def learnset_de(key, p, learnsets):
    """Champions define el learnset en la forma base o en la propia forma."""
    # changesFrom/battleOnly: la mega de Floette sale de Floette-Eternal, no de Floette.
    for k in (key, slug(p.get("changesFrom") or ""), slug(p.get("battleOnly") or "")
              if isinstance(p.get("battleOnly"), str) else "", slug(p.get("baseSpecies") or "")):
        if k and k in learnsets:
            return set(learnsets[k])
    return set()


def parse_items(js):
    """items.js: {slug: {name, megaStone?}}. Solo hacen falta esos dos campos."""
    # Cada entrada arranca con `slug:{name:"..."`; su cuerpo llega hasta la siguiente.
    ini = list(re.finditer(r'[{,]"?([a-z0-9]+)"?:\{(?:\w+:-?[\d.]+,)*"?name"?:"([^"]+)"', js))
    out = {}
    for i, m in enumerate(ini):
        cuerpo = js[m.end():ini[i + 1].start() if i + 1 < len(ini) else len(js)]
        st = re.search(r'megaStone"?:\{([^}]*)\}', cuerpo)
        out[m.group(1)] = {"name": m.group(2),
                           "mega": re.findall(r'"?([^",:]+)"?:"([^"]+)"', st.group(1)) if st else []}
    return out


def asignar_claves(species, pokedex, megas, pools, previas):
    """Clave numérica de cada especie, la que el HUD guarda en equipos y combates.

    La base usa su número de Pokédex. Una forma que se ELIGE al armar el equipo
    (Rotom-Wash, Ninetales-Alola) lleva `pick` y 900000+num*10+n. Las de combate
    (Aegislash-Blade), las megas y las cosméticas van a 98xxxx: nadie las guarda.
    `previas` es el dex instalado: una clave ya publicada no cambia nunca, o los
    equipos guardados pasarían a apuntar a otra forma.
    """
    son_mega = {m["mega"] for m in megas}
    base_de, usadas = {}, set(previas.values())
    resto = 980000
    for key, sp in species.items():
        num = sp["num"]
        if num not in base_de:
            base_de[num] = key
            sp["key"] = num
            continue
        b = base_de[num]
        firma = lambda k: (species[k]["s"], species[k]["t"], species[k]["a"], pools[k])
        if (key in son_mega or "Mega" in (pokedex[key].get("forme") or "")
                or pokedex[key].get("battleOnly") or firma(key) == firma(b)):
            resto += 1
            sp["key"] = resto
            continue
        if key in previas:
            sp["key"] = previas[key]
        else:
            libres = [900000 + num * 10 + i for i in range(1, 10)
                      if 900000 + num * 10 + i not in usadas]
            sp["key"] = libres[0]
            usadas.add(libres[0])
        sp["pick"] = 1


def claves_previas():
    """Claves de formas elegibles que ya se publicaron."""
    if not INSTALADO.exists():
        return {}
    viejo = json.loads(INSTALADO.read_text(encoding="utf-8"))
    return {k: s["key"] for k, s in viejo.get("species", {}).items() if s.get("pick")}


def slug(s):
    """'Charizard-Mega-Y' -> 'charizardmegay' (formato interno de Showdown)."""
    return re.sub(r"[^a-z0-9]", "", str(s).lower())


def champions_dex_numbers():
    """Numeros de la Pokedex presentes en Champions, segun los sprites."""
    if not SPRITE_INDEX.exists():
        print("Falta sprite_index.json. Corre build_sprite_index.py primero.",
              file=sys.stderr)
        sys.exit(1)
    data = json.loads(SPRITE_INDEX.read_text(encoding="utf-8"))
    return {s["dex"] for s in data.get("sprites", [])}


def main():
    dex_nums = champions_dex_numbers()
    print(f"Champions tiene {len(dex_nums)} especies segun los sprites.\n")

    print("Datos de Pokemon Showdown:")
    pokedex = get("pokedex.json")
    moves = get("moves.json")
    champ = get_champions()
    print("  bajando items.js ...", flush=True)
    r = requests.get(f"{BASE}/items.js", headers=UA, timeout=90)
    r.raise_for_status()
    r.encoding = "utf-8"
    items = parse_items(r.text)
    pokedex = con_cambios(pokedex, champ.get("overrideSpeciesData", {}))
    moves = con_cambios(moves, champ["overrideMoveData"])
    learnsets = champ["learnsets"]

    # ── especies ──
    species = {}
    keep_slugs = {}
    for key, p in pokedex.items():
        num = p.get("num", 0)
        if num not in dex_nums or num <= 0:
            continue
        if p.get("isNonstandard"):      # Gigamax, disfraces, formas no legales
            continue
        bs = p.get("baseStats", {})
        species[key] = {
            "n": p.get("name", key),
            "num": num,
            "s": [bs.get("hp", 1), bs.get("atk", 1), bs.get("def", 1),
                  bs.get("spa", 1), bs.get("spd", 1), bs.get("spe", 1)],
            "t": p.get("types", []),
            "a": sorted(set(p.get("abilities", {}).values())),
            "w": p.get("weightkg", 0),
        }
        if p.get("baseSpecies"):
            species[key]["base"] = slug(p["baseSpecies"])
        keep_slugs[key] = True
    print(f"\nEspecies: {len(species)}")

    # ── movimientos: solo los que alguna de esas especies puede aprender ──
    pools = {key: learnset_de(key, pokedex[key], learnsets) for key in species}
    sin = [k for k, v in pools.items() if not v]
    if sin:
        print(f"  ATENCION: {len(sin)} especies sin learnset: {', '.join(sin[:8])}")
    used = set().union(*pools.values())

    mv = {}
    for key, m in moves.items():
        if key not in used:
            continue
        cat = {"Physical": "F", "Special": "S", "Status": "E"}.get(m.get("category"), "E")
        acc = m.get("accuracy", True)
        mv[key] = {
            "n": m.get("name", key),
            "p": m.get("basePower", 0),
            "t": (m.get("type") or "Normal")[:3].upper(),
            "c": cat,
            "r": TARGET_MAP.get(m.get("target", "normal"), 0),
            "pr": m.get("priority", 0),
            "ac": 100 if acc is True else int(acc or 100),
            "d": (m.get("shortDesc") or m.get("desc") or "")[:110],
            "pp": pp_champions(m),
        }
    print(f"Movimientos: {len(mv)}")

    # ── learnsets, ya resueltos con la herencia de formas ──
    ls = {key: sorted(pools[key] & set(mv)) for key in species}
    total = sum(len(v) for v in ls.values())
    print(f"Learnsets: {total} pares especie-movimiento "
          f"(promedio {total//max(1,len(ls))} por especie)")

    # tipos de 3 letras, como los usa el HUD
    TY3 = {"NOR": "Normal", "FIR": "Fire", "WAT": "Water", "ELE": "Electric",
           "GRA": "Grass", "ICE": "Ice", "FIG": "Fighting", "POI": "Poison",
           "GRO": "Ground", "FLY": "Flying", "PSY": "Psychic", "BUG": "Bug",
           "ROC": "Rock", "GHO": "Ghost", "DRA": "Dragon", "DAR": "Dark",
           "STE": "Steel", "FAI": "Fairy"}
    inv = {v.upper()[:3]: k for k, v in TY3.items()}
    for s in species.values():
        s["t"] = [inv.get(t.upper()[:3], "NOR") for t in s["t"]]
    for m in mv.values():
        m["t"] = inv.get(m["t"], "NOR")

    # ── objetos y megapiedras legales ──
    # Van en el dex para que una temporada nueva no exija tocar hud.html: el
    # HUD, build_meta.py y validate_data.py completan sus tablas desde acá.
    legales = [k for k in champ["items"] if isinstance(k, str) and k in items]
    faltan = [k for k in champ["items"] if isinstance(k, str) and k not in items]
    if faltan:
        print(f"  ATENCION: objetos sin nombre en items.js: {', '.join(faltan)}")
    megas, objetos = [], []
    for k in legales:
        if not items[k]["mega"]:
            objetos.append(items[k]["name"])
            continue
        for base, mega in items[k]["mega"]:   # Meowstic: una por forma
            if slug(base) in species and slug(mega) in species:
                megas.append({"stone": items[k]["name"], "base": slug(base), "mega": slug(mega)})
            else:
                print(f"  ATENCION: {items[k]['name']} apunta a {base}/{mega}, que no está en el dex")
    print(f"Objetos: {len(objetos)} + {len(megas)} megapiedras")

    asignar_claves(species, pokedex, megas, pools, claves_previas())
    print(f"Formas elegibles: {sum(1 for s in species.values() if s.get('pick'))}")

    # `v` es la versión del FORMATO (contrato aditivo, docs/architecture.md
    # §10.2). `updated`/`generatedAt` fechan el CONTENIDO — sin eso, la
    # publicación por internet no tiene con qué comparar y la app terminaría
    # bajando el archivo entero cada vez (ver build_data_manifest.py).
    out = {"v": 1, "source": "pokemon-showdown",
           "updated": datetime.now(timezone.utc).date().isoformat(),
           "generatedAt": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
           "mod": "champions",
           "species": species, "moves": mv, "learnsets": ls,
           "items": sorted(objetos), "megas": megas}
    OUT.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")),
                   encoding="utf-8")
    kb = OUT.stat().st_size // 1024
    print(f"\nListo: {OUT} ({kb} KB)")
    print("Copialo a ChampionsHUD/app/src/main/assets/ y recompila.")


if __name__ == "__main__":
    main()
