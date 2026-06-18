"""Tests del cliente de Scryfall, usando respuestas mockeadas (sin red real).

No probamos contra la API real aquí: eso se prueba manualmente o en un
test de integración aparte marcado explícitamente. Aquí solo validamos
que el parseo JSON -> CardData y la caché funcionan correctamente.
"""

import json

import pytest

from mtg_deckbuilder.deck import Color
from mtg_deckbuilder.scryfall_client import ScryfallClient, ScryfallError

WILHELT_JSON = {
    "id": "wilhelt-real-id",
    "name": "Wilhelt, the Rotcleaver",
    "mana_cost": "{2}{B}{G}",
    "cmc": 4.0,
    "type_line": "Legendary Creature — Zombie Knight",
    "colors": ["B", "G"],
    "color_identity": ["B", "G"],
    "oracle_text": "Whenever one or more other non-Zombie creatures you control die...",
}

# Carta de doble cara (transform): sin mana_cost/oracle_text/colors en la raíz
DFC_JSON = {
    "id": "dfc-id",
    "name": "Delver of Secrets // Insectile Aberration",
    "cmc": 1.0,
    "type_line": "Creature — Human Wizard // Creature — Insect",
    "color_identity": ["U"],
    "card_faces": [
        {
            "name": "Delver of Secrets",
            "mana_cost": "{U}",
            "colors": ["U"],
            "oracle_text": "At the beginning of your upkeep, look at the top card...",
        },
        {
            "name": "Insectile Aberration",
            "mana_cost": "",
            "colors": ["U"],
            "oracle_text": "Flying",
        },
    ],
}


class FakeResponse:
    def __init__(self, status_code: int, json_data: dict, content: bytes = b"{}"):
        self.status_code = status_code
        self._json_data = json_data
        self.content = content

    def json(self):
        return self._json_data

    def raise_for_status(self):
        if self.status_code >= 400:
            raise Exception(f"HTTP {self.status_code}")


@pytest.fixture
def client(tmp_path):
    return ScryfallClient(cache_dir=tmp_path / "cache")


class TestParsing:
    def test_simple_card_parses_correctly(self, client, monkeypatch):
        monkeypatch.setattr(
            client._session, "get", lambda *a, **k: FakeResponse(200, WILHELT_JSON)
        )
        card = client.get_card_by_name("Wilhelt, the Rotcleaver")

        assert card.name == "Wilhelt, the Rotcleaver"
        assert card.cmc == 4.0
        assert card.color_identity == frozenset({Color.BLACK, Color.GREEN})
        assert card.is_legendary
        assert not card.is_basic_land

    def test_double_faced_card_combines_faces(self, client, monkeypatch):
        monkeypatch.setattr(
            client._session, "get", lambda *a, **k: FakeResponse(200, DFC_JSON)
        )
        card = client.get_card_by_name("Delver of Secrets")

        # mana_cost y oracle_text deben venir de la primera cara
        assert card.mana_cost == "{U}"
        assert "look at the top card" in card.oracle_text
        # color_identity sí viene en el nivel raíz tal cual la da Scryfall
        assert card.color_identity == frozenset({Color.BLUE})
        assert card.colors == frozenset({Color.BLUE})


class TestCaching:
    def test_second_call_uses_cache_not_network(self, client, monkeypatch):
        call_count = {"n": 0}

        def fake_get(*args, **kwargs):
            call_count["n"] += 1
            return FakeResponse(200, WILHELT_JSON)

        monkeypatch.setattr(client._session, "get", fake_get)

        client.get_card_by_name("Wilhelt, the Rotcleaver")
        client.get_card_by_name("Wilhelt, the Rotcleaver")

        assert call_count["n"] == 1  # la segunda llamada debió usar la caché

    def test_cache_file_is_written_to_disk(self, client, monkeypatch, tmp_path):
        monkeypatch.setattr(
            client._session, "get", lambda *a, **k: FakeResponse(200, WILHELT_JSON)
        )
        client.get_card_by_name("Wilhelt, the Rotcleaver")

        cached_files = list((tmp_path / "cache").glob("*.json"))
        assert len(cached_files) == 1
        assert json.loads(cached_files[0].read_text())["name"] == "Wilhelt, the Rotcleaver"


class TestErrorHandling:
    def test_card_not_found_raises_scryfall_error(self, client, monkeypatch):
        monkeypatch.setattr(
            client._session,
            "get",
            lambda *a, **k: FakeResponse(
                404, {"details": "No cards found"}, content=b'{"details": "No cards found"}'
            ),
        )
        with pytest.raises(ScryfallError):
            client.get_card_by_name("Carta Que No Existe Jamas De Los Jamases")


class TestSearch:
    def test_search_returns_empty_list_on_404(self, client, monkeypatch):
        monkeypatch.setattr(
            client._session, "get", lambda *a, **k: FakeResponse(404, {}, content=b"{}")
        )
        results = client.search("o:texto_que_no_existe_en_ninguna_carta")
        assert results == []

    def test_search_parses_multiple_cards(self, client, monkeypatch):
        search_response = {"data": [WILHELT_JSON]}
        monkeypatch.setattr(
            client._session, "get", lambda *a, **k: FakeResponse(200, search_response)
        )
        results = client.search("t:zombie c:bg")
        assert len(results) == 1
        assert results[0].name == "Wilhelt, the Rotcleaver"
