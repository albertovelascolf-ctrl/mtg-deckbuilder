"""Validadores de legalidad para mazos de Commander/EDH.

Diseño: en lugar de lanzar excepciones en el primer problema encontrado
(como hace `Commander` con la pareja de comandantes, que es un error
estructural), aquí se acumulan todos los problemas de un `Deck` ya
construido y se devuelven como una lista de `ValidationIssue`. Esto
permite a la CLI (o cualquier interfaz futura) mostrarle al usuario
todos los problemas de una vez, no uno por uno.

Se distingue entre:
- ERROR: el mazo es ilegal tal cual está (no se podría jugar en un torneo
  o mesa que exija legalidad estricta).
- WARNING: el mazo es legal, pero hay algo que normalmente querrías
  revisar (ej. muy pocas tierras, demasiadas cartas de coste alto).
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from mtg_deckbuilder.deck import CardData, Deck

# Nombres de cartas que están exentas de la regla de singleton en Commander,
# además de las tierras básicas (que ya se identifican por `is_basic_land`).
SINGLETON_EXEMPT_NAMES = {
    "relentless rats",
    "shadowborn apostle",
    "rat colony",
    "persistent petitioners",
    "dragon's approach",
}

RECOMMENDED_MIN_LANDS = 33  # heurística habitual en EDH (36-38 con rampa, 33-35 sin ella)
RECOMMENDED_MAX_LANDS = 42


class Severity(str, Enum):
    ERROR = "error"
    WARNING = "warning"


@dataclass(frozen=True)
class ValidationIssue:
    severity: Severity
    message: str

    def __str__(self) -> str:
        prefix = "ERROR" if self.severity == Severity.ERROR else "AVISO"
        return f"[{prefix}] {self.message}"


@dataclass(frozen=True)
class ValidationReport:
    issues: list[ValidationIssue]

    @property
    def errors(self) -> list[ValidationIssue]:
        return [i for i in self.issues if i.severity == Severity.ERROR]

    @property
    def warnings(self) -> list[ValidationIssue]:
        return [i for i in self.issues if i.severity == Severity.WARNING]

    @property
    def is_legal(self) -> bool:
        """Legal en el sentido estricto: sin ERRORs. Los warnings no afectan."""
        return len(self.errors) == 0

    def __str__(self) -> str:
        if not self.issues:
            return "Mazo legal, sin observaciones."
        return "\n".join(str(i) for i in self.issues)


def _is_singleton_exempt(card: CardData) -> bool:
    return card.is_basic_land or card.name.lower() in SINGLETON_EXEMPT_NAMES


def check_deck_size(deck: Deck) -> list[ValidationIssue]:
    """El mazo debe tener exactamente 100 cartas (comandante incluido)."""
    issues: list[ValidationIssue] = []
    if deck.total_cards != Deck.MAX_SIZE:
        diff = Deck.MAX_SIZE - deck.total_cards
        if diff > 0:
            issues.append(
                ValidationIssue(
                    Severity.ERROR,
                    f"Faltan {diff} cartas: el mazo tiene {deck.total_cards}, "
                    f"debe tener exactamente {Deck.MAX_SIZE}.",
                )
            )
        else:
            issues.append(
                ValidationIssue(
                    Severity.ERROR,
                    f"Sobran {-diff} cartas: el mazo tiene {deck.total_cards}, "
                    f"debe tener exactamente {Deck.MAX_SIZE}.",
                )
            )
    return issues


def check_singleton(deck: Deck) -> list[ValidationIssue]:
    """Salvo excepciones (tierras básicas, Relentless Rats, etc.), cada
    carta debe aparecer como máximo una vez en `entries`."""
    issues: list[ValidationIssue] = []
    for entry in deck.entries.values():
        if entry.quantity > 1 and not _is_singleton_exempt(entry.card):
            issues.append(
                ValidationIssue(
                    Severity.ERROR,
                    f"'{entry.card.name}' aparece {entry.quantity} veces; "
                    f"en Commander solo se permite 1 copia (salvo excepciones).",
                )
            )
    return issues


def check_color_identity(deck: Deck) -> list[ValidationIssue]:
    """Toda carta del mazo debe tener una identidad de color que sea
    subconjunto de la identidad de color del comandante."""
    issues: list[ValidationIssue] = []
    commander_identity = deck.commander.color_identity

    for entry in deck.entries.values():
        card_identity = entry.card.color_identity
        if not card_identity.issubset(commander_identity):
            offending = ", ".join(c.value for c in (card_identity - commander_identity))
            issues.append(
                ValidationIssue(
                    Severity.ERROR,
                    f"'{entry.card.name}' tiene color(es) ({offending}) fuera de la "
                    f"identidad de color del comandante "
                    f"({', '.join(c.value for c in commander_identity) or 'incoloro'}).",
                )
            )
    return issues


def check_land_count(deck: Deck) -> list[ValidationIssue]:
    """No es una regla de legalidad, sino una heurística de construcción:
    avisa si el número de tierras está fuera del rango habitual en EDH."""
    issues: list[ValidationIssue] = []
    land_count = sum(
        entry.quantity for entry in deck.entries.values() if entry.card.is_land
    )

    if land_count < RECOMMENDED_MIN_LANDS:
        issues.append(
            ValidationIssue(
                Severity.WARNING,
                f"Solo {land_count} tierras; lo habitual en EDH es entre "
                f"{RECOMMENDED_MIN_LANDS} y {RECOMMENDED_MAX_LANDS} "
                f"(según rampa y curva de maná).",
            )
        )
    elif land_count > RECOMMENDED_MAX_LANDS:
        issues.append(
            ValidationIssue(
                Severity.WARNING,
                f"{land_count} tierras es más de lo habitual "
                f"(rango recomendado: {RECOMMENDED_MIN_LANDS}-{RECOMMENDED_MAX_LANDS}).",
            )
        )
    return issues


def validate_deck(deck: Deck) -> ValidationReport:
    """Punto de entrada principal: ejecuta todas las validaciones y
    devuelve un reporte único."""
    issues: list[ValidationIssue] = []
    issues += check_deck_size(deck)
    issues += check_singleton(deck)
    issues += check_color_identity(deck)
    issues += check_land_count(deck)
    return ValidationReport(issues=issues)
