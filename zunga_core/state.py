from __future__ import annotations # tells python to store type hints as plain strings instead of evaluating them right away
#why is this important?: lets me type hints like Deck and Card even if those classes are in other files

from dataclasses import dataclass, field

from enum import Enum
#creates a fixed set of constants. way safer than strings because python will complain if they arent the same
from typing import List, Optional, Tuple, Dict, Any

from zunga_core.cards import Card, Rank, Suit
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
    hands: List[List[Card]] = field(default_factory=lambda: [[], [], [], []]) # default_factory: calls the function each time a new gamestate is created. gives a fresh seperate list
    #if we used =[] instead, every gamestate would share the same list, and that would cause a bug
    # Lambda helps us return FOUR empty lists
    center_stack: List[Card] = field(default_factory=list) #empties center for each new gamestate
    dealer_idx: int = 0
    turn_idx: Optional[int] = None
    phase: GamePhase = GamePhase.FIRST_HALF #starting phase
    history: List[str] = field(default_factory=list)

    captured: List[List[Card]] = field(default_factory=lambda: [[], []])  # team 0, team 1
    last_capturing_team: Optional[int] = None  # 0 or 1
    bonus_points: List[int] = field(default_factory=lambda: [0, 0])



    @classmethod
    def new_game(cls, seed: int | None = None, dealer_idx: int = 0) -> "GameState":
        #cls means this is prob a class method, so it gets the class itself passed in, not an object
        # seed is just a type hint that means int or NONE
        # the | just means union.
        # Basically it's saying, seed should be a number, but if its not, it doesnt matter
        #the -> is a return type for the seed hint. basically it means that this function will return a GameState object
        # all together it means: Define a class method called new_game. it takes an optional seed(number or nothing). when called, it will return a gamestate object
        state = cls(deck=Deck(seed=seed))
        state.phase = GamePhase.FIRST_HALF
        state.dealer_idx = dealer_idx
        state.turn_idx = None
        state.history.append(f"new_game (dealer={dealer_idx})")
        return state
    
    def deal_half(self, first_half: bool) -> None:
        if first_half:
        # Always reset the deck and clear previous hands for a new first half
            self.deck = Deck()
            self.hands = [[], [], [], []]

            self._deal_to_players(cards_each=6)
            self.center_stack = [self.deck.draw() for _ in range(4)]
            self.phase = GamePhase.FIRST_HALF
            self.turn_idx = (self.dealer_idx + 1) % 4
        else:
            # Hand from first half must be played out
            assert all(len(hand) == 0 for hand in self.hands), (
                "Second half deal requires all hands to be empty. "
                f"Hands sizes: {[len(h) for h in self.hands]}"
            )
            self._deal_to_players(cards_each=6)
            self.phase = GamePhase.SECOND_HALF
            self.history.append(
                f"deal_half(first_half=False) — carried over {len(self.center_stack)} leftover cards"
                )
            # old version:
            # self._deal_to_players(cards_each=6)
            # self.center_stack = []            # <-- this line nukes leftovers
            # self.phase = GamePhase.SECOND_HALF


    # playing and capturing cards portion
    def play_card(self, player_idx: int, card: Card) -> int:
        """
        Play a card from the player's hand.

        Rules:
          - Must be the player's turn and the card must be in their hand.
          - If center has cards AND (ranks match OR played card is a Jack):
              capture center + played card into player's team pile.
              Bonuses:
                * ZUNGA: +10 if center had exactly 1 card (non-Jack on same rank)
                * Double ZUNGA: +20 if center had exactly 1 card which is Jack AND played card is Jack
                * Otherwise 0
          - Else: push the card onto the center (no capture).
          - Turn always advances to the next player.
        Returns:
          int bonus points earned for this move (0, 10, or 20).
        """

        # validate turn
        # if the player_idx isn't assigned or it is the wrong players turn, throw this error
        if self.turn_idx is None or player_idx != self.turn_idx:
            raise ValueError(f"Not player {player_idx}'s turn (turn_idx={self.turn_idx})")
        
        hand = self.hands[player_idx] #look up the current hand for the current player
        try:
            hand_idx = hand.index(card) 
        except ValueError:
            raise ValueError("card not in players hand")
        # players can only play cards they have


        played = hand.pop(hand_idx)

        # default states of capture
        bonus = 0
        capture = False

        # determining the capture condition(bonus pts and such)
        center_count = len(self.center_stack)
        if center_count > 0:
            top = self.center_stack[-1]
            is_jack = played.rank == Rank.JACK  
            matches_rank = played.rank == top.rank # checks if the card the player played's rank matches the rank of the center stack

            if is_jack or matches_rank:
                capture = True
                if center_count == 1:
                    if is_jack and top.rank == Rank.JACK:
                        bonus = 20 # double Zunga bonus
                    elif matches_rank and not is_jack:
                        bonus = 10 # normal Zunga bonus 
        

        # Capture or placing card on stack 
        if capture:
            team = self._team_of(player_idx)
            
            # move captured cards to correct teams points piles
            self.captured[team].extend(self.center_stack)
            self.captured[team].append(played)
            self.center_stack.clear()
            self.last_capturing_team = team
            self.bonus_points[team] += bonus
            self.history.append(f"player {player_idx} played {played.rank.value}{played.suit.value[0].upper()} to center")
        else:
            # no capture → card goes onto center
            self.center_stack.append(played)
            self.history.append("played to center")

        #advance to next turn
        self._advance_turn()
        return bonus
    

    # ---SCORING---
    def score_round(self) -> Tuple[int, int]:
        """
        Move leftover center cards (if any) to last_capturing_team,
        then compute points for each team:

          - Base: 1 point per captured card
          - Aces: 4 points each
          - Five of Diamonds: 5 points
          - Add accumulated Zunga bonuses in self.bonus_points

        Returns (team0_points, team1_points).
        """
        # Give leftovers to last capturing team if any
        if self.center_stack and self.last_capturing_team is not None:
            self.captured[self.last_capturing_team].extend(self.center_stack)
            self.history.append(
                f"Leftovers -> {self.last_capturing_team} (+{len(self.center_stack)})"
            )
            self.center_stack.clear()

        # Define new point values
        def card_points(card: Card) -> int:
            # Aces = 1
            if card.rank == Rank.ACE:
                return 1
            # Jacks = 1
            if card.rank == Rank.JACK:
                return 1
            # 10♦ or 2♣ = 2
            if (card.rank == Rank.TEN and card.suit == Suit.DIAMONDS) or (
                card.rank == Rank.TWO and card.suit == Suit.CLUBS
            ):
                return 2
            # everything else = 0
            return 0

        # Calculate card-based scores
        team0_cards = len(self.captured[0])
        team1_cards = len(self.captured[1])
        team0_points = sum(card_points(c) for c in self.captured[0])
        team1_points = sum(card_points(c) for c in self.captured[1])

        # Add 4-point bonus to team with most captured cards
        if team0_cards > team1_cards:
            team0_points += 4
            self.history.append("team0 gets +4 for most cards")
        elif team1_cards > team0_cards:
            team1_points += 4
            self.history.append("team1 gets +4 for most cards")
        # tie → no bonus

        # Add Zunga bonuses
        team0_points += self.bonus_points[0]
        team1_points += self.bonus_points[1]

        # Mark round end + rotate dealer
        self.phase = GamePhase.ROUND_END
        self.history.append(f"score_round -> t0 = {team0_points}, t1 = {team1_points}")

        self.dealer_idx = (self.dealer_idx + 1) % 4
        self.history.append(f"next dealer = {self.dealer_idx}")

        # Ready for next round
        self.phase = GamePhase.FIRST_HALF
        self.turn_idx = (self.dealer_idx + 1) % 4
        self.history.append("ready for next round")

        return team0_points, team1_points
        

        


    #helpers
    def _deal_to_players(self, cards_each: int) -> None:
        # batch-deal: 6 to each player (ordering doesn’t matter for tests)
        for p in range(4):
            for _ in range(cards_each):
                self.hands[p].append(self.deck.draw())
    
    @staticmethod
    def _team_of(player_idx: int) -> int:
        # players 0 & 2 → team 0; players 1 & 3 → team 1
        return player_idx % 2
    
    def _advance_turn(self) -> None:
        self.turn_idx = (self.turn_idx + 1) % 4 if self.turn_idx is not None else 0



    # ---------- Serialization (for API/debug UI) ----------
    def to_dict(self, reveal_hands: bool = True) -> Dict[str, Any]:
        def card_to_dict(c: Card) -> Dict[str, str]:
            return {"suit": c.suit.value, "rank": c.rank.value}
        
        def pile_to_list(cards: List[Card]) -> List[Dict[str, str]]:
            return [card_to_dict(c) for c in cards]
        
        data: Dict[str, Any] = {
            "phase": self.phase.value,
            "dealer_idx": self.dealer_idx,
            "turn_idx": self.turn_idx,
            "center_stack": pile_to_list(self.center_stack),
            "captured": [pile_to_list(p) for p in self.captured],
            "last_capturing_team": self.last_capturing_team,
            "bonus_points": list(self.bonus_points),
            "deck_remaining": len(self.deck),
            "history_tail": self.history[-10:],
        }

        if reveal_hands:
            data["hands"] = [[card_to_dict(c) for c in hand] for hand in self.hands]
        else:
            data["hands"] = [len(hand) for hand in self.hands]
        return data