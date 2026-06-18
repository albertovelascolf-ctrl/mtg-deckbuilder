"""Parser de listas de cartas pegadas como texto (importación masiva).

Soporta, línea a línea, autodetectando el formato:
- Solo el nombre: "Lightning Bolt"
- Cantidad + nombre: "2 Lightning Bolt"
- Cantidad con 'x': "2x Lightning Bolt" (formato habitual al exportar
  desde Moxfield, Archidekt, etc.)

Líneas vacías y comentarios (que empiezan por "//" o "#") se ignoran.
Este módulo NO toca Scryfall ni el modelo de `Deck`: solo convierte texto
en una lista de `(cantidad, nombre)`. La resolución de cada nombre a una
carta real (y su posible fallo si no existe) se hace en una capa superior,
para poder informar de qué líneas fallaron sin abortar las demás.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

# Captura un número opcional al principio de la línea, con o sin 'x'/'X'
# pegado, seguido de espacio(s) y el resto como nombre de carta.
# Ejemplos que casa: "2 Lightning Bolt", "2x Lightning Bolt", "10X Forest"
_QUANTITY_PREFIX_RE = re.compile(r"^\s*(\d+)\s*[xX]?\s+(.+)$")


@dataclass(frozen=True)
class ParsedLine:
    quantity: int
    card_name: str
    raw_line: str


def _is_comment_or_empty(line: str) -> bool:
    stripped = line.strip()
    return not stripped or stripped.startswith("//") or stripped.startswith("#")


def parse_card_list(text: str) -> list[ParsedLine]:
    """Convierte un bloque de texto en una lista de `ParsedLine`.

    No lanza excepciones por líneas mal formadas: como mucho, una línea sin
    número detectable se interpreta como cantidad 1 con el texto completo
    como nombre. Las líneas vacías o de comentario se omiten directamente.
    """
    results: list[ParsedLine] = []

    for raw_line in text.splitlines():
        if _is_comment_or_empty(raw_line):
            continue

        line = raw_line.strip()
        match = _QUANTITY_PREFIX_RE.match(line)

        if match:
            quantity = int(match.group(1))
            name = match.group(2).strip()
        else:
            quantity = 1
            name = line

        # Una cantidad de 0 no tiene sentido como entrada de importación;
        # la tratamos como 1 en vez de descartar la línea silenciosamente,
        # para no perder cartas por una errata de tecleo.
        if quantity <= 0:
            quantity = 1

        if name:
            results.append(ParsedLine(quantity=quantity, card_name=name, raw_line=raw_line))

    return results
