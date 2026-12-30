'''
Swiss pairing.

The round is paired as a whole: of all the ways to pair the field, take the
one with the lowest total cost, found with a minimum weight perfect matching.
In order of importance the cost of a game is

1. meeting more often than the round's `repeats` setting allows. With
   repeats=0 nobody meets the same opponent again as long as some pairing
   without rematches exists; with repeats=1 (usual in Scrabble, not FIDE) a
   second meeting is as good as a first one and a third is avoided, and so on.
2. the difference in wins, squared, so that one player floating a long way
   is worse than several floating a little.
3. inside a score group, how far the game is from top half v bottom half
   (which in the first round means top half v bottom half by rating);
   between score groups, how far apart the players are in the standings.

Pairing everybody at once, rather than from the top down, keeps the leftovers
from piling up at the bottom of the standings in the late rounds.
'''
import networkx

from pair.pairing import bye_candidates

# Each level outweighs everything below it, even summed over a large field.
REMATCH_COST = 10 ** 16
WINS_COST = 10 ** 8
# Above this many players only opponents this close in the standings are
# considered at first, which keeps the matching fast.
WINDOW = 40
# How many different players to try giving the bye to.
MAX_BYE_CANDIDATES = 4


def _groups(players):
    ''' For each player: (index of the score group, place in the group, size of the group) '''
    info = {}
    start = 0
    group = 0
    while start < len(players):
        end = start
        while end < len(players) and players[end].wins == players[start].wins:
            end += 1
        for place in range(start, end):
            info[players[place].id] = (group, place - start, end - start)
        start = end
        group += 1
    return info


def _cost(one, two, index_one, index_two, groups, repeats):
    ''' one is above two in the standings '''
    excess = max(0, one.met(two) - repeats)
    cost = excess * excess * REMATCH_COST

    group_one, place_one, size = groups[one.id]
    group_two, place_two, _ = groups[two.id]
    if group_one == group_two:
        off = (place_two - place_one) - size // 2
        return cost + off * off

    gap = int(round(2 * abs(one.wins - two.wins)))
    distance = index_two - index_one
    return cost + gap * gap * WINS_COST + distance * distance


def _match(players, repeats, window=None):
    ''' Returns (pairs, total cost), or (None, None) when the window leaves somebody out '''
    groups = _groups(players)
    graph = networkx.Graph()
    graph.add_nodes_from(range(len(players)))
    costs = {}
    for i, one in enumerate(players):
        last = len(players) if window is None else min(len(players), i + window + 1)
        for j in range(i + 1, last):
            cost = _cost(one, players[j], i, j, groups, repeats)
            costs[(i, j)] = cost
            graph.add_edge(i, j, weight=-cost)

    matching = networkx.max_weight_matching(graph, maxcardinality=True)
    if 2 * len(matching) != len(players):
        return None, None
    pairs = sorted(tuple(sorted(pair)) for pair in matching)
    return ([(players[i], players[j]) for i, j in pairs],
            sum(costs[pair] for pair in pairs))


def swiss_pairs(entrants, repeats=0, window=WINDOW):
    '''
    entrants: Entrant objects in standings order, leader first.
    repeats: how many times two players may already have met.

    Returns (pairs, bye): every entrant is in exactly one pair, except for the
    one who gets the bye when the number of entrants is odd. The pairs are in
    standings order of their higher placed player, who comes first.
    '''
    entrants = sorted(entrants, key=lambda e: e.rank)
    if len(entrants) % 2 == 0:
        return _pair(entrants, repeats, window)[0], None

    # the bye goes to the first candidate, unless giving it to one of the
    # next few avoids breaking the repeats rule
    best = None
    for bye in bye_candidates(entrants)[:MAX_BYE_CANDIDATES]:
        pairs, cost = _pair([e for e in entrants if e is not bye], repeats, window)
        if best is None or cost // REMATCH_COST < best[0] // REMATCH_COST:
            best = (cost, pairs, bye)
        if cost < REMATCH_COST:
            break
    return best[1], best[2]


def _pair(players, repeats, window):
    if not players:
        return [], 0
    if len(players) > 2 * window:
        pairs, cost = _match(players, repeats, window)
        # good enough unless it had to break the repeats rule, which a
        # search over the whole field might avoid
        if pairs is not None and cost < REMATCH_COST:
            return pairs, cost
    return _match(players, repeats)
