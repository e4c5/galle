'''
Pairing of tournament rounds.

The pairing systems themselves (see also swiss.py and round_robin.py) work on
a list of Entrant objects in standings order and return a list of
(entrant, entrant) tuples plus the entrant who gets the bye, if any. This
module turns those into RoundResult rows.
'''
import random
from collections import Counter

from django.db import IntegrityError, transaction
from django.db.models import Q

from pair.models import BYE_SLUG, RoundResult, TournamentRound

# TSH convention: a bye is a win by this many points.
BYE_SPREAD = 50


class PairingError(Exception):
    ''' The round cannot be paired (or un-paired). The message is fit for users '''


class Entrant:
    ''' A participant together with what the pairing systems need to know '''

    def __init__(self, participant):
        self.participant = participant
        self.id = participant.id
        self.name = participant.player.full_name
        self.wins = participant.wins or 0
        self.spread = participant.spread or 0
        self.rating = participant.old_rating or 0
        self.seed = participant.seed or 0
        self.opponents = Counter()  # entrant id -> number of games against them
        self.byes = 0
        self.firsts = 0
        self.rank = 0

    def met(self, other):
        return self.opponents[other.id]

    def __repr__(self):
        return '<Entrant {0} {1} {2:+d}>'.format(self.name, self.wins, self.spread)


def build_entrants(tournament):
    '''
    The active participants of the tournament in standings order (leader
    first), with their history. The Bye and withdrawn players are left out.
    '''
    tournament.recompute_standings()
    entrants = [Entrant(p) for p in tournament.active_participants()]
    entrants.sort(key=lambda e: e.participant.standing_key())
    by_id = {}
    for rank, entrant in enumerate(entrants):
        entrant.rank = rank
        by_id[entrant.id] = entrant

    history = RoundResult.objects.filter(tournament=tournament).values_list(
        'participant_id', 'opponent_id', 'opponent__player__slug', 'first')
    for participant_id, opponent_id, opponent_slug, first in history:
        entrant = by_id.get(participant_id)
        if entrant is None:
            continue
        if opponent_slug == BYE_SLUG:
            entrant.byes += 1
        else:
            entrant.opponents[opponent_id] += 1
            if first == 1:
                entrant.firsts += 1

    return entrants


def bye_candidates(entrants):
    '''
    Who should get the bye, best choice first: the lowest ranked player among
    those who have had the fewest byes.
    '''
    return sorted(entrants, key=lambda e: (e.byes, -e.rank))


def split_bye(entrants):
    ''' Returns (entrants to be paired, entrant with the bye or None) '''
    if len(entrants) % 2 == 0:
        return list(entrants), None
    bye = bye_candidates(entrants)[0]
    return [e for e in entrants if e is not bye], bye


def koth_pairs(entrants):
    ''' King of the hill: first plays second, third plays fourth and so on '''
    players, bye = split_bye(entrants)
    return [(players[i], players[i + 1]) for i in range(0, len(players), 2)], bye


def random_pairs(entrants, rng=None):
    rng = rng or random
    players, bye = split_bye(entrants)
    rng.shuffle(players)
    return [(players[i], players[i + 1]) for i in range(0, len(players), 2)], bye


def generate_pairs(entrants, rnd):
    ''' Dispatches to the pairing system of the round '''
    from pair import round_robin, swiss

    system = rnd.pairing_system
    if system == TournamentRound.SWISS:
        return swiss.swiss_pairs(entrants, repeats=rnd.repeats or 0)
    if system == TournamentRound.ROUND_ROBIN:
        return round_robin.round_robin_pairs(entrants, rnd.round_no)
    if system == TournamentRound.KOTH:
        return koth_pairs(entrants)
    if system == TournamentRound.RANDOM:
        return random_pairs(entrants)
    raise PairingError('{0} pairing is not supported yet'.format(rnd.get_pairing_system_display()))


def check_pairs(entrants, pairs, bye):
    ''' Every entrant must be in exactly one game (or have the bye) '''
    seen = [e.id for pair in pairs for e in pair]
    if bye is not None:
        seen.append(bye.id)
    if len(seen) != len(set(seen)) or set(seen) != {e.id for e in entrants}:
        raise PairingError('The pairing is incomplete')  # pragma: no cover - a bug if it happens


