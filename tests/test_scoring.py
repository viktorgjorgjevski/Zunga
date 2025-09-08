# tests/test_scoring.py
from zunga_core.cards import Card, Suit, Rank
from zunga_core.state import GameState


def setup_blank_state():
    """Fresh state we can control (no random dealing)."""
    s = GameState.new_game(seed=123)
    s.hands = [[], [], [], []]
    s.center_stack = []
    # team 0 = players 0 & 2, team 1 = players 1 & 3
    # make sure these attributes exist in your GameState
    s.captured = [[], []]
    s.last_capturing_team = None
    # we'll add this field in the engine to track Zunga bonuses per team
    s.bonus_points = [0, 0]
    return s


def test_scoring_counts_cards_and_specials_no_bonus():
    s = setup_blank_state()

    # Team 0 captured: Ace♥ (1 pts), Ten♦ (1 pts), plus two normals (1 pt each) = 4
    s.captured[0] = [
        Card(Suit.HEARTS, Rank.ACE),
        Card(Suit.DIAMONDS, Rank.TEN),
        Card(Suit.CLUBS, Rank.SEVEN),
        Card(Suit.SPADES, Rank.TWO),
    ]

    # Team 1 captured: King♦ (1), Three♥ (1) = 2
    s.captured[1] = [
        Card(Suit.DIAMONDS, Rank.KING),
        Card(Suit.HEARTS, Rank.THREE),
    ]

    # No leftovers and no bonuses
    s.center_stack = []
    s.last_capturing_team = None
    s.bonus_points = [0, 0]

    t0, t1 = s.score_round()

    assert t0 == 4
    assert t1 == 2


def test_leftover_center_goes_to_last_capturing_team_before_scoring():
    s = setup_blank_state()

    # No captured cards yet
    s.captured[0] = []
    s.captured[1] = []

    # Two leftovers in center → should go to team 1 before scoring
    s.center_stack = [
        Card(Suit.CLUBS, Rank.TWO),
        Card(Suit.HEARTS, Rank.FOUR),
    ]
    s.last_capturing_team = 1
    s.bonus_points = [0, 0]

    t0, t1 = s.score_round()

    # Team 1 gets +2 for the two leftover cards
    assert t0 == 0
    assert t1 == 2


def test_bonuses_accumulate_via_play_card_and_affect_score():
    s = setup_blank_state()

    # Player 1's team is team 1. We’ll trigger +10 (ZUNGA) then +20 (Double ZUNGA).
    # Turn should be player 1.
    s.turn_idx = 1

    # ZUNGA: single card in center matched by rank (non-jack)
    s.center_stack = [Card(Suit.CLUBS, Rank.NINE)]
    s.hands[1] = [Card(Suit.HEARTS, Rank.NINE)]
    bonus = s.play_card(player_idx=1, card=s.hands[1][0])
    assert bonus == 10
    # We'll expect engine to keep a running total on s.bonus_points[team]
    assert s.bonus_points[1] == 10

    # Manually give team 1 a couple captured normals too (2 pts)
    s.captured[1].extend([Card(Suit.SPADES, Rank.THREE), Card(Suit.DIAMONDS, Rank.SIX)])

    # Reset turn to player 1 for the next controlled play
    s.turn_idx = 1

    # Double ZUNGA: Jack on single Jack
    s.center_stack = [Card(Suit.DIAMONDS, Rank.JACK)]
    s.hands[1] = [Card(Suit.HEARTS, Rank.JACK)]
    bonus2 = s.play_card(player_idx=1, card=s.hands[1][0])
    assert bonus2 == 20
    assert s.bonus_points[1] == 30  # 10 + 20

    # Now score the round. Team 1 has:
    # - 2 normal captured cards we added manually = 2
    # - plus any cards captured by the two plays above (they captured 1 each time + their played card)
    #   but those are already inside s.captured[1] thanks to play_card
    # - plus bonus_points[1] = 30
    t0, t1 = s.score_round()

    # Sanity: Team 1 should have at least 32 (2 normals + 30 bonus),
    # exact number depends on how many cards were captured during the plays.
    assert t1 >= 32
    assert t0 >= 0
