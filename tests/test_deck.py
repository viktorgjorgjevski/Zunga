
from zunga_core.state import GameState

def test_deal_half_first_round():
    state = GameState.new_game() # we create a new game state
    state.deal_half(first_half=True) 

    # each player should have 6 cards
    for hand in state.hands:
        assert len(hand) == 6 #assert is a check. if len != 6 then pytest marks the test as failed
    
    #the center should have 4 cards to start 
    assert len(state.center_stack) == 4

    # deck size should be 24 cards left
    assert len(state.deck.cards) == 24

def test_deal_half_second_round():
    state = GameState.new_game()
    state.deal_half(first_half=True)

    for i in range(4):
        state.hands[i].clear() #clears all 4 hands
    
    state.deal_half(first_half=False)


    for hand in state.hands:
        assert len(hand) == 6

    assert len(state.center_stack) == 0
