import random
from zunga_core.cards import Suit, Rank, Card #imports suit and rank enums. as well as card to be able to build a deck

#each instance of deck will represent a single 52 card deck
class Deck: 
    def __init__(self, seed: int | None = None): #the parameter (self, seed: int | None = None)
        #build the 52 cards
        self.cards: list[Card] = [
            Card(suit, rank) for suit in Suit for rank in Rank
        ]

        # shuffle for tests
        if seed is not None:
            random.seed(seed)
        random.shuffle(self.cards)


    def draw(self) -> Card:
        """Remove and return the top card of the deck."""
        return self.cards.pop()
    

    def __len__(self) -> int:
        return len(self.cards)