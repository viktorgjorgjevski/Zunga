# adapters/cli.py

from zunga_core.state import GameState

def main() -> None:
    state = GameState.new_game()
    state.deal_half(first_half=True)
    print("=== First Half Dealt ===")
    print("Hand sizes:", [len(h) for h in state.hands])
    print("Center size:", len(state.center_stack))
    print("Deck remaining:", len(state.deck))

    # simulate that everyone played their 6 cards
    for h in state.hands:
        h.clear()

    state.deal_half(first_half=False)
    print("\n=== Second Half Dealt ===")
    print("Hand sizes:", [len(h) for h in state.hands])
    print("Center size:", len(state.center_stack))
    print("Deck remaining:", len(state.deck))

if __name__ == "__main__":
    main()

