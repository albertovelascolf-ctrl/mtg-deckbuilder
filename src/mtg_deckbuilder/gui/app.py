"""Punto de entrada de la interfaz gráfica (Streamlit).

Lanzar con:
    streamlit run src/mtg_deckbuilder/gui/app.py

Para acceder también desde el móvil en la misma red local:
    streamlit run src/mtg_deckbuilder/gui/app.py --server.address 0.0.0.0

Esta app es solo una capa de presentación: toda la lógica real vive en
`cli.action_*` (reutilizada tal cual de la CLI) y en los módulos de
dominio (deck, scryfall_client, validators, probability, storage). No se
duplica ninguna regla de negocio aquí.
"""

from __future__ import annotations

import streamlit as st

from mtg_deckbuilder.gui import pages
from mtg_deckbuilder.scryfall_client import ScryfallClient

st.set_page_config(
    page_title="MTG Deckbuilder",
    page_icon="🃏",
    layout="wide",
)


@st.cache_resource
def get_scryfall_client() -> ScryfallClient:
    """Una sola instancia de cliente (y por tanto una sola caché en disco)
    compartida entre recargas de la app."""
    return ScryfallClient()


def main() -> None:
    client = get_scryfall_client()

    if "selected_deck" not in st.session_state:
        st.session_state.selected_deck = None

    st.sidebar.title("🃏 MTG Deckbuilder")
    st.sidebar.caption("Commander/EDH · datos de Scryfall")

    page = st.sidebar.radio(
        "Navegación",
        options=["Mis mazos", "Editar mazo", "Validar", "Probabilidades"],
        label_visibility="collapsed",
    )

    if st.session_state.selected_deck:
        st.sidebar.divider()
        st.sidebar.caption(f"Mazo activo: **{st.session_state.selected_deck}**")

    if page == "Mis mazos":
        pages.render_my_decks(client)
    elif page == "Editar mazo":
        pages.render_edit_deck(client)
    elif page == "Validar":
        pages.render_validate()
    elif page == "Probabilidades":
        pages.render_probability()


if __name__ == "__main__":
    main()
