#!/usr/bin/env python3
"""Read existing Firefox JSON from stdin; emit an additive candidate to stdout."""
import copy
import json
import sys

EXCEPTIONS = [
    "https://ironthumbs.com/*",
    "https://gartic.tv/*",
    "https://garticphone.com/*",
    "https://poyo.tv/*",
    "https://partyjam.tv/*",
    "https://joto.games/*",
    "https://playingcards.io/*",
    "https://codenames.game/*",
    "https://roomfulgames.com/*",
    "https://party.joto.games/*"
]

def extend(original):
    result = copy.deepcopy(original)
    filt = result["policies"]["WebsiteFilter"]
    if "<all_urls>" not in filt["Block"]:
        raise ValueError("Não foi encontrado o bloqueio global esperado.")
    current = filt.setdefault("Exceptions", [])
    if not isinstance(current, list) or not all(isinstance(item, str) for item in current):
        raise ValueError("Lista de exceções inválida.")
    for item in EXCEPTIONS:
        if item not in current:
            current.append(item)
    return result

if __name__ == "__main__":
    try:
        candidate = extend(json.load(sys.stdin))
        print(json.dumps(candidate, ensure_ascii=False, indent=2))
    except (ValueError, KeyError, TypeError) as exc:
        sys.exit(f"Política não modificada: {exc}")
