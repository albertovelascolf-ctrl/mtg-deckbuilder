"""Simulador de probabilidades basado en la distribución hipergeométrica.

Modela el "robo sin reemplazo" de cartas de un mazo: dado un mazo de N
cartas con K cartas de interés (ej. tierras), ¿cuál es la probabilidad de
obtener exactamente k, al menos k, o como mucho k, al robar n cartas?

Importante para Commander: el comandante vive en el command zone, no en
el library. El mazo que se baraja y se roba tiene `len(deck.entries)`
cartas reales (99 o 98), no las 100 de `deck.total_cards`. Este módulo
trabaja siempre sobre ese "mazo de robo" (`drawable_cards`), nunca sobre
`all_cards`.
"""

from __future__ import annotations

from dataclasses import dataclass
from math import comb

from mtg_deckbuilder.deck import CardData, Deck

OPENING_HAND_SIZE = 7


def hypergeometric_pmf(
    population_size: int, success_states: int, sample_size: int, observed_successes: int
) -> float:
    """P(X = k): probabilidad de obtener exactamente `observed_successes`
    cartas de interés al robar `sample_size` cartas de un mazo de
    `population_size` con `success_states` cartas de interés.

    Fórmula: C(K, k) * C(N-K, n-k) / C(N, n)
    """
    N, K, n, k = population_size, success_states, sample_size, observed_successes

    if k < 0 or k > n or k > K:
        return 0.0
    if n - k > N - K:
        return 0.0

    return comb(K, k) * comb(N - K, n - k) / comb(N, n)


def hypergeometric_at_least(
    population_size: int, success_states: int, sample_size: int, minimum_successes: int
) -> float:
    """P(X >= k): probabilidad de obtener al menos `minimum_successes`
    cartas de interés. Es más útil que P(X = k) para la mayoría de
    preguntas reales ("¿al menos 3 tierras?", no "¿exactamente 3?")."""
    N, K, n = population_size, success_states, sample_size
    max_possible = min(K, n)
    return sum(
        hypergeometric_pmf(N, K, n, k) for k in range(minimum_successes, max_possible + 1)
    )


def hypergeometric_at_most(
    population_size: int, success_states: int, sample_size: int, maximum_successes: int
) -> float:
    """P(X <= k): complementaria de `hypergeometric_at_least` para el
    caso "como mucho k" (ej. probabilidad de mazo lento, 0-1 tierras)."""
    N, K, n = population_size, success_states, sample_size
    return sum(
        hypergeometric_pmf(N, K, n, k) for k in range(0, min(maximum_successes, n) + 1)
    )


@dataclass(frozen=True)
class DrawProbabilityResult:
    """Resultado de una consulta de probabilidad sobre un mazo concreto."""

    population_size: int      # cartas en el mazo de robo (library)
    success_states: int       # cartas de interés en ese mazo
    sample_size: int          # cartas vistas (mano inicial + robos)
    target: int                # umbral consultado
    probability_at_least: float
    probability_exactly: float


def cards_seen_by_turn(turn: int, *, on_the_play: bool) -> int:
    """Cartas totales vistas al llegar al turno `turn` (mano inicial + robos).

    on_the_play=True: no se roba en el turno 1 (se empieza la partida).
    on_the_play=False (on the draw): se roba también en el turno 1.

    turn=0 se interpreta como "solo la mano inicial, antes de robar nada".
    """
    if turn <= 0:
        return OPENING_HAND_SIZE
    draws = turn if not on_the_play else turn - 1
    return OPENING_HAND_SIZE + max(draws, 0)


def _drawable_cards(deck: Deck) -> list[CardData]:
    """Las cartas del library real: NO incluye el/los comandante(s), que
    viven en el command zone y no se barajan en el mazo."""
    return [entry.card for entry in deck.entries.values() for _ in range(entry.quantity)]


def probability_of_lands_by_turn(
    deck: Deck,
    target_lands: int,
    turn: int = 0,
    on_the_play: bool = True,
) -> DrawProbabilityResult:
    """Probabilidad de tener al menos `target_lands` tierras al turno dado
    (turn=0 = solo mano inicial de 7)."""
    drawable = _drawable_cards(deck)
    population = len(drawable)
    lands_in_deck = sum(1 for c in drawable if c.is_land)
    sample = cards_seen_by_turn(turn, on_the_play=on_the_play)

    return DrawProbabilityResult(
        population_size=population,
        success_states=lands_in_deck,
        sample_size=sample,
        target=target_lands,
        probability_at_least=hypergeometric_at_least(
            population, lands_in_deck, sample, target_lands
        ),
        probability_exactly=hypergeometric_pmf(population, lands_in_deck, sample, target_lands),
    )


def probability_of_cards_by_name(
    deck: Deck,
    card_names: list[str],
    target_count: int = 1,
    turn: int = 0,
    on_the_play: bool = True,
) -> DrawProbabilityResult:
    """Probabilidad de tener al menos `target_count` cartas de un grupo
    definido por nombre exacto (case-insensitive), ej. tus 3 tutores.

    Cartas en `card_names` que no estén en el mazo se ignoran silenciosamente
    (no suman al recuento, pero no rompen el cálculo); útil si el usuario
    teclea mal un nombre, aunque conviene avisar en la capa de presentación.
    """
    drawable = _drawable_cards(deck)
    population = len(drawable)
    target_names_lower = {n.lower() for n in card_names}
    matching = sum(1 for c in drawable if c.name.lower() in target_names_lower)
    sample = cards_seen_by_turn(turn, on_the_play=on_the_play)

    return DrawProbabilityResult(
        population_size=population,
        success_states=matching,
        sample_size=sample,
        target=target_count,
        probability_at_least=hypergeometric_at_least(
            population, matching, sample, target_count
        ),
        probability_exactly=hypergeometric_pmf(population, matching, sample, target_count),
    )


def probability_of_cards_by_type(
    deck: Deck,
    type_keyword: str,
    target_count: int = 1,
    turn: int = 0,
    on_the_play: bool = True,
) -> DrawProbabilityResult:
    """Probabilidad de tener al menos `target_count` cartas cuyo type_line
    contenga `type_keyword` (ej. 'Creature', 'Artifact', 'Instant').
    Case-insensitive."""
    drawable = _drawable_cards(deck)
    population = len(drawable)
    keyword_lower = type_keyword.lower()
    matching = sum(1 for c in drawable if keyword_lower in c.type_line.lower())
    sample = cards_seen_by_turn(turn, on_the_play=on_the_play)

    return DrawProbabilityResult(
        population_size=population,
        success_states=matching,
        sample_size=sample,
        target=target_count,
        probability_at_least=hypergeometric_at_least(
            population, matching, sample, target_count
        ),
        probability_exactly=hypergeometric_pmf(population, matching, sample, target_count),
    )