def create_results(tournament, rnd, pairs, bye=None):
    ''' Stores the pairings: two mirrored rows for each game '''
    rows = []
    for one, two in pairs:
        # whoever has started fewer games goes first
        one_first = one.firsts < two.firsts or (one.firsts == two.firsts and one.rank > two.rank)
        rows.append(RoundResult(tournament=tournament, game=rnd, participant=one.participant,
                                opponent=two.participant, first=1 if one_first else 2))
        rows.append(RoundResult(tournament=tournament, game=rnd, participant=two.participant,
                                opponent=one.participant, first=2 if one_first else 1))

    if bye is not None:
        bye_participant = tournament.get_bye_participant()
        spread = RoundResult.capped_spread(BYE_SPREAD, 0, rnd.spread_cap)
        rows.append(RoundResult(tournament=tournament, game=rnd, participant=bye.participant,
                                opponent=bye_participant, score_for=BYE_SPREAD, score_against=0,
                                spread=spread))
        rows.append(RoundResult(tournament=tournament, game=rnd, participant=bye_participant,
                                opponent=bye.participant, score_for=0, score_against=BYE_SPREAD,
                                spread=-spread))

    RoundResult.objects.bulk_create(rows)
    tournament.recompute_standings()
    return rows


def round_results(tournament, round_no):
    ''' The rows of a round as shown to users: the Bye's own rows are left out '''
    return RoundResult.objects.filter(tournament=tournament, game__round_no=round_no).exclude(
        participant__player__slug=BYE_SLUG).select_related(
        'participant__player', 'opponent__player', 'game').order_by('id')


@transaction.atomic
def pair_round(tournament, round_no=None):
    '''
    Pairs a round of the tournament, the next one unless told otherwise.

    Raises PairingError when that is not possible.
    '''
    current = tournament.current_round
    if round_no is None:
        round_no = current + 1

    # the lock keeps two requests from pairing the same round at once
    rnd = tournament.rounds.select_for_update().filter(round_no=round_no).first()
    if rnd is None:
        raise PairingError('Round {0} has not been configured'.format(round_no))
    if RoundResult.objects.filter(game=rnd).exists():
        raise PairingError('Round {0} has already been paired'.format(round_no))
    if round_no != current + 1:
        raise PairingError('Round {0} has to be paired first'.format(current + 1))
    if current and not tournament.is_round_complete(current):
        raise PairingError('Round {0} still has games without scores'.format(current))
    if rnd.pairing_system == TournamentRound.MANUAL:
        raise PairingError('Manual pairing is not supported yet')

    entrants = build_entrants(tournament)
    if len(entrants) < 2:
        raise PairingError('At least two active players are needed to pair a round')

    pairs, bye = generate_pairs(entrants, rnd)
    check_pairs(entrants, pairs, bye)
    try:
        with transaction.atomic():
            create_results(tournament, rnd, pairs, bye)
    except IntegrityError:
        # another request paired the round between the check above and now;
        # anything else that went wrong is not ours to explain away
        if not RoundResult.objects.filter(game_id=rnd.pk).count():
            raise
        raise PairingError('Round {0} has already been paired'.format(round_no))
    return round_results(tournament, round_no)


@transaction.atomic
def unpair_round(tournament, round_no=None):
    '''
    Removes the pairings of the latest round, provided no scores have been
    entered for it (byes do not count).
    '''
    current = tournament.current_round
    if round_no is None:
        round_no = current
    if not current or not RoundResult.objects.filter(
            tournament=tournament, game__round_no=round_no).exists():
        raise PairingError('Round {0} has not been paired'.format(round_no))
    if round_no != current:
        raise PairingError('Only the latest round ({0}) can be un-paired'.format(current))

    results = RoundResult.objects.filter(tournament=tournament, game__round_no=round_no)
    scored = results.exclude(score_for__isnull=True, score_against__isnull=True).exclude(
        Q(participant__player__slug=BYE_SLUG) | Q(opponent__player__slug=BYE_SLUG))
    if scored.exists():
        raise PairingError('Round {0} already has scores'.format(round_no))

    results.delete()
    tournament.recompute_standings()
