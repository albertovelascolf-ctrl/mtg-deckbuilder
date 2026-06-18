"""Tests de las funciones `action_*` de cli.py.

Se mockea `ScryfallClient.get_card_by_name` para no depender de red real,
y se redirige el directorio de mazos a uno temporal con monkeypatch sobre
`storage.DECKS_DIR`/`storage.save_deck`/`storage.load_deck` (los defaults
de los argumentos `decks_dir` ya apuntan a `storage.DECKS_DIR` en tiempo
de import, así que parchear esa constante después no basta: en su lugar,
parcheamos las funciones de cli.py para que usen un decks_dir fijo).
"""

from unittest.mock import MagicMock

import pytest

from mtg_deckbuilder import cli, storage
from mtg_deckbuilder.scryfall_client import ScryfallError
from tests.fixtures import FOREST, GRIZZLY_BEARS, WILHELT


@pytest.fixture
def patched_storage(tmp_path, monkeypatch):
    """Redirige todas las operaciones de storage usadas por cli.py hacia
    un directorio temporal, parcheando las funciones tal como las importa
    cli.py (`from mtg_deckbuilder.storage import ...`)."""

    def fake_save_deck(deck, decks_dir=None):
        return storage.save_deck(deck, decks_dir=tmp_path)

    def fake_load_deck(name, decks_dir=None):
        return storage.load_deck(name, decks_dir=tmp_path)

    def fake_list_saved_decks(decks_dir=None):
        return storage.list_saved_decks(decks_dir=tmp_path)

    monkeypatch.setattr(cli, "save_deck", fake_save_deck)
    monkeypatch.setattr(cli, "load_deck", fake_load_deck)
    monkeypatch.setattr(cli, "list_saved_decks", fake_list_saved_decks)
    return tmp_path


@pytest.fixture
def fake_client():
    """Cliente Scryfall falso que resuelve nombres a partir de un diccionario
    fijo de fixtures, sin tocar la red."""
    client = MagicMock()
    catalog = {
        "wilhelt, the rotcleaver": WILHELT,
        "wilhelt": WILHELT,
        "grizzly bears": GRIZZLY_BEARS,
        "forest": FOREST,
    }

    def get_card_by_name(name, fuzzy=True):
        card = catalog.get(name.lower())
        if card is None:
            raise ScryfallError(f"Carta no encontrada: {name}")
        return card

    client.get_card_by_name.side_effect = get_card_by_name
    return client


class TestActionNewDeck:
    def test_creates_and_saves_deck(self, patched_storage, fake_client):
        deck = cli.action_new_deck(fake_client, "Zombies", "Wilhelt, the Rotcleaver")
        assert deck.commander.display_name == "Wilhelt, the Rotcleaver"
        # Debe haber quedado guardado en disco
        assert "Zombies" in storage.list_saved_decks(decks_dir=patched_storage)

    def test_unknown_commander_raises(self, patched_storage, fake_client):
        with pytest.raises(ScryfallError):
            cli.action_new_deck(fake_client, "Mazo", "Carta Inexistente")


class TestActionAddCard:
    def test_adds_card_to_existing_deck(self, patched_storage, fake_client):
        cli.action_new_deck(fake_client, "Zombies", "Wilhelt, the Rotcleaver")
        deck = cli.action_add_card(fake_client, "Zombies", "Grizzly Bears")
        assert GRIZZLY_BEARS.scryfall_id in deck.entries

    def test_add_to_nonexistent_deck_raises(self, patched_storage, fake_client):
        with pytest.raises(FileNotFoundError):
            cli.action_add_card(fake_client, "No Existe", "Grizzly Bears")


class TestActionRemoveCard:
    def test_removes_existing_card(self, patched_storage, fake_client):
        cli.action_new_deck(fake_client, "Zombies", "Wilhelt, the Rotcleaver")
        cli.action_add_card(fake_client, "Zombies", "Grizzly Bears")

        deck = cli.action_remove_card("Zombies", "Grizzly Bears")
        assert GRIZZLY_BEARS.scryfall_id not in deck.entries

    def test_removing_card_not_in_deck_raises(self, patched_storage, fake_client):
        cli.action_new_deck(fake_client, "Zombies", "Wilhelt, the Rotcleaver")
        with pytest.raises(ValueError):
            cli.action_remove_card("Zombies", "Carta Que No Está")


