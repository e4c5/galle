'''
Round robin pairing using the circle method (Berger tables).
'''
from django.db import IntegrityError, transaction

from pair.models import RoundResult, TournamentRound
from pair.pairing import PairingError, build_entrants, check_pairs, create_results


def schedule(num_players):
    '''
    The complete round robin schedule for num_players. A list of rounds, each
    a list of (index, index) pairs. With an odd number of players one of the
    indexes in each round is None: that is the bye.
    '''
    slots = list(range(num_players))
    if num_players % 2:
        slots.append(None)

    size = len(slots)
    rounds = []
    for _ in range(max(size - 1, 0)):
        rounds.append([(slots[i], slots[size - 1 - i]) for i in range(size // 2)])
        # the first slot stays put, everyone else moves one place
        slots.insert(1, slots.pop())
    return rounds


def round_robin_pairs(entrants, round_no):
    '''
    The pairings of one round. The table is built on the seeding rather than
    the standings so that it stays the same from round to round. When there
    are more rounds than the table has, it starts over (double round robin).
    '''
    players = sorted(entrants, key=lambda e: (e.seed, e.id))
    if len(players) < 2:
        raise PairingError('At least two active players are needed to pair a round')
    table = schedule(len(players))
    pairs = []
    bye = None
    for one, two in table[(round_no - 1) % len(table)]:
        if one is None:
            bye = players[two]
        elif two is None:
            bye = players[one]
        else:
            pairs.append((players[one], players[two]))
    return pairs, bye


class RoundRobin(object):
    ''' Pairs the round robin rounds of a tournament '''

    def __init__(self, tournament):
        self.tournament = tournament

    @transaction.atomic
    def pair_round(self, round_no):
        ''' Creates the results rows for one round and returns them '''
        # the lock keeps two requests from pairing the same round at once
        rnd = self.tournament.rounds.select_for_update().get(round_no=round_no)
        if RoundResult.objects.filter(game=rnd).exists():
            raise PairingError('Round {0} has already been paired'.format(round_no))
        entrants = build_entrants(self.tournament)
        pairs, bye = round_robin_pairs(entrants, round_no)
        check_pairs(entrants, pairs, bye)
        try:
            with transaction.atomic():
                return create_results(self.tournament, rnd, pairs, bye)
        except IntegrityError:
            if not RoundResult.objects.filter(game_id=rnd.pk).count():
                raise
            raise PairingError('Round {0} has already been paired'.format(round_no))

    @transaction.atomic
    def pair_all(self):
        ''' Pairs every round robin round that has not been paired yet '''
        paired = []
        rounds = self.tournament.rounds.filter(pairing_system=TournamentRound.ROUND_ROBIN)
        for rnd in rounds.order_by('round_no'):
            if not RoundResult.objects.filter(game=rnd).exists():
                self.pair_round(rnd.round_no)
                paired.append(rnd.round_no)
        return paired
