"""Páginas de la interfaz Streamlit.

Cada `render_*` es autocontenida y llama a las mismas `cli.action_*` que
usa la CLI, así que el comportamiento (qué se valida, qué se guarda)
es idéntico entre ambas interfaces.
"""

from __future__ import annotations

import streamlit as st

from mtg_deckbuilder import cli
from mtg_deckbuilder.scryfall_client import ScryfallClient, ScryfallError


def render_my_decks(client: ScryfallClient) -> None:
    st.header("Mis mazos")

    decks = cli.action_list_decks()

    if not decks:
        st.info("Todavía no has creado ningún mazo. Crea el primero aquí abajo.")
    else:
        st.subheader("Mazos guardados")
        for name in decks:
            try:
                deck_preview = cli.action_show(name)
            except FileNotFoundError:
                deck_preview = None

            col_img, col_info, col_action = st.columns([1, 4, 1])
            with col_img:
                if deck_preview and deck_preview.commander.primary.image_url:
                    st.image(deck_preview.commander.primary.image_url, width=80)
            with col_info:
                st.write(f"**{name}**")
                if deck_preview:
                    st.caption(deck_preview.commander.display_name)
            with col_action:
                if st.button("Abrir", key=f"open_{name}"):
                    st.session_state.selected_deck = name
                    st.success(f"Mazo '{name}' seleccionado. Ve a 'Editar mazo'.")

    st.divider()
    st.subheader("Crear mazo nuevo")

    with st.form("new_deck_form"):
        deck_name = st.text_input("Nombre del mazo")
        commander_name = st.text_input(
            "Comandante", placeholder="Ej: Wilhelt, the Rotcleaver"
        )
        secondary_name = st.text_input(
            "Segundo comandante (Partner/Background, opcional)",
            placeholder="Ej: Tymna the Weaver",
        )
        submitted = st.form_submit_button("Crear mazo")

    if submitted:
        if not deck_name or not commander_name:
            st.error("El nombre del mazo y el comandante son obligatorios.")
        elif deck_name in decks:
            st.error(f"Ya existe un mazo llamado '{deck_name}'.")
        else:
            try:
                with st.spinner(f"Buscando '{commander_name}' en Scryfall..."):
                    deck = cli.action_new_deck(
                        client, deck_name, commander_name, secondary_name or None
                    )
                st.session_state.selected_deck = deck.name
                st.success(
                    f"Mazo '{deck.name}' creado con comandante {deck.commander.display_name}."
                )
                st.rerun()
            except (ScryfallError, ValueError) as e:
                st.error(f"Error: {e}")


def render_edit_deck(client: ScryfallClient) -> None:
    st.header("Editar mazo")

    decks = cli.action_list_decks()
    if not decks:
        st.info("Todavía no hay mazos. Crea uno en 'Mis mazos'.")
        return

    default_index = 0
    if st.session_state.selected_deck in decks:
        default_index = decks.index(st.session_state.selected_deck)

    deck_name = st.selectbox("Mazo", options=decks, index=default_index)
    st.session_state.selected_deck = deck_name

    try:
        deck = cli.action_show(deck_name)
    except FileNotFoundError:
        st.error(f"No se pudo cargar el mazo '{deck_name}'.")
        return

    col_left, col_right = st.columns([1, 1])

    with col_left:
        st.subheader("Añadir carta")
        with st.form("add_card_form", clear_on_submit=True):
            add_name = st.text_input("Nombre de la carta", key="add_card_name")
            add_qty = st.number_input("Cantidad", min_value=1, value=1, step=1, key="add_qty")
            add_submitted = st.form_submit_button("Añadir")

        if add_submitted and add_name:
            try:
                with st.spinner(f"Buscando '{add_name}'..."):
                    cli.action_add_card(client, deck_name, add_name, int(add_qty))
                st.success(f"Añadida(s) {int(add_qty)}x '{add_name}'.")
                st.rerun()
            except ScryfallError as e:
                st.error(f"No se encontró la carta: {e}")

    with col_right:
        st.subheader("Quitar carta")
        existing_names = sorted({e.card.name for e in deck.entries.values()})
        if existing_names:
            with st.form("remove_card_form"):
                remove_name = st.selectbox("Carta", options=existing_names, key="remove_card_name")
                remove_qty = st.number_input(
                    "Cantidad", min_value=1, value=1, step=1, key="remove_qty"
                )
                remove_submitted = st.form_submit_button("Quitar")

            if remove_submitted:
                try:
                    cli.action_remove_card(deck_name, remove_name, int(remove_qty))
                    st.success(f"Quitada(s) {int(remove_qty)}x '{remove_name}'.")
                    st.rerun()
                except ValueError as e:
                    st.error(f"Error: {e}")
        else:
            st.caption("El mazo todavía no tiene cartas aparte del comandante.")

    st.divider()
    _render_import_section(client, deck_name)

    st.divider()
    _render_deck_summary(deck)


