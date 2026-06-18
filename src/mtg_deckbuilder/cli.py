"""CLI del constructor de mazos de Commander.

Dos modos de uso:

1. Comandos sueltos (para scripting):
   python -m mtg_deckbuilder.cli new "Mi Mazo" "Wilhelt, the Rotcleaver"
   python -m mtg_deckbuilder.cli add "Mi Mazo" "Grizzly Bears"
   python -m mtg_deckbuilder.cli validate "Mi Mazo"
   python -m mtg_deckbuilder.cli list

2. Modo interactivo (sin argumentos):
   python -m mtg_deckbuilder.cli

Ambos modos llaman a las mismas funciones de `_actions`, así que el
comportamiento es idéntico; solo cambia cómo se piden los datos.
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass, field

from mtg_deckbuilder.deck import Commander, Deck
from mtg_deckbuilder.deck_import import parse_card_list
from mtg_deckbuilder.probability import (
    DrawProbabilityResult,
    probability_of_cards_by_name,
    probability_of_cards_by_type,
    probability_of_lands_by_turn,
)
from mtg_deckbuilder.scryfall_client import ScryfallClient, ScryfallError
from mtg_deckbuilder.storage import list_saved_decks, load_deck, save_deck
from mtg_deckbuilder.validators import validate_deck

# -----------------------------------------------------------------------
# Acciones: lógica pura, sin parsing de argv ni input() — fáciles de testear
# y compartidas entre el modo comando y el modo interactivo.
# -----------------------------------------------------------------------


def action_new_deck(
    client: ScryfallClient,
    deck_name: str,
    commander_name: str,
    secondary_name: str | None = None,
) -> Deck:
    primary = client.get_card_by_name(commander_name)
    secondary = client.get_card_by_name(secondary_name) if secondary_name else None
    commander = Commander(primary=primary, secondary=secondary)
    deck = Deck(name=deck_name, commander=commander)
    save_deck(deck)
    return deck


def action_add_card(
    client: ScryfallClient, deck_name: str, card_name: str, quantity: int = 1
) -> Deck:
    deck = load_deck(deck_name)
    card = client.get_card_by_name(card_name)
    deck.add_card(card, quantity=quantity)
    save_deck(deck)
    return deck


@dataclass
class ImportResult:
    """Resultado de una importación masiva: qué se añadió y qué falló.

    No se aborta toda la importación por un fallo puntual (ej. un nombre
    mal escrito): se reporta la línea concreta y se sigue con el resto,
    para no obligar a corregir y repetir todo el bloque de texto por un
    solo error.
    """

    added: list[tuple[int, str]] = field(default_factory=list)   # (cantidad, nombre resuelto)
    failed: list[tuple[str, str]] = field(default_factory=list)  # (línea original, motivo)

    @property
    def total_added(self) -> int:
        return sum(qty for qty, _ in self.added)

    @property
    def has_failures(self) -> bool:
        return len(self.failed) > 0


def action_import_card_list(
    client: ScryfallClient, deck_name: str, text: str
) -> tuple[Deck, ImportResult]:
    """Importa varias cartas a la vez a partir de un bloque de texto
    (una carta por línea, con o sin cantidad/prefijo 'x'; ver
    `deck_import.parse_card_list` para el formato exacto soportado).

    Cada línea se resuelve contra Scryfall de forma independiente: si una
    carta no se encuentra, se registra en `ImportResult.failed` y se sigue
    con las demás líneas. El mazo se guarda una sola vez al final (no en
    cada línea), para no hacer escritura a disco redundante.
    """
    deck = load_deck(deck_name)
    parsed_lines = parse_card_list(text)
    result = ImportResult()

    for parsed in parsed_lines:
        try:
            card = client.get_card_by_name(parsed.card_name)
            deck.add_card(card, quantity=parsed.quantity)
            result.added.append((parsed.quantity, card.name))
        except ScryfallError as e:
            result.failed.append((parsed.raw_line, str(e)))

    save_deck(deck)
    return deck, result


def action_remove_card(deck_name: str, card_name: str, quantity: int = 1) -> Deck:
    deck = load_deck(deck_name)
    matches = [
        e.card for e in deck.entries.values() if e.card.name.lower() == card_name.lower()
    ]
    if not matches:
        raise ValueError(f"'{card_name}' no está en el mazo '{deck_name}'")
    deck.remove_card(matches[0].scryfall_id, quantity=quantity)
    save_deck(deck)
    return deck


def action_validate(deck_name: str):
    deck = load_deck(deck_name)
    return deck, validate_deck(deck)


def action_show(deck_name: str) -> Deck:
    return load_deck(deck_name)


def action_list_decks() -> list[str]:
    return list_saved_decks()


def action_probability_lands(
    deck_name: str, target_lands: int, turn: int = 0, on_the_play: bool = True
) -> tuple[Deck, DrawProbabilityResult]:
    deck = load_deck(deck_name)
    result = probability_of_lands_by_turn(deck, target_lands, turn, on_the_play)
    return deck, result


def action_probability_by_name(
    deck_name: str,
    card_names: list[str],
    target_count: int = 1,
    turn: int = 0,
    on_the_play: bool = True,
) -> tuple[Deck, DrawProbabilityResult]:
    deck = load_deck(deck_name)
    result = probability_of_cards_by_name(deck, card_names, target_count, turn, on_the_play)
    return deck, result


def action_probability_by_type(
    deck_name: str,
    type_keyword: str,
    target_count: int = 1,
    turn: int = 0,
    on_the_play: bool = True,
) -> tuple[Deck, DrawProbabilityResult]:
    deck = load_deck(deck_name)
    result = probability_of_cards_by_type(deck, type_keyword, target_count, turn, on_the_play)
    return deck, result


# -----------------------------------------------------------------------
# Presentación: formateo de salida común a ambos modos
# -----------------------------------------------------------------------


def print_deck_summary(deck: Deck) -> None:
    print(f"\nMazo: {deck.name}")
    print(f"Comandante: {deck.commander.display_name}")
    print(
        f"Identidad de color: "
        f"{', '.join(c.value for c in deck.commander.color_identity) or 'incoloro'}"
    )
    print(f"Total de cartas: {deck.total_cards}/{Deck.MAX_SIZE}")
    if deck.entries:
        print("\nCartas:")
        for entry in sorted(deck.entries.values(), key=lambda e: e.card.name):
            qty = f"{entry.quantity}x " if entry.quantity > 1 else ""
            print(f"  {qty}{entry.card.name} ({entry.card.mana_cost or '-'})")


def print_validation_report(deck_name: str, report) -> None:
    print(f"\nValidación de '{deck_name}':")
    if report.is_legal:
        print("✅ Mazo legal" + (" (con avisos)" if report.warnings else ""))
    else:
        print("❌ Mazo NO legal")
    for issue in report.issues:
        print(f"  {issue}")


def print_probability_result(label: str, turn: int, result: DrawProbabilityResult) -> None:
    momento = "en la mano inicial" if turn <= 0 else f"al turno {turn}"
    print(f"\nProbabilidad de {label} {momento}:")
    print(f"  Mazo de robo: {result.population_size} cartas, {result.success_states} de interés")
    print(f"  Cartas vistas: {result.sample_size}")
    print(
        f"  P(al menos {result.target}) = {result.probability_at_least:.1%}"
    )
    print(
        f"  P(exactamente {result.target}) = {result.probability_exactly:.1%}"
    )


def print_import_result(result: ImportResult) -> None:
    print(f"\nImportación completada: {result.total_added} cartas añadidas.")
    if result.added:
        print("Añadidas:")
        for qty, name in result.added:
            print(f"  {qty}x {name}")
    if result.has_failures:
        print("\nNo se pudieron resolver estas líneas:")
        for raw_line, reason in result.failed:
            print(f"  '{raw_line}': {reason}")


# -----------------------------------------------------------------------
# Modo comando (argparse)
# -----------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="mtg-deckbuilder",
        description="Constructor de mazos de Commander/EDH con datos de Scryfall",
    )
    sub = parser.add_subparsers(dest="command")

    p_new = sub.add_parser("new", help="Crear un mazo nuevo")
    p_new.add_argument("deck_name")
    p_new.add_argument("commander_name")
    p_new.add_argument(
        "--partner", dest="secondary_name", default=None, help="Segundo comandante (Partner/Background)"
    )

    p_add = sub.add_parser("add", help="Añadir una carta a un mazo")
    p_add.add_argument("deck_name")
    p_add.add_argument("card_name")
    p_add.add_argument("--qty", type=int, default=1)

    p_remove = sub.add_parser("remove", help="Quitar una carta de un mazo")
    p_remove.add_argument("deck_name")
    p_remove.add_argument("card_name")
    p_remove.add_argument("--qty", type=int, default=1)

    p_import = sub.add_parser(
        "import",
        help="Importar varias cartas a la vez desde un archivo de texto o stdin",
    )
    p_import.add_argument("deck_name")
    p_import.add_argument(
        "--file",
        dest="file_path",
        default=None,
        help="Ruta a un archivo de texto con una carta por línea "
        "(formatos: 'Nombre', '2 Nombre', '2x Nombre'). "
        "Si se omite, se lee desde stdin.",
    )

    p_validate = sub.add_parser("validate", help="Validar legalidad de un mazo")
    p_validate.add_argument("deck_name")

    p_show = sub.add_parser("show", help="Mostrar el contenido de un mazo")
    p_show.add_argument("deck_name")

    sub.add_parser("list", help="Listar mazos guardados")

    return parser


def run_command_mode(args: argparse.Namespace) -> int:
    client = ScryfallClient()
    try:
        if args.command == "new":
            deck = action_new_deck(client, args.deck_name, args.commander_name, args.secondary_name)
            print(f"Mazo '{deck.name}' creado con comandante {deck.commander.display_name}.")

        elif args.command == "add":
            deck = action_add_card(client, args.deck_name, args.card_name, args.qty)
            print(f"Añadida(s) {args.qty}x '{args.card_name}' a '{deck.name}'.")

        elif args.command == "remove":
            deck = action_remove_card(args.deck_name, args.card_name, args.qty)
            print(f"Quitada(s) {args.qty}x '{args.card_name}' de '{deck.name}'.")

        elif args.command == "import":
            if args.file_path:
                with open(args.file_path, "r", encoding="utf-8") as f:
                    text = f.read()
            else:
                text = sys.stdin.read()
            deck, result = action_import_card_list(client, args.deck_name, text)
            print_import_result(result)

        elif args.command == "validate":
            deck, report = action_validate(args.deck_name)
            print_validation_report(deck.name, report)

        elif args.command == "show":
            deck = action_show(args.deck_name)
            print_deck_summary(deck)

        elif args.command == "list":
            decks = action_list_decks()
            if not decks:
                print("No hay mazos guardados todavía.")
            else:
                print("Mazos guardados:")
                for name in decks:
                    print(f"  - {name}")

        else:
            return 1

        return 0

    except (ScryfallError, FileNotFoundError, ValueError) as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1


# -----------------------------------------------------------------------
# Modo interactivo
# -----------------------------------------------------------------------


MENU = """
--- MTG Deckbuilder (Commander/EDH) ---
1. Crear mazo nuevo
2. Añadir carta a un mazo
3. Quitar carta de un mazo
4. Validar mazo
5. Ver mazo
6. Listar mazos guardados
7. Calcular probabilidades de robo
8. Importar lista de cartas
0. Salir
"""

PROBABILITY_MENU = """
--- Calcular probabilidad ---
1. Tierras (todas las tierras del mazo)
2. Cartas concretas por nombre
3. Cartas por tipo (ej. Creature, Artifact)
0. Volver
"""


def _ask_turn_and_play() -> tuple[int, bool]:
    turn_raw = input(
        "Turno a comprobar (0 = solo mano inicial de 7, Enter para 0): "
    ).strip()
    turn = int(turn_raw) if turn_raw else 0
    play_raw = input("¿Vas primero (sales)? (s/n, Enter para s): ").strip().lower()
    on_the_play = play_raw != "n"
    return turn, on_the_play


def _run_probability_submenu(deck_name: str) -> None:
    while True:
        print(PROBABILITY_MENU)
        choice = input("Elige una opción: ").strip()

        if choice == "0":
            return

        try:
            if choice == "1":
                target_raw = input("Número objetivo de tierras (ej. 3): ").strip()
                target = int(target_raw) if target_raw else 3
                turn, on_the_play = _ask_turn_and_play()
                deck, result = action_probability_lands(deck_name, target, turn, on_the_play)
                print_probability_result("tierras", turn, result)

            elif choice == "2":
                names_raw = input(
                    "Nombres de las cartas, separados por comas: "
                ).strip()
                card_names = [n.strip() for n in names_raw.split(",") if n.strip()]
                target_raw = input("Cuántas quieres tener como mínimo (Enter para 1): ").strip()
                target = int(target_raw) if target_raw else 1
                turn, on_the_play = _ask_turn_and_play()
                deck, result = action_probability_by_name(
                    deck_name, card_names, target, turn, on_the_play
                )
                label = ", ".join(card_names) if len(card_names) <= 3 else f"{len(card_names)} cartas elegidas"
                print_probability_result(label, turn, result)
                if result.success_states < len(set(n.lower() for n in card_names)):
                    print("  (Aviso: alguna carta no se encontró en el mazo y se ignoró)")

            elif choice == "3":
                type_keyword = input("Tipo a buscar (ej. Creature, Artifact, Instant): ").strip()
                target_raw = input("Cuántas quieres tener como mínimo (Enter para 1): ").strip()
                target = int(target_raw) if target_raw else 1
                turn, on_the_play = _ask_turn_and_play()
                deck, result = action_probability_by_type(
                    deck_name, type_keyword, target, turn, on_the_play
                )
                print_probability_result(f"cartas de tipo '{type_keyword}'", turn, result)

            else:
                print("Opción no válida.")

        except (FileNotFoundError, ValueError) as e:
            print(f"\nError: {e}")


def run_interactive_mode() -> None:
    client = ScryfallClient()
    print("Modo interactivo. Los datos de carta se piden en inglés (nombre de Scryfall).")

    while True:
        print(MENU)
        choice = input("Elige una opción: ").strip()

        try:
            if choice == "1":
                deck_name = input("Nombre del mazo: ").strip()
                commander_name = input("Nombre del comandante: ").strip()
                secondary = input("Segundo comandante (Partner/Background, opcional, Enter para omitir): ").strip()
                deck = action_new_deck(client, deck_name, commander_name, secondary or None)
                print(f"\nMazo '{deck.name}' creado con comandante {deck.commander.display_name}.")

            elif choice == "2":
                deck_name = input("Nombre del mazo: ").strip()
                card_name = input("Nombre de la carta: ").strip()
                qty_raw = input("Cantidad (Enter para 1): ").strip()
                qty = int(qty_raw) if qty_raw else 1
                deck = action_add_card(client, deck_name, card_name, qty)
                print(f"\nAñadida(s) {qty}x '{card_name}' a '{deck.name}'.")

            elif choice == "3":
                deck_name = input("Nombre del mazo: ").strip()
                card_name = input("Nombre de la carta a quitar: ").strip()
                qty_raw = input("Cantidad (Enter para 1): ").strip()
                qty = int(qty_raw) if qty_raw else 1
                deck = action_remove_card(deck_name, card_name, qty)
                print(f"\nQuitada(s) {qty}x '{card_name}' de '{deck.name}'.")

            elif choice == "4":
                deck_name = input("Nombre del mazo: ").strip()
                deck, report = action_validate(deck_name)
                print_validation_report(deck.name, report)

            elif choice == "5":
                deck_name = input("Nombre del mazo: ").strip()
                deck = action_show(deck_name)
                print_deck_summary(deck)

            elif choice == "6":
                decks = action_list_decks()
                if not decks:
                    print("\nNo hay mazos guardados todavía.")
                else:
                    print("\nMazos guardados:")
                    for name in decks:
                        print(f"  - {name}")

            elif choice == "7":
                deck_name = input("Nombre del mazo: ").strip()
                _run_probability_submenu(deck_name)

            elif choice == "8":
                deck_name = input("Nombre del mazo: ").strip()
                print(
                    "Pega la lista de cartas (una por línea, con o sin cantidad, "
                    "ej. '2x Lightning Bolt'). Escribe FIN en una línea sola para terminar:"
                )
                lines = []
                while True:
                    line = input()
                    if line.strip().upper() == "FIN":
                        break
                    lines.append(line)
                text = "\n".join(lines)
                deck, result = action_import_card_list(client, deck_name, text)
                print_import_result(result)

            elif choice == "0":
                print("¡Hasta la próxima!")
                break

            else:
                print("Opción no válida.")

        except (ScryfallError, FileNotFoundError, ValueError) as e:
            print(f"\nError: {e}")
        except KeyboardInterrupt:
            print("\n¡Hasta la próxima!")
            break


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()

    if args.command is None:
        run_interactive_mode()
        return 0

    return run_command_mode(args)


if __name__ == "__main__":
    sys.exit(main())
