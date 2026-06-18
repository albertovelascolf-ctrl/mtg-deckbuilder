"""Modelo de dominio: cartas, mazos y comandantes (incluyendo Partners/Backgrounds).

Este módulo no depende de Scryfall ni de ninguna fuente de datos externa:
trabaja exclusivamente sobre la estructura `CardData`, que se construye
a partir de la respuesta de la API en `scryfall_client.py`.
"""

from dataclasses import dataclass, field
from enum import Enum
from typing import Optional


class Color(str, Enum):
    WHITE = "W"
    BLUE = "U"
    BLACK = "B"
    RED = "R"
    GREEN = "G"
    COLORLESS = "C"


@dataclass(frozen=True)
class CardData:
    """Datos normalizados de una carta. Inmutable."""

    scryfall_id: str
    name: str
    mana_cost: str
    cmc: float
    type_line: str
    colors: frozenset[Color]
    color_identity: frozenset[Color]
    oracle_text: str = ""
    is_basic_land: bool = False
    image_url: str = ""

    @property
    def is_land(self) -> bool:
        return "Land" in self.type_line

    @property
    def is_legendary(self) -> bool:
        return "Legendary" in self.type_line

    @property
    def can_be_commander(self) -> bool:
        """Legendary creature, o cualquier carta cuyo oracle text lo declare
        explícitamente (p.ej. ciertos Planeswalkers con
        'can be your commander')."""
        if self.is_legendary and "Creature" in self.type_line:
            return True
        return "can be your commander" in self.oracle_text.lower()

    @property
    def has_partner(self) -> bool:
        text = self.oracle_text.lower()
        return (
            "partner with" in text
            or text.strip().startswith("partner")
            or "\npartner" in text
        )

    @property
    def partner_with_name(self) -> Optional[str]:
        """Si tiene 'Partner with <Nombre>', devuelve ese nombre en minúsculas
        (partner restringido, ej. Will // Rowan, Wilhelt no genérico)."""
        marker = "partner with "
        text = self.oracle_text.lower()
        if marker not in text:
            return None
        idx = text.index(marker) + len(marker)
        candidates = [text.find(c, idx) for c in ("\n", ".")]
        candidates = [c for c in candidates if c != -1]
        end = min(candidates) if candidates else len(text)
        return text[idx:end].strip()

    @property
    def has_choose_a_background(self) -> bool:
        return "choose a background" in self.oracle_text.lower()


@dataclass
class DeckEntry:
    """Una carta dentro del mazo (fuera del slot de comandante), con su cantidad."""

    card: CardData
    quantity: int = 1


@dataclass
class Commander:
    """Slot de mando: una carta, o dos en caso de Partner / Background."""

    primary: CardData
    secondary: Optional[CardData] = None

    def __post_init__(self) -> None:
        if not self.primary.can_be_commander:
            raise ValueError(f"{self.primary.name} no puede ser Commander")
        if self.secondary is not None:
            self._validate_pairing()

    def _validate_pairing(self) -> None:
        p, s = self.primary, self.secondary
        assert s is not None

        # Caso 1: Background — primary elige un Background como secondary
        if p.has_choose_a_background:
            if "Background" not in s.type_line:
                raise ValueError(
                    f"{s.name} no es un Background válido para {p.name}"
                )
            return

        # Caso 2: Background como secondary pero primary no lo soporta
        if "Background" in s.type_line:
            raise ValueError(f"{p.name} no tiene 'Choose a Background'")

        # Caso 3: Partner (genérico o restringido con 'Partner with X')
        if p.has_partner and s.has_partner:
            if p.partner_with_name and p.partner_with_name != s.name.lower():
                raise ValueError(
                    f"{p.name} solo puede emparejarse con {p.partner_with_name}"
                )
            if s.partner_with_name and s.partner_with_name != p.name.lower():
                raise ValueError(
                    f"{s.name} solo puede emparejarse con {s.partner_with_name}"
                )
            return

        raise ValueError(
            f"{p.name} y {s.name} no pueden combinarse como comandantes"
        )

    @property
    def color_identity(self) -> frozenset[Color]:
        identity = set(self.primary.color_identity)
        if self.secondary:
            identity |= self.secondary.color_identity
        return frozenset(identity)

    @property
    def cards(self) -> list[CardData]:
        return [self.primary] + ([self.secondary] if self.secondary else [])

    @property
    def display_name(self) -> str:
        if self.secondary:
            return f"{self.primary.name} // {self.secondary.name}"
        return self.primary.name


@dataclass
class Deck:
    """Mazo de Commander: comandante(s) + 99 (o 98) cartas restantes."""

    name: str
    commander: Commander
    entries: dict[str, DeckEntry] = field(default_factory=dict)

    MAX_SIZE: int = 100

    def add_card(self, card: CardData, quantity: int = 1) -> None:
        if card.scryfall_id in self.entries:
            self.entries[card.scryfall_id].quantity += quantity
        else:
            self.entries[card.scryfall_id] = DeckEntry(card=card, quantity=quantity)

    def remove_card(self, scryfall_id: str, quantity: int = 1) -> None:
        if scryfall_id not in self.entries:
            return
        entry = self.entries[scryfall_id]
        entry.quantity -= quantity
        if entry.quantity <= 0:
            del self.entries[scryfall_id]

    @property
    def commander_slot_size(self) -> int:
        return len(self.commander.cards)

    @property
    def total_cards(self) -> int:
        return self.commander_slot_size + sum(
            e.quantity for e in self.entries.values()
        )

    @property
    def all_cards(self) -> list[CardData]:
        return self.commander.cards + [
            e.card for e in self.entries.values() for _ in range(e.quantity)
        ]
