"""Persistencia de mazos en disco (JSON).

Decisión de diseño: se guarda el `CardData` completo de cada carta, no
solo su `scryfall_id`. Así, cargar un mazo guardado funciona sin conexión
a internet. El precio es que los datos pueden quedar desactualizados si
Scryfall cambia el oracle text de una carta (raro, pero pasa con erratas);
si en el futuro se quiere refrescar, basta con re-pedir cada carta por id
al `ScryfallClient` y reconstruir el `Deck`.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from mtg_deckbuilder.deck import CardData, Color, Commander, Deck, DeckEntry

DECKS_DIR = Path(__file__).resolve().parent.parent.parent / "decks"


def _card_to_dict(card: CardData) -> dict[str, Any]:
    return {
        "scryfall_id": card.scryfall_id,
        "name": card.name,
        "mana_cost": card.mana_cost,
        "cmc": card.cmc,
        "type_line": card.type_line,
        "colors": sorted(c.value for c in card.colors),
        "color_identity": sorted(c.value for c in card.color_identity),
        "oracle_text": card.oracle_text,
        "is_basic_land": card.is_basic_land,
        "image_url": card.image_url,
    }


def _card_from_dict(data: dict[str, Any]) -> CardData:
    return CardData(
        scryfall_id=data["scryfall_id"],
        name=data["name"],
        mana_cost=data["mana_cost"],
        cmc=data["cmc"],
        type_line=data["type_line"],
        colors=frozenset(Color(c) for c in data["colors"]),
        color_identity=frozenset(Color(c) for c in data["color_identity"]),
        oracle_text=data.get("oracle_text", ""),
        is_basic_land=data.get("is_basic_land", False),
        # Mazos guardados antes de añadir este campo no lo tendrán: se
        # recurre a "" en lugar de fallar al cargar mazos antiguos.
        image_url=data.get("image_url", ""),
    )


def deck_to_dict(deck: Deck) -> dict[str, Any]:
    return {
        "name": deck.name,
        "commander": {
            "primary": _card_to_dict(deck.commander.primary),
            "secondary": (
                _card_to_dict(deck.commander.secondary)
                if deck.commander.secondary
                else None
            ),
        },
        "entries": [
            {"card": _card_to_dict(entry.card), "quantity": entry.quantity}
            for entry in deck.entries.values()
        ],
    }


def deck_from_dict(data: dict[str, Any]) -> Deck:
    primary = _card_from_dict(data["commander"]["primary"])
    secondary_data = data["commander"].get("secondary")
    secondary = _card_from_dict(secondary_data) if secondary_data else None
    commander = Commander(primary=primary, secondary=secondary)

    deck = Deck(name=data["name"], commander=commander)
    for entry_data in data["entries"]:
        card = _card_from_dict(entry_data["card"])
        deck.entries[card.scryfall_id] = DeckEntry(
            card=card, quantity=entry_data["quantity"]
        )
    return deck


def _slug(name: str) -> str:
    safe = "".join(c if c.isalnum() or c in (" ", "-", "_") else "" for c in name)
    return safe.strip().replace(" ", "_").lower()


def deck_path(deck_name: str, decks_dir: Path = DECKS_DIR) -> Path:
    return decks_dir / f"{_slug(deck_name)}.json"


def save_deck(deck: Deck, decks_dir: Path = DECKS_DIR) -> Path:
    decks_dir.mkdir(parents=True, exist_ok=True)
    path = deck_path(deck.name, decks_dir)
    path.write_text(
        json.dumps(deck_to_dict(deck), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return path


def load_deck(deck_name: str, decks_dir: Path = DECKS_DIR) -> Deck:
    path = deck_path(deck_name, decks_dir)
    if not path.exists():
        raise FileNotFoundError(f"No existe ningún mazo guardado como '{deck_name}'")
    data = json.loads(path.read_text(encoding="utf-8"))
    return deck_from_dict(data)


def list_saved_decks(decks_dir: Path = DECKS_DIR) -> list[str]:
    """Devuelve los nombres reales de los mazos (no el slug del archivo),
    leyendo el campo `name` de cada JSON guardado."""
    if not decks_dir.exists():
        return []
    names = []
    for path in sorted(decks_dir.glob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            names.append(data.get("name", path.stem))
        except (json.JSONDecodeError, OSError):
            continue
    return names
