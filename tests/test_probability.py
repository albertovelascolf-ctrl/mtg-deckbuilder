"""Tests de probability.py.

La parte de matemática pura (hypergeometric_*) se valida contra valores
conocidos del ejemplo clásico de "mazo de 99 cartas, 37 tierras, mano de
7" que se usa habitualmente en la comunidad de Commander para razonar
sobre manos iniciales.
"""

import pytest

from mtg_deckbuilder.deck import Commander, Deck
from mtg_deckbuilder.probability import (
    cards_seen_by_turn,
    hypergeometric_at_least,
    hypergeometric_at_most,
    hypergeometric_pmf,
    probability_of_cards_by_name,
    probability_of_cards_by_type,
    probability_of_lands_by_turn,
)
from tests.fixtures import FOREST, GRIZZLY_BEARS, RELENTLESS_RATS, SWAMP, WILHELT


class TestHypergeometricPmf:
    def test_known_value_99_deck_37_lands_7_cards_3_lands(self):
        # Valor verificado manualmente con math.comb: P(X=3) en mazo de 99,
        # 37 tierras, mano de 7 ≈ 0.2912 (29.1%)
        p = hypergeometric_pmf(population_size=99, success_states=37, sample_size=7, observed_successes=3)
        assert p == pytest.approx(0.2912, abs=0.001)

    def test_probabilities_sum_to_one_across_all_k(self):
        N, K, n = 99, 37, 7
        total = sum(hypergeometric_pmf(N, K, n, k) for k in range(0, n + 1))
        assert total == pytest.approx(1.0, abs=1e-9)

    def test_impossible_observed_successes_returns_zero(self):
        # No se pueden robar 10 cartas de éxito si la muestra es de 7
        assert hypergeometric_pmf(99, 37, 7, 10) == 0.0
        # No puede haber más éxitos observados que éxitos totales en el mazo
        assert hypergeometric_pmf(99, 2, 7, 5) == 0.0

    def test_zero_success_states_means_zero_probability_of_any_success(self):
        assert hypergeometric_pmf(99, 0, 7, 0) == 1.0
        assert hypergeometric_pmf(99, 0, 7, 1) == 0.0


class TestHypergeometricAtLeast:
    def test_at_least_zero_is_certain(self):
        assert hypergeometric_at_least(99, 37, 7, 0) == pytest.approx(1.0)

    def test_at_least_equals_sum_of_individual_pmfs(self):
        N, K, n = 99, 37, 7
        manual_sum = sum(hypergeometric_pmf(N, K, n, k) for k in range(2, n + 1))
        assert hypergeometric_at_least(N, K, n, 2) == pytest.approx(manual_sum)

    def test_at_least_more_than_population_max_is_zero(self):
        # No puedes tener al menos 8 tierras si solo robas 7 cartas
        assert hypergeometric_at_least(99, 37, 7, 8) == 0.0


class TestHypergeometricAtMost:
    def test_at_most_and_at_least_are_complementary(self):
        N, K, n, k = 99, 37, 7, 3
        at_least = hypergeometric_at_least(N, K, n, k + 1)
        at_most = hypergeometric_at_most(N, K, n, k)
        assert at_least + at_most == pytest.approx(1.0, abs=1e-9)


class TestCardsSeenByTurn:
    def test_turn_zero_is_just_opening_hand(self):
        assert cards_seen_by_turn(0, on_the_play=True) == 7
        assert cards_seen_by_turn(0, on_the_play=False) == 7

    def test_on_the_play_skips_first_draw(self):
        # Turno 1 en la partida (sales primero): no robas, te quedas en 7
        assert cards_seen_by_turn(1, on_the_play=True) == 7
        # Turno 2: ya robaste una vez
        assert cards_seen_by_turn(2, on_the_play=True) == 8

    def test_on_the_draw_draws_every_turn(self):
        assert cards_seen_by_turn(1, on_the_play=False) == 8
        assert cards_seen_by_turn(2, on_the_play=False) == 9


@pytest.fixture
def land_heavy_deck() -> Deck:
    """Mazo con Wilhelt + 37 tierras + 62 no-tierras (99 cartas de library)."""
    deck = Deck(name="Test", commander=Commander(primary=WILHELT))
    deck.add_card(FOREST, quantity=19)
    deck.add_card(SWAMP, quantity=18)
    deck.add_card(RELENTLESS_RATS, quantity=62)
    return deck


class TestProbabilityOfLandsByTurn:
    def test_drawable_pool_excludes_commander(self, land_heavy_deck):
        # El mazo de robo debe tener 99 cartas (sin contar a Wilhelt)
        result = probability_of_lands_by_turn(land_heavy_deck, target_lands=3, turn=0)
        assert result.population_size == 99
        assert result.success_states == 37

    def test_opening_hand_uses_sample_of_seven(self, land_heavy_deck):
        result = probability_of_lands_by_turn(land_heavy_deck, target_lands=3, turn=0)
        assert result.sample_size == 7

    def test_probability_increases_with_turn(self, land_heavy_deck):
        early = probability_of_lands_by_turn(land_heavy_deck, target_lands=4, turn=0)
        later = probability_of_lands_by_turn(land_heavy_deck, target_lands=4, turn=3, on_the_play=True)
        assert later.probability_at_least > early.probability_at_least

    def test_zero_lands_in_deck_gives_zero_probability(self):
        deck = Deck(name="No Lands", commander=Commander(primary=WILHELT))
        deck.add_card(GRIZZLY_BEARS, quantity=99)
        result = probability_of_lands_by_turn(deck, target_lands=1, turn=0)
        assert result.probability_at_least == 0.0


class TestProbabilityOfCardsByName:
    def test_matches_exact_names_case_insensitive(self, land_heavy_deck):
        land_heavy_deck.add_card(GRIZZLY_BEARS, quantity=1)

        result = probability_of_cards_by_name(
            land_heavy_deck, card_names=["grizzly bears"], target_count=1, turn=0
        )
        assert result.success_states == 1

    def test_unknown_card_name_counts_as_zero_successes(self, land_heavy_deck):
        result = probability_of_cards_by_name(
            land_heavy_deck, card_names=["Carta Que No Existe"], target_count=1, turn=0
        )
        assert result.success_states == 0
        assert result.probability_at_least == 0.0

    def test_multiple_names_combine_successes(self, land_heavy_deck):
        result = probability_of_cards_by_name(
            land_heavy_deck, card_names=["Forest", "Swamp"], target_count=1, turn=0
        )
        assert result.success_states == 37  # 19 Forest + 18 Swamp


class TestProbabilityOfCardsByType:
    def test_matches_type_line_substring(self, land_heavy_deck):
        result = probability_of_cards_by_type(
            land_heavy_deck, type_keyword="Basic Land", target_count=1, turn=0
        )
        assert result.success_states == 37

    def test_creature_type_matches_relentless_rats(self, land_heavy_deck):
        result = probability_of_cards_by_type(
            land_heavy_deck, type_keyword="Creature", target_count=1, turn=0
        )
        assert result.success_states == 62