def _render_import_section(client: ScryfallClient, deck_name: str) -> None:
    st.subheader("Importar lista de cartas")
    st.caption(
        "Pega una carta por línea. Admite con o sin cantidad: "
        "'Lightning Bolt', '2 Lightning Bolt' o '2x Lightning Bolt'. "
        "Las líneas que empiecen por // o # se ignoran."
    )

    with st.form("import_list_form", clear_on_submit=True):
        list_text = st.text_area(
            "Lista de cartas",
            height=180,
            placeholder="Sol Ring\n2x Forest\n17 Swamp\n// comentario opcional",
            key="import_list_text",
        )
        import_submitted = st.form_submit_button("Importar")

    if import_submitted:
        if not list_text.strip():
            st.warning("La lista está vacía.")
            return

        with st.spinner("Buscando cartas en Scryfall..."):
            deck, result = cli.action_import_card_list(client, deck_name, list_text)

        if result.added:
            st.success(f"Añadidas {result.total_added} cartas en total.")
            with st.expander(f"Ver detalle de líneas importadas ({len(result.added)})"):
                for qty, name in result.added:
                    st.write(f"  {qty}x {name}")

        if result.has_failures:
            st.error(f"{len(result.failed)} línea(s) no se pudieron importar:")
            for raw_line, reason in result.failed:
                st.write(f"  '{raw_line}' → {reason}")

        if result.added:
            st.rerun()


def _render_deck_summary(deck) -> None:
    from mtg_deckbuilder.deck import Deck

    st.subheader(f"Resumen: {deck.name}")

    col_img, col_meta = st.columns([1, 3])
    with col_img:
        if deck.commander.primary.image_url:
            st.image(deck.commander.primary.image_url, width=180)
    with col_meta:
        st.metric("Comandante", deck.commander.display_name)
        st.metric(
            "Identidad de color",
            ", ".join(c.value for c in deck.commander.color_identity) or "Incoloro",
        )
        st.metric("Cartas", f"{deck.total_cards}/{Deck.MAX_SIZE}")

    if deck.commander.secondary and deck.commander.secondary.image_url:
        st.image(deck.commander.secondary.image_url, width=180)

    if not deck.entries:
        st.caption("El mazo todavía no tiene cartas en el library.")
        return

    view_mode = st.radio(
        "Vista", options=["Galería", "Tabla"], horizontal=True, key="deck_view_mode"
    )

    sorted_entries = sorted(deck.entries.values(), key=lambda e: e.card.name)

    if view_mode == "Galería":
        CARDS_PER_ROW = 6
        for row_start in range(0, len(sorted_entries), CARDS_PER_ROW):
            row_entries = sorted_entries[row_start : row_start + CARDS_PER_ROW]
            cols = st.columns(CARDS_PER_ROW)
            for col, entry in zip(cols, row_entries):
                with col:
                    if entry.card.image_url:
                        st.image(entry.card.image_url, use_container_width=True)
                    else:
                        st.caption("(sin imagen)")
                    qty_label = f"{entry.quantity}x " if entry.quantity > 1 else ""
                    # Contenedor de altura fija: así un nombre de dos líneas
                    # no desplaza hacia abajo la fila siguiente, ya que todas
                    # las celdas de la fila ocupan el mismo alto sin importar
                    # cuántas líneas necesite el nombre.
                    with st.container(height=50, border=False):
                        st.caption(f"{qty_label}{entry.card.name}")
    else:
        rows = [
            {
                "Cantidad": entry.quantity,
                "Carta": entry.card.name,
                "Coste": entry.card.mana_cost or "—",
                "CMC": entry.card.cmc,
                "Tipo": entry.card.type_line,
            }
            for entry in sorted_entries
        ]
        st.dataframe(rows, use_container_width=True, hide_index=True)

    non_land_cmcs = [
        entry.card.cmc
        for entry in deck.entries.values()
        if not entry.card.is_land
        for _ in range(entry.quantity)
    ]
    if non_land_cmcs:
        st.caption("Curva de maná (cartas no-tierra)")
        from collections import Counter

        counts = Counter(int(cmc) for cmc in non_land_cmcs)
        chart_data = {str(cmc): counts.get(cmc, 0) for cmc in range(0, max(counts) + 1)}
        st.bar_chart(chart_data)


