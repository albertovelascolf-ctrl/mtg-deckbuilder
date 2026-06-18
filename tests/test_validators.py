"""Tests de validators.py: tamaño de mazo, singleton, color identity, tierras."""

from mtg_deckbuilder.deck import Commander, Deck
from mtg_deckbuilder.validators import (
    Severity,
    check_color_identity,
    check_deck_size,
    check_land_count,
    check_singleton,
    validate_deck,
)
from tests.fixtures import (
    COMMAND_TOWER,
    FOREST,
    GRIZZLY_BEARS,
    LIGHTNING_BOLT,
    RELENTLESS_RATS,
    SWAMP,
    WILHELT,
)


def make_deck_with_n_cards(n: int) -> Deck:
    """Construye un mazo con Wilhelt como comandante y n copias de Forest
    (exenta de singleton), útil para aislar el chequeo de tamaño."""
    deck = Deck(name="Test", commander=Commander(primary=WILHELT))
    if n > 0:
        deck.add_card(FOREST, quantity=n)
    return deck


class TestDeckSize:
    def test_exact_100_cards_has_no_issue(self):
        deck = make_deck_with_n_cards(99)  # +1 del comandante = 100
        assert check_deck_size(deck) == []

    def test_too_few_cards_is_error(self):
        deck = make_deck_with_n_cards(50)  # +1 = 51
        issues = check_deck_size(deck)
        assert len(issues) == 1
        assert issues[0].severity == Severity.ERROR
        assert "Faltan" in issues[0].message

    def test_too_many_cards_is_error(self):
        deck = make_deck_with_n_cards(150)
        issues = check_deck_size(deck)
        assert len(issues) == 1
        assert "Sobran" in issues[0].message


class TestSingleton:
    def test_single_copy_is_fine(self):
        deck = Deck(name="Test", commander=Commander(primary=WILHELT))
        deck.add_card(GRIZZLY_BEARS, quantity=1)
        assert check_singleton(deck) == []

    def test_duplicate_non_exempt_card_is_error(self):
        deck = Deck(name="Test", commander=Commander(primary=WILHELT))
        deck.add_card(GRIZZLY_BEARS, quantity=2)
        issues = check_singleton(deck)
        assert len(issues) == 1
        assert issues[0].severity == Severity.ERROR
        assert "Grizzly Bears" in issues[0].message

    def test_multiple_basic_lands_is_fine(self):
        deck = Deck(name="Test", commander=Commander(primary=WILHELT))
        deck.add_card(FOREST, quantity=20)
        assert check_singleton(deck) == []

    def test_multiple_command_tower_is_error(self):
        # Command Tower NO es básica: no está exenta de singleton
        deck = Deck(name="Test", commander=Commander(primary=WILHELT))
        deck.add_card(COMMAND_TOWER, quantity=2)
        issues = check_singleton(deck)
        assert len(issues) == 1
        assert "Command Tower" in issues[0].message

    def test_relentless_rats_exempt_by_name(self):
        deck = Deck(name="Test", commander=Commander(primary=WILHELT))
        deck.add_card(RELENTLESS_RATS, quantity=10)
        assert check_singleton(deck) == []


class TestColorIdentity:
    def test_card_within_identity_is_fine(self):
        # Wilhelt es B/G, Grizzly Bears es G: dentro de la identidad
        deck = Deck(name="Test", commander=Commander(primary=WILHELT))
        deck.add_card(GRIZZLY_BEARS)
        assert check_color_identity(deck) == []

    def test_card_outside_identity_is_error(self):
        # Wilhelt es B/G, Lightning Bolt es R: fuera de la identidad
        deck = Deck(name="Test", commander=Commander(primary=WILHELT))
        deck.add_card(LIGHTNING_BOLT)
        issues = check_color_identity(deck)
        assert len(issues) == 1
        assert issues[0].severity == Severity.ERROR
        assert "Lightning Bolt" in issues[0].message

    def test_colorless_card_always_fine(self):
        deck = Deck(name="Test", commander=Commander(primary=WILHELT))
        deck.add_card(COMMAND_TOWER)
        assert check_color_identity(deck) == []


class TestLandCount:
    def test_recommended_land_count_no_warning(self):
        deck = Deck(name="Test", commander=Commander(primary=WILHELT))
        deck.add_card(FOREST, quantity=18)
        deck.add_card(SWAMP, quantity=18)  # 36 tierras
        assert check_land_count(deck) == []

    def test_too_few_lands_is_warning(self):
        deck = Deck(name="Test", commander=Commander(primary=WILHELT))
        deck.add_card(FOREST, quantity=10)
        issues = check_land_count(deck)
        assert len(issues) == 1
        assert issues[0].severity == Severity.WARNING
        assert "Solo 10 tierras" in issues[0].message

    def test_too_many_lands_is_warning(self):
        deck = Deck(name="Test", commander=Commander(primary=WILHELT))
        deck.add_card(FOREST, quantity=50)
        issues = check_land_count(deck)
        assert len(issues) == 1
        assert issues[0].severity == Severity.WARNING
        assert "50 tierras" in issues[0].message


class TestValidateDeckReport:
    def test_legal_deck_has_no_errors(self):
        deck = Deck(name="Zombies", commander=Commander(primary=WILHELT))
        deck.add_card(GRIZZLY_BEARS)
        deck.add_card(FOREST, quantity=17)
        deck.add_card(SWAMP, quantity=17)
        # Faltan cartas para llegar a 100, pero solo comprobamos el resto de reglas
        report = validate_deck(deck)
        # El tamaño SÍ dará error (no llega a 100), pero color identity y
        # singleton deben estar limpios
        assert all(
            "Grizzly Bears" not in str(i) and "Forest" not in str(i)
            for i in report.errors
        )

    def test_illegal_color_identity_marks_deck_as_not_legal(self):
        deck = Deck(name="Zombies", commander=Commander(primary=WILHELT))
        deck.add_card(LIGHTNING_BOLT)
        report = validate_deck(deck)
        assert not report.is_legal
        assert any("Lightning Bolt" in str(i) for i in report.errors)

    def test_warnings_do_not_affect_is_legal(self):
        # Mazo de exactamente 100 cartas, todo dentro de color identity,
        # pero con muy pocas tierras (solo warning)
        deck = Deck(name="Test", commander=Commander(primary=WILHELT))
        deck.add_card(FOREST, quantity=10)
        deck.add_card(RELENTLESS_RATS, quantity=89)  # 10 + 89 + 1 commander = 100
        report = validate_deck(deck)
        assert report.is_legal  # sin errores
        assert len(report.warnings) > 0  # pero con avisos (pocas tierras)

    def test_report_str_lists_all_issues(self):
        deck = Deck(name="Test", commander=Commander(primary=WILHELT))
        deck.add_card(LIGHTNING_BOLT)
        deck.add_card(GRIZZLY_BEARS, quantity=2)
        report = validate_deck(deck)
        output = str(report)
        assert "Lightning Bolt" in output
        assert "Grizzly Bears" in output
