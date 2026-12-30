import random

from pair.models import Participant, Player, RoundResult, Tournament, TournamentRound


def make_tournament(num_players, num_rounds, system=TournamentRound.SWISS, name='Test Open',
                    spread_cap=None, repeats=0):
    '''
    A tournament with players named P01, P02 ... in descending order of rating
    '''
    tournament = Tournament.objects.create(name=name, start_date='2026-01-01')
    for round_no in range(1, num_rounds + 1):
        TournamentRound.objects.create(tournament=tournament, round_no=round_no,
                                       pairing_system=system, spread_cap=spread_cap,
                                       repeats=repeats, based_on=round_no - 1)
    for i in range(1, num_players + 1):
        add_player(tournament, 'P{0:02d}'.format(i), 2000 - i * 10)
    tournament.recompute_standings()
    return tournament


def add_player(tournament, name, rating):
    player, _ = Player.objects.get_or_create(full_name=name, defaults={'national_rating': rating})
    return Participant.objects.create(
        tournament=tournament, player=player, old_rating=rating,
        seed=tournament.participants.count() + 1)


def play_round(tournament, round_no, rng=None, upsets=0.25):
    '''
    Enters a score for every unplayed game of the round. The higher rated
    player usually wins.
    '''
    rng = rng or random.Random(round_no)
    for _ in range(1000):
        result = RoundResult.objects.filter(
            tournament=tournament, game__round_no=round_no, score_for__isnull=True).first()
        if result is None:
            return
        high, low = rng.randint(380, 520), rng.randint(250, 379)
        favourite = (result.participant.old_rating or 0) >= (result.opponent.old_rating or 0)
        if rng.random() < upsets:
            favourite = not favourite
        result.score_for, result.score_against = (high, low) if favourite else (low, high)
        result.save()
    raise AssertionError('the round never ends')


def games_of(tournament, round_no=None):
    '''
    The games as a list of frozensets of player names, checking on the way
    that each game is stored as two rows that mirror each other
    '''
    rows = RoundResult.objects.filter(tournament=tournament).select_related(
        'participant__player', 'opponent__player', 'game')
    if round_no is not None:
        rows = rows.filter(game__round_no=round_no)

    seen = {}
    for row in rows:
        key = (row.game.round_no, row.participant_id, row.opponent_id)
        assert key not in seen, 'duplicate row {0}'.format(key)
        seen[key] = row

    games = []
    for (rnd, one, two), row in seen.items():
        mirror = seen.get((rnd, two, one))
        assert mirror is not None, 'no mirror row for {0}'.format(row)
        assert (mirror.score_for, mirror.score_against) == (row.score_against, row.score_for)
        assert mirror.spread == -row.spread
        if one < two:
            games.append((rnd, frozenset([row.participant.player.full_name,
                                          row.opponent.player.full_name])))
    return games