class TestActionValidateAndShow:
    def test_validate_returns_deck_and_report(self, patched_storage, fake_client):
        cli.action_new_deck(fake_client, "Zombies", "Wilhelt, the Rotcleaver")
        deck, report = cli.action_validate("Zombies")
        assert deck.name == "Zombies"
        assert not report.is_legal  # solo 1 carta, le faltan 99

    def test_show_returns_deck(self, patched_storage, fake_client):
        cli.action_new_deck(fake_client, "Zombies", "Wilhelt, the Rotcleaver")
        deck = cli.action_show("Zombies")
        assert deck.commander.display_name == "Wilhelt, the Rotcleaver"


class TestActionListDecks:
    def test_lists_all_saved_decks(self, patched_storage, fake_client):
        cli.action_new_deck(fake_client, "Mazo Uno", "Wilhelt, the Rotcleaver")
        cli.action_new_deck(fake_client, "Mazo Dos", "Wilhelt, the Rotcleaver")
        assert set(cli.action_list_decks()) == {"Mazo Uno", "Mazo Dos"}

    def test_empty_when_no_decks(self, patched_storage, fake_client):
        assert cli.action_list_decks() == []


class TestActionImportCardList:
    def test_imports_multiple_valid_lines(self, patched_storage, fake_client):
        cli.action_new_deck(fake_client, "Zombies", "Wilhelt, the Rotcleaver")
        text = "Grizzly Bears\n37 Forest"

        deck, result = cli.action_import_card_list(fake_client, "Zombies", text)

        assert GRIZZLY_BEARS.scryfall_id in deck.entries
        assert deck.entries[FOREST.scryfall_id].quantity == 37
        assert result.total_added == 38  # 1 Grizzly Bears + 37 Forest
        assert not result.has_failures

    def test_unknown_card_in_list_is_reported_but_does_not_abort(
        self, patched_storage, fake_client
    ):
        cli.action_new_deck(fake_client, "Zombies", "Wilhelt, the Rotcleaver")
        text = "Grizzly Bears\nCarta Que No Existe\nForest"

        deck, result = cli.action_import_card_list(fake_client, "Zombies", text)

        # Las líneas válidas se importan igualmente
        assert GRIZZLY_BEARS.scryfall_id in deck.entries
        assert FOREST.scryfall_id in deck.entries
        # La línea inválida queda registrada como fallo, sin abortar el resto
        assert result.has_failures
        assert len(result.failed) == 1
        assert "Carta Que No Existe" in result.failed[0][0]

    def test_deck_is_saved_once_after_import(self, patched_storage, fake_client):
        cli.action_new_deck(fake_client, "Zombies", "Wilhelt, the Rotcleaver")
        text = "Grizzly Bears\nForest"
        cli.action_import_card_list(fake_client, "Zombies", text)

        reloaded = cli.load_deck("Zombies")
        assert GRIZZLY_BEARS.scryfall_id in reloaded.entries
        assert FOREST.scryfall_id in reloaded.entries

    def test_import_on_nonexistent_deck_raises(self, patched_storage, fake_client):
        with pytest.raises(FileNotFoundError):
            cli.action_import_card_list(fake_client, "No Existe", "Grizzly Bears")


class TestActionProbability:
    def test_probability_lands_uses_loaded_deck(self, patched_storage, fake_client):
        cli.action_new_deck(fake_client, "Zombies", "Wilhelt, the Rotcleaver")
        deck = cli.load_deck("Zombies")
        deck.add_card(FOREST, quantity=37)
        deck.add_card(GRIZZLY_BEARS, quantity=62)
        cli.save_deck(deck)

        loaded_deck, result = cli.action_probability_lands("Zombies", target_lands=3, turn=0)
        assert loaded_deck.name == "Zombies"
        assert result.success_states == 37
        assert result.sample_size == 7
        assert 0.0 <= result.probability_at_least <= 1.0

    def test_probability_by_name(self, patched_storage, fake_client):
        cli.action_new_deck(fake_client, "Zombies", "Wilhelt, the Rotcleaver")
        deck = cli.load_deck("Zombies")
        deck.add_card(GRIZZLY_BEARS, quantity=1)
        cli.save_deck(deck)

        _, result = cli.action_probability_by_name("Zombies", ["Grizzly Bears"], target_count=1)
        assert result.success_states == 1

    def test_probability_by_type(self, patched_storage, fake_client):
        cli.action_new_deck(fake_client, "Zombies", "Wilhelt, the Rotcleaver")
        deck = cli.load_deck("Zombies")
        deck.add_card(GRIZZLY_BEARS, quantity=5)
        cli.save_deck(deck)

        _, result = cli.action_probability_by_type("Zombies", "Creature", target_count=1)
        assert result.success_states == 5

    def test_probability_on_nonexistent_deck_raises(self, patched_storage, fake_client):
        with pytest.raises(FileNotFoundError):
            cli.action_probability_lands("No Existe", target_lands=3)