def render_validate() -> None:
    st.header("Validar mazo")

    decks = cli.action_list_decks()
    if not decks:
        st.info("Todavía no hay mazos. Crea uno en 'Mis mazos'.")
        return

    default_index = 0
    if st.session_state.selected_deck in decks:
        default_index = decks.index(st.session_state.selected_deck)

    deck_name = st.selectbox("Mazo", options=decks, index=default_index, key="validate_deck_select")
    st.session_state.selected_deck = deck_name

    try:
        deck, report = cli.action_validate(deck_name)
    except FileNotFoundError:
        st.error(f"No se pudo cargar el mazo '{deck_name}'.")
        return

    if report.is_legal:
        if report.warnings:
            st.warning("✅ Mazo legal, con algunos avisos a revisar.")
        else:
            st.success("✅ Mazo legal, sin observaciones.")
    else:
        st.error("❌ Mazo NO legal.")

    if report.errors:
        st.subheader("Errores")
        for issue in report.errors:
            st.write(f"🔴 {issue.message}")

    if report.warnings:
        st.subheader("Avisos")
        for issue in report.warnings:
            st.write(f"🟡 {issue.message}")


def render_probability() -> None:
    st.header("Probabilidades de robo")

    decks = cli.action_list_decks()
    if not decks:
        st.info("Todavía no hay mazos. Crea uno en 'Mis mazos'.")
        return

    default_index = 0
    if st.session_state.selected_deck in decks:
        default_index = decks.index(st.session_state.selected_deck)

    deck_name = st.selectbox("Mazo", options=decks, index=default_index, key="prob_deck_select")
    st.session_state.selected_deck = deck_name

    mode = st.radio(
        "¿Qué quieres calcular?",
        options=["Tierras", "Cartas por nombre", "Cartas por tipo"],
        horizontal=True,
    )

    col1, col2, col3 = st.columns(3)
    with col1:
        target = st.number_input("Cantidad mínima objetivo", min_value=1, value=3, step=1)
    with col2:
        turn = st.number_input(
            "Turno (0 = mano inicial)", min_value=0, value=0, step=1
        )
    with col3:
        on_the_play = st.radio("¿Vas primero?", options=["Sí", "No"], horizontal=True) == "Sí"

    try:
        if mode == "Tierras":
            deck, result = cli.action_probability_lands(deck_name, int(target), int(turn), on_the_play)
            label = "tierras"

        elif mode == "Cartas por nombre":
            names_raw = st.text_input(
                "Nombres de las cartas, separados por comas",
                placeholder="Ej: Demonic Tutor, Vampiric Tutor",
            )
            if not names_raw.strip():
                st.caption("Escribe al menos un nombre de carta para calcular.")
                return
            card_names = [n.strip() for n in names_raw.split(",") if n.strip()]
            deck, result = cli.action_probability_by_name(
                deck_name, card_names, int(target), int(turn), on_the_play
            )
            label = ", ".join(card_names) if len(card_names) <= 3 else f"{len(card_names)} cartas elegidas"

        else:  # Cartas por tipo
            type_keyword = st.text_input(
                "Tipo a buscar", placeholder="Ej: Creature, Artifact, Instant"
            )
            if not type_keyword.strip():
                st.caption("Escribe un tipo de carta para calcular.")
                return
            deck, result = cli.action_probability_by_type(
                deck_name, type_keyword, int(target), int(turn), on_the_play
            )
            label = f"cartas de tipo '{type_keyword}'"

    except FileNotFoundError:
        st.error(f"No se pudo cargar el mazo '{deck_name}'.")
        return

    st.divider()
    momento = "en la mano inicial" if turn <= 0 else f"al turno {int(turn)}"
    st.subheader(f"Probabilidad de {label} {momento}")

    m1, m2, m3 = st.columns(3)
    m1.metric("Mazo de robo", f"{result.population_size} cartas")
    m2.metric("Cartas de interés", result.success_states)
    m3.metric("Cartas vistas", result.sample_size)

    p1, p2 = st.columns(2)
    p1.metric(f"P(al menos {result.target})", f"{result.probability_at_least:.1%}")
    p2.metric(f"P(exactamente {result.target})", f"{result.probability_exactly:.1%}")

    if result.success_states == 0:
        st.warning(
            "No se encontró ninguna carta de interés en el mazo "
            "(revisa el nombre/tipo, o si todavía no las has añadido)."
        )
