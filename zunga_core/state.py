from __future__ import annotations # tells python to store type hints as plain strings instead of evaluating them right away
#why is this important?: lets me type hints like Deck and Card even if those classes are in other files

from dataclasses import dataclass, field

from enum import Enum
#creates a fixed set of constants. way safer than strings because python will complain if they arent the same
from typing import List, Optional

from zunga_core.cards import Card
from zunga_core.deck import Deck

class GamePhase(Enum):
    FIRST_HALF = "FIRST_HALF"
    SECOND_HALF = "SECOND_HALF"
    ROUND_END = "ROUND_END"


#what is an @dataclass ?
# sits at the top of a class to generate things such as:
# __init__(...) -this takes each field as an argument
# __repr__ -used for nice printing
#__eq__ - to compare instances by field values
#the basic idea is that I describe the data and python will write the constructor for me
@dataclass
class GameState:
    deck: Deck
    # a list of 4 hands, and each hand is a list of Card
    hands: List[List[Card]] = field(default_factory=lambda: [[], [], [], []]) # default_factory: calls the functuin each time a new gamestate is created. gives a fresh seperate list
    #if we used =[] instead, every gamestate would share the same list, and that would cause a bug
    # Lambda helps us return FOUR empty lists
    center_stack: List[Card] = field(default_factory=list) #empties center for each new gamestate
    dealer_idx: int = 0
    turn_idx: Optional[int] = None
    phase: GamePhase = GamePhase.FIRST_HALF #starting phase
    history: List[str] = field(default_factory=list)


    @classmethod
    def new_game(cls, seed: int | None = None) -> "GameState":
        #cls means this is prob a class method, so it gets the class itself passed in, not an object
        # seed is just a type hint that means int or NONE
        # the | just means union.
        # Basically it's saying, seed should be a number, but if its not, it doesnt matter
        #the -> is a return type for the seed hint. basically it means that this function will return a GameState object
        # all together it means: Define a class method called new_game. it takes an optional seed(number or nothing). when called, it will return a gamestate object
        state = cls(deck=Deck(seed=seed))
        state.phase = GamePhase.FIRST_HALF
        state.dealer_idx = 0
        state.turn_idx = None
        state.history.append("new_game")
        return state
    
    def deal_half(self, first_half: bool) -> None:
        if first_half:
            self._deal_to_players(cards_each=6)
            self.center_stack = [self.deck.draw() for _ in range (4)]
            self.phase = GamePhase.FIRST_HALF
        else:
            # hand from first half Must be played out
            assert all(len(hand) ==0 for hand in self.hands), (
                "Second half deal requires all hands to be empty. "
                f"Hands sizes: {[len(h) for h in self.hands]}"
            )
            self._deal_to_players(cards_each=6)
            self.center_stack = []
            self.phase = GamePhase.SECOND_HALF


        self.turn_idx = (self.dealer_idx + 3) % 4
        self.history.append(f"deal_half(first_half={first_half})")
    

    #helper
    def _deal_to_players(self, cards_each: int) -> None:
        # batch-deal: 6 to each player (ordering doesn’t matter for tests)
        for p in range(4):
            for _ in range(cards_each):
                self.hands[p].append(self.deck.draw())