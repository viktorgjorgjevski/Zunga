# tests/test_play.py
import pytest

from zunga_core.cards import Card, Rank, Suit
from zunga_core.state import GameState

def setup_simple_state():
    """Fresh state with empty hands/stack/deck we can populate for deterministic cases."""
    s = GameState.new_game(seed=123)
    # clear any dealt cards for controlled tests
    s.hands = [[], [], [], []]
    s.center_stack = []
    s.captured = [[], []]  # team 0 (players 0,2), team 1 (players 1,3)
    s.dealer_idx = 0
    s.turn_idx = 1  # player to the right (1) starts in these tests
    return s


def test_play_non_matching_card_adds_to_center_and_turn_advances():
    s = setup_simple_state()
    s.hands[1] = [Card(Suit.HEARTS, Rank.FIVE)]
    s.play_card(player_idx=1, card=s.hands[1][0])

    assert len(s.center_stack) == 1
    assert s.center_stack[-1].rank == Rank.FIVE
    assert s.turn_idx == 2  # advances to next player


def test_match_by_rank_captures_stack_no_bonus():
    s = setup_simple_state()
    s.center_stack = [
        Card(Suit.CLUBS, Rank.FIVE),   # any card under
        Card(Suit.CLUBS, Rank.SEVEN),  # top card (rank to match)
    ]
    s.hands[1] = [Card(Suit.HEARTS, Rank.SEVEN)]
    bonus = s.play_card(player_idx=1, card=s.hands[1][0])

    # stack captured by team of player 1 (team 1: players 1 & 3)
    assert s.center_stack == []
    assert len(s.captured[1]) == 3  # the original 1 + the played card
    assert bonus == 0
    assert s.last_capturing_team == 1
    assert s.turn_idx == 2  # next player still goes


def test_jack_always_captures_no_bonus_when_stack_has_many():
    s = setup_simple_state()
    s.center_stack = [
        Card(Suit.CLUBS, Rank.FIVE),
        Card(Suit.DIAMONDS, Rank.TEN),
    ]
    s.hands[1] = [Card(Suit.SPADES, Rank.JACK)]
    bonus = s.play_card(player_idx=1, card=s.hands[1][0])

    assert s.center_stack == []
    assert len(s.captured[1]) == 3  # two in center + jack played
    assert bonus == 0
    assert s.last_capturing_team == 1


def test_zunga_single_card_match_bonus_10():
    s = setup_simple_state()
    s.center_stack = [Card(Suit.CLUBS, Rank.NINE)]
    s.hands[1] = [Card(Suit.HEARTS, Rank.NINE)]
    bonus = s.play_card(player_idx=1, card=s.hands[1][0])

    assert s.center_stack == []
    assert len(s.captured[1]) == 2
    assert bonus == 10


def test_double_zunga_jack_on_single_jack_bonus_20():
    s = setup_simple_state()
    s.center_stack = [Card(Suit.DIAMONDS, Rank.JACK)]
    s.hands[1] = [Card(Suit.HEARTS, Rank.JACK)]
    bonus = s.play_card(player_idx=1, card=s.hands[1][0])

    assert s.center_stack == []
    assert len(s.captured[1]) == 2
    assert bonus == 20


def test_cannot_play_out_of_turn_or_card_not_in_hand():
    s = setup_simple_state()
    s.hands[1] = [Card(Suit.HEARTS, Rank.FOUR)]

    # wrong player
    with pytest.raises(ValueError):
        s.play_card(player_idx=0, card=Card(Suit.HEARTS, Rank.FOUR))

    # right player but wrong card (not in hand)
    with pytest.raises(ValueError):
        s.play_card(player_idx=1, card=Card(Suit.SPADES, Rank.FOUR))
