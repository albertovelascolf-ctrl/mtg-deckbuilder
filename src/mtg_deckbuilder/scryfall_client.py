"""Cliente HTTP para la API de Scryfall.

Responsabilidades:
- Hacer las peticiones respetando las normas de uso de Scryfall (User-Agent,
  rate limit razonable).
- Cachear respuestas en disco para no repetir llamadas innecesarias.
- Convertir el JSON crudo de Scryfall en instancias de `CardData`.

No conoce nada del modelo de mazo (Deck/Commander): solo sabe hablar con
la API y devolver `CardData`.
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any, Optional

import requests

from mtg_deckbuilder.deck import CardData, Color

SCRYFALL_BASE_URL = "https://api.scryfall.com"

# Scryfall pide explícitamente un User-Agent que identifique la app, no el
# por defecto de requests/urllib.
USER_AGENT = "mtg-deckbuilder/0.1 (proyecto personal)"

# Scryfall no fija un límite duro documentado, pero recomienda no superar
# ~10 req/s y dejar 50-100ms entre llamadas para no saturar su servicio.
MIN_DELAY_BETWEEN_REQUESTS = 0.1  # segundos


class ScryfallError(Exception):
    """Error de comunicación con la API o carta no encontrada."""


class ScryfallClient:
    def __init__(
        self,
        cache_dir: Optional[Path] = None,
        cache_ttl_seconds: int = 60 * 60 * 24 * 7,  # 7 días: los datos de carta apenas cambian
    ) -> None:
        self.cache_dir = cache_dir or Path(".scryfall_cache")
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.cache_ttl_seconds = cache_ttl_seconds
        self._session = requests.Session()
        self._session.headers.update(
            {"User-Agent": USER_AGENT, "Accept": "application/json"}
        )
        self._last_request_time = 0.0

    # ------------------------------------------------------------------
    # Infra: rate limiting y caché
    # ------------------------------------------------------------------

    def _throttle(self) -> None:
        elapsed = time.monotonic() - self._last_request_time
        if elapsed < MIN_DELAY_BETWEEN_REQUESTS:
            time.sleep(MIN_DELAY_BETWEEN_REQUESTS - elapsed)

    def _cache_path(self, cache_key: str) -> Path:
        # Sanitizamos el cache_key para que sea un nombre de archivo válido
        safe_key = "".join(c if c.isalnum() else "_" for c in cache_key.lower())
        return self.cache_dir / f"{safe_key}.json"

    def _read_cache(self, cache_key: str) -> Optional[dict[str, Any]]:
        path = self._cache_path(cache_key)
        if not path.exists():
            return None
        age = time.time() - path.stat().st_mtime
        if age > self.cache_ttl_seconds:
            return None
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return None

    def _write_cache(self, cache_key: str, data: dict[str, Any]) -> None:
        path = self._cache_path(cache_key)
        try:
            path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        except OSError:
            pass  # Si falla la escritura de caché, no es crítico

    def _get(self, path: str, params: Optional[dict[str, str]] = None) -> dict[str, Any]:
        cache_key = f"{path}?{params}" if params else path
        cached = self._read_cache(cache_key)
        if cached is not None:
            return cached

        self._throttle()
        response = self._session.get(f"{SCRYFALL_BASE_URL}{path}", params=params)
        self._last_request_time = time.monotonic()

        if response.status_code == 404:
            body = response.json() if response.content else {}
            raise ScryfallError(body.get("details", "Carta no encontrada"))
        response.raise_for_status()

        data = response.json()
        self._write_cache(cache_key, data)
        return data

    # ------------------------------------------------------------------
    # Mapeo JSON de Scryfall -> CardData
    # ------------------------------------------------------------------

    @staticmethod
    def _parse_colors(raw: list[str]) -> frozenset[Color]:
        return frozenset(Color(c) for c in raw)

    @staticmethod
    def _extract_oracle_text(raw: dict[str, Any]) -> str:
        """Cartas de doble cara (transform, MDFC) no tienen oracle_text en
        el nivel raíz: el texto vive en card_faces. Concatenamos ambas caras
        para que la detección de 'Partner with X' / 'Choose a Background'
        siga funcionando independientemente del layout de la carta."""
        if "oracle_text" in raw and raw["oracle_text"]:
            return raw["oracle_text"]
        faces = raw.get("card_faces", [])
        return "\n".join(face.get("oracle_text", "") for face in faces)

    @staticmethod
    def _extract_mana_cost(raw: dict[str, Any]) -> str:
        if raw.get("mana_cost"):
            return raw["mana_cost"]
        faces = raw.get("card_faces", [])
        # Para cartas con dos caras, el coste relevante suele ser el de la
        # cara frontal (la segunda cara de un transform normalmente no
        # tiene coste propio).
        if faces:
            return faces[0].get("mana_cost", "")
        return ""

    @staticmethod
    def _extract_image_url(raw: dict[str, Any]) -> str:
        """Tamaño 'normal' (488x680 JPG): buen balance para mostrar en una
        GUI sin sobrecargar la red. Cartas de doble cara no tienen
        `image_uris` en el nivel raíz: se usa la imagen de la cara frontal.
        Si Scryfall todavía no tiene imagen para la carta (raro, solo pasa
        en spoilers muy recientes), se devuelve cadena vacía."""
        image_uris = raw.get("image_uris")
        if image_uris:
            return image_uris.get("normal", "")
        faces = raw.get("card_faces", [])
        if faces and faces[0].get("image_uris"):
            return faces[0]["image_uris"].get("normal", "")
        return ""

    def _to_card_data(self, raw: dict[str, Any]) -> CardData:
        # color_identity siempre está en el nivel raíz, incluso para cartas
        # de doble cara: Scryfall ya la calcula combinando ambas caras.
        color_identity = self._parse_colors(raw.get("color_identity", []))

        # colors, en cambio, puede faltar en el nivel raíz para cartas de
        # doble cara (layout "transform", "modal_dfc", etc.).
        if "colors" in raw:
            colors = self._parse_colors(raw["colors"])
        else:
            faces = raw.get("card_faces", [])
            combined: set[Color] = set()
            for face in faces:
                combined |= set(self._parse_colors(face.get("colors", [])))
            colors = frozenset(combined)

        return CardData(
            scryfall_id=raw["id"],
            name=raw["name"],
            mana_cost=self._extract_mana_cost(raw),
            cmc=raw.get("cmc", 0.0),
            type_line=raw.get("type_line", ""),
            colors=colors,
            color_identity=color_identity,
            oracle_text=self._extract_oracle_text(raw),
            is_basic_land=raw.get("type_line", "").startswith("Basic Land"),
            image_url=self._extract_image_url(raw),
        )

    # ------------------------------------------------------------------
    # API pública
    # ------------------------------------------------------------------

    def get_card_by_name(self, name: str, *, fuzzy: bool = True) -> CardData:
        """Busca una carta por nombre exacto o aproximado.

        fuzzy=True (por defecto) tolera errores tipográficos y nombres
        parciales, ej. 'wilhelt' encuentra 'Wilhelt, the Rotcleaver'.
        fuzzy=False exige coincidencia exacta del nombre.
        """
        param_name = "fuzzy" if fuzzy else "exact"
        raw = self._get("/cards/named", params={param_name: name})
        return self._to_card_data(raw)

    def search(self, query: str, *, order: str = "name") -> list[CardData]:
        """Búsqueda avanzada usando la sintaxis de Scryfall, ej:
        'c:blue t:instant cmc<=2' o 'o:"draw a card" -t:land'.

        Devuelve solo la primera página (hasta 175 cartas), suficiente
        para construir un mazo. No sigue paginación automáticamente.
        """
        try:
            raw = self._get("/cards/search", params={"q": query, "order": order})
        except ScryfallError:
            return []  # Sin resultados: Scryfall devuelve 404 si la búsqueda no encuentra nada
        return [self._to_card_data(card) for card in raw.get("data", [])]

    def get_random_card(self, query: Optional[str] = None) -> CardData:
        """Carta aleatoria, opcionalmente filtrada por una query."""
        params = {"q": query} if query else None
        raw = self._get("/cards/random", params=params)
        return self._to_card_data(raw)
