"""Tests del modelo de dominio: Commander (incluyendo Partners y Backgrounds) y Deck."""

import pytest

from mtg_deckbuilder.deck import Color, Commander, Deck
from tests.fixtures import (
    GRIZZLY_BEARS,
    HALDAN_BACKGROUND,
    LAE_ZEL,
    ROWAN,
    THRASIOS,
    TYMNA,
    WILHELT,
    WILL,
)


class TestCommanderSingle:
    def test_legendary_creature_is_valid_commander(self):
        commander = Commander(primary=WILHELT)
        assert commander.display_name == "Wilhelt, the Rotcleaver"
        assert commander.color_identity == frozenset({Color.BLACK, Color.GREEN})

    def test_non_legendary_creature_raises(self):
        with pytest.raises(ValueError, match="no puede ser Commander"):
            Commander(primary=GRIZZLY_BEARS)


class TestCommanderPartnerRestricted:
    def test_will_and_rowan_pair_correctly(self):
        commander = Commander(primary=WILL, secondary=ROWAN)
        assert commander.display_name == "Will, Scholar of Frost // Rowan, Scholar of Sparks"
        # Color identity es la unión: U de Will + R de Rowan
        assert commander.color_identity == frozenset({Color.BLUE, Color.RED})

    def test_will_cannot_pair_with_unrelated_partner(self):
        with pytest.raises(ValueError, match="solo puede emparejarse"):
            Commander(primary=WILL, secondary=THRASIOS)

    def test_order_independent(self):
        # Debe funcionar también en el orden inverso
        commander = Commander(primary=ROWAN, secondary=WILL)
        assert commander.color_identity == frozenset({Color.BLUE, Color.RED})


class TestCommanderPartnerGeneric:
    def test_thrasios_and_tymna_pair(self):
        commander = Commander(primary=THRASIOS, secondary=TYMNA)
        assert commander.color_identity == frozenset(
            {Color.BLUE, Color.GREEN, Color.WHITE, Color.BLACK}
        )

    def test_generic_partner_cannot_pair_with_restricted_partner(self):
        # Thrasios (partner genérico) no puede emparejarse con Will
        # (que exige específicamente Rowan)
        with pytest.raises(ValueError, match="solo puede emparejarse"):
            Commander(primary=WILL, secondary=THRASIOS)


class TestCommanderBackground:
    def test_choose_a_background_pairs_with_background(self):
        commander = Commander(primary=LAE_ZEL, secondary=HALDAN_BACKGROUND)
        assert commander.color_identity == frozenset({Color.RED, Color.WHITE})

    def test_background_without_choose_a_background_raises(self):
        with pytest.raises(ValueError, match="no tiene 'Choose a Background'"):
            Commander(primary=WILHELT, secondary=HALDAN_BACKGROUND)

    def test_choose_a_background_with_non_background_raises(self):
        with pytest.raises(ValueError, match="no es un Background válido"):
            Commander(primary=LAE_ZEL, secondary=WILHELT)


class TestDeck:
    def test_single_commander_counts_as_one_card(self):
        commander = Commander(primary=WILHELT)
        deck = Deck(name="Zombies", commander=commander)
        assert deck.commander_slot_size == 1
        assert deck.total_cards == 1

    def test_partner_commander_counts_as_two_cards(self):
        commander = Commander(primary=THRASIOS, secondary=TYMNA)
        deck = Deck(name="Thrasios/Tymna", commander=commander)
        assert deck.commander_slot_size == 2
        assert deck.total_cards == 2

    def test_add_card_increments_quantity(self):
        commander = Commander(primary=WILHELT)
        deck = Deck(name="Zombies", commander=commander)
        deck.add_card(GRIZZLY_BEARS)
        deck.add_card(GRIZZLY_BEARS)
        assert deck.entries[GRIZZLY_BEARS.scryfall_id].quantity == 2
        assert deck.total_cards == 3  # commander + 2 copias

    def test_remove_card_decrements_and_deletes_at_zero(self):
        commander = Commander(primary=WILHELT)
        deck = Deck(name="Zombies", commander=commander)
        deck.add_card(GRIZZLY_BEARS, quantity=2)
        deck.remove_card(GRIZZLY_BEARS.scryfall_id, quantity=1)
        assert deck.entries[GRIZZLY_BEARS.scryfall_id].quantity == 1

        deck.remove_card(GRIZZLY_BEARS.scryfall_id, quantity=1)
        assert GRIZZLY_BEARS.scryfall_id not in deck.entries
        assert deck.total_cards == 1  # solo el commander

    def test_all_cards_includes_commander_and_entries(self):
        commander = Commander(primary=THRASIOS, secondary=TYMNA)
        deck = Deck(name="Thrasios/Tymna", commander=commander)
        deck.add_card(GRIZZLY_BEARS)
        names = [c.name for c in deck.all_cards]
        assert "Thrasios, Triton Hero" in names
        assert "Tymna the Weaver" in names
        assert "Grizzly Bears" in names
        assert len(names) == 3
