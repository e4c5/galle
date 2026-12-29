'''
Swiss pairing.

Players are taken in standings order. The leader of each score group meets
the player half way down the group (top half v bottom half, which in the
first round means top half v bottom half by rating), a player who cannot be
paired inside the group floats down to the next one. Nobody meets the same
opponent again as long as some pairing without rematches can be found.
'''
from pair.pairing import bye_candidates

# How many positions the search may look at for one attempt. Small fields are
# searched exhaustively long before this runs out, for large ones it keeps
# the worst case well under a second.
MAX_NODES = 20000
# How many different players to try giving the bye to.
MAX_BYE_CANDIDATES = 4


class _OutOfBudget(Exception):
    pass


def _candidates(player, rest, allowed, repeats):
    ''' Possible opponents for the player, most desirable first '''
    group_size = 0
    for other in rest:
        if other.wins != player.wins:
            break
        group_size += 1

    # with the player at the head of a group of group_size + 1, the ideal
    # opponent is the first one in the bottom half
    ideal = (group_size + 1) // 2 - 1
    ranked = []
    for index, other in enumerate(rest):
        meetings = player.met(other)
        if meetings > allowed:
            continue
        if index < group_size:
            distance = (0, abs(index - ideal), index < ideal)
        else:
            distance = (1, index, False)
        ranked.append(((meetings > repeats,) + distance, index, other))

    ranked.sort(key=lambda item: item[:2])
    return [other for _, _, other in ranked]


def _search(players, allowed, repeats, budget):
    '''
    Depth first search for a complete pairing in which no pair has met more
    than `allowed` times. Returns a list of pairs or None.
    '''
    if not players:
        return []

    budget[0] -= 1
    if budget[0] < 0:
        raise _OutOfBudget()

    player, rest = players[0], players[1:]
    for opponent in _candidates(player, rest, allowed, repeats):
        remaining = [p for p in rest if p is not opponent]
        pairs = _search(remaining, allowed, repeats, budget)
        if pairs is not None:
            return [(player, opponent)] + pairs
    return None


def _attempt(players, allowed, repeats, max_nodes):
    try:
        return _search(players, allowed, repeats, [max_nodes])
    except _OutOfBudget:
        return None


def swiss_pairs(entrants, repeats=0, max_nodes=MAX_NODES):
    '''
    entrants: Entrant objects in standings order, leader first.
    repeats: how many times two players may already have met.

    Returns (pairs, bye): every entrant is in exactly one pair, except for the
    one who gets the bye when the number of entrants is odd.

    When no pairing honours `repeats` (or none is found within max_nodes) the
    limit is raised one step at a time; fresh opponents are still preferred.
    '''
    entrants = sorted(entrants, key=lambda e: e.rank)
    if len(entrants) % 2:
        byes = bye_candidates(entrants)[:MAX_BYE_CANDIDATES]
    else:
        byes = [None]

    most_meetings = max((count for e in entrants for count in e.opponents.values()), default=0)
    allowed = repeats
    while True:
        # once nothing is ruled out the very first descent succeeds, so there
        # is no need for a limit and the loop always ends here
        nodes = max_nodes if allowed < most_meetings else float('inf')
        for bye in byes:
            players = [e for e in entrants if e is not bye]
            pairs = _attempt(players, allowed, repeats, nodes)
            if pairs is not None:
                return pairs, bye
        allowed += 1
