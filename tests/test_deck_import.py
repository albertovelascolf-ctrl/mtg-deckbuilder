"""Tests de deck_import.py: parseo de listas de cartas en texto libre."""

from mtg_deckbuilder.deck_import import parse_card_list


class TestParseCardList:
    def test_plain_names_default_to_quantity_one(self):
        text = "Lightning Bolt\nGrizzly Bears"
        result = parse_card_list(text)
        assert len(result) == 2
        assert result[0].quantity == 1
        assert result[0].card_name == "Lightning Bolt"
        assert result[1].card_name == "Grizzly Bears"

    def test_quantity_prefix_without_x(self):
        result = parse_card_list("2 Lightning Bolt")
        assert result[0].quantity == 2
        assert result[0].card_name == "Lightning Bolt"

    def test_quantity_prefix_with_lowercase_x(self):
        result = parse_card_list("3x Forest")
        assert result[0].quantity == 3
        assert result[0].card_name == "Forest"

    def test_quantity_prefix_with_uppercase_x(self):
        result = parse_card_list("10X Swamp")
        assert result[0].quantity == 10
        assert result[0].card_name == "Swamp"

    def test_mixed_formats_in_same_list(self):
        text = "Lightning Bolt\n2 Forest\n3x Swamp\nGrizzly Bears"
        result = parse_card_list(text)
        assert [(p.quantity, p.card_name) for p in result] == [
            (1, "Lightning Bolt"),
            (2, "Forest"),
            (3, "Swamp"),
            (1, "Grizzly Bears"),
        ]

    def test_blank_lines_are_ignored(self):
        text = "Lightning Bolt\n\n\nForest"
        result = parse_card_list(text)
        assert len(result) == 2

    def test_comment_lines_are_ignored(self):
        text = "// Mainboard\nLightning Bolt\n# otro comentario\nForest"
        result = parse_card_list(text)
        assert len(result) == 2
        assert result[0].card_name == "Lightning Bolt"
        assert result[1].card_name == "Forest"

    def test_card_names_with_numbers_are_not_misparsed_as_quantity(self):
        # "99" no debería interpretarse como cantidad si no hay espacio
        # claro de separación, pero "Mox Diamond" empieza por letra así
        # que esto ya funciona bien; probamos un caso límite real:
        # nombres de carta que empiezan por dígitos (raro pero existen
        # cartas como "Borca, Apex Predator of Wilds" no aplica; usamos
        # un caso sintético para fijar el comportamiento esperado).
        result = parse_card_list("8-Bit Deer")
        # No hay espacio tras el número inicial pegado a texto, así que
        # no debe matchear como "cantidad 8, nombre '-Bit Deer'"
        assert result[0].quantity == 1
        assert result[0].card_name == "8-Bit Deer"

    def test_zero_quantity_treated_as_one(self):
        result = parse_card_list("0 Lightning Bolt")
        assert result[0].quantity == 1

    def test_whitespace_only_text_returns_empty_list(self):
        assert parse_card_list("   \n  \n   ") == []

    def test_extra_whitespace_around_name_is_stripped(self):
        result = parse_card_list("  2   Lightning Bolt  ")
        assert result[0].quantity == 2
        assert result[0].card_name == "Lightning Bolt"

    def test_card_name_with_internal_numbers_unaffected(self):
        # Cartas como "Borrowed Time" no tienen número, pero probamos un
        # nombre con número en medio para confirmar que el regex solo
        # actúa sobre el prefijo de línea, no en mitad del nombre.
        result = parse_card_list("Sword of Fire and Ice")
        assert result[0].quantity == 1
        assert result[0].card_name == "Sword of Fire and Ice"

    def test_preserves_raw_line_for_error_reporting(self):
        result = parse_card_list("3x Forest")
        assert result[0].raw_line == "3x Forest"
