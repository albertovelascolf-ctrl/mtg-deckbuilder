"""Tests de storage.py: round-trip de serialización de mazos a JSON."""

from mtg_deckbuilder.deck import Commander, Deck
from mtg_deckbuilder.storage import (
    deck_from_dict,
    deck_to_dict,
    list_saved_decks,
    load_deck,
    save_deck,
)
from tests.fixtures import GRIZZLY_BEARS, ROWAN, WILHELT, WILL


class TestRoundTrip:
    def test_simple_deck_round_trip(self):
        deck = Deck(name="Zombies", commander=Commander(primary=WILHELT))
        deck.add_card(GRIZZLY_BEARS, quantity=1)

        data = deck_to_dict(deck)
        restored = deck_from_dict(data)

        assert restored.name == deck.name
        assert restored.commander.display_name == deck.commander.display_name
        assert restored.total_cards == deck.total_cards
        assert GRIZZLY_BEARS.scryfall_id in restored.entries

    def test_partner_commander_round_trip(self):
        deck = Deck(name="WillRowan", commander=Commander(primary=WILL, secondary=ROWAN))
        data = deck_to_dict(deck)
        restored = deck_from_dict(data)

        assert restored.commander.secondary is not None
        assert restored.commander.color_identity == deck.commander.color_identity

    def test_quantities_preserved(self):
        deck = Deck(name="Zombies", commander=Commander(primary=WILHELT))
        deck.add_card(GRIZZLY_BEARS, quantity=3)
        data = deck_to_dict(deck)
        restored = deck_from_dict(data)
        assert restored.entries[GRIZZLY_BEARS.scryfall_id].quantity == 3


class TestFileIO:
    def test_save_and_load_deck(self, tmp_path):
        deck = Deck(name="Mi Mazo de Prueba", commander=Commander(primary=WILHELT))
        deck.add_card(GRIZZLY_BEARS)

        save_deck(deck, decks_dir=tmp_path)
        loaded = load_deck("Mi Mazo de Prueba", decks_dir=tmp_path)

        assert loaded.name == deck.name
        assert loaded.total_cards == deck.total_cards

    def test_load_nonexistent_deck_raises(self, tmp_path):
        import pytest

        with pytest.raises(FileNotFoundError):
            load_deck("Mazo Que No Existe", decks_dir=tmp_path)

    def test_list_saved_decks(self, tmp_path):
        deck1 = Deck(name="Mazo Uno", commander=Commander(primary=WILHELT))
        deck2 = Deck(name="Mazo Dos", commander=Commander(primary=WILL, secondary=ROWAN))
        save_deck(deck1, decks_dir=tmp_path)
        save_deck(deck2, decks_dir=tmp_path)

        names = list_saved_decks(decks_dir=tmp_path)
        assert set(names) == {"Mazo Uno", "Mazo Dos"}

    def test_list_saved_decks_empty_dir(self, tmp_path):
        assert list_saved_decks(decks_dir=tmp_path / "no_existe") == []

    def test_save_overwrites_existing_deck_with_same_name(self, tmp_path):
        deck = Deck(name="Mazo Repetido", commander=Commander(primary=WILHELT))
        save_deck(deck, decks_dir=tmp_path)

        deck.add_card(GRIZZLY_BEARS)
        save_deck(deck, decks_dir=tmp_path)

        loaded = load_deck("Mazo Repetido", decks_dir=tmp_path)
        assert loaded.total_cards == 2  # commander + Grizzly Bears

        # No debe haber creado un segundo archivo
        assert len(list_saved_decks(decks_dir=tmp_path)) == 1
