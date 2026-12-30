'''
Plays a whole tournament through the HTTP API, the way a director would:
create it, register the field, then for every round pair it and enter the
scores, with the odd wrong score that gets corrected and a player who goes
home early.

Used by the `simulate` management command (to get a realistic tournament to
look at) and by pair/tests/test_simulation.py.
'''
import random
import time

from pair.models import Player

FIRST_NAMES = ('Amal Bimal Chathura Dinesh Eranga Fathima Gayan Hasini Isuru Janaki Kavindu Lahiru '
               'Malsha Nadeesha Oshadi Pradeep Rashmi Sachini Tharindu Udara Vindya Waruna Yasas '
               'Zainab Anjali').split()
LAST_NAMES = ('Abeysekera Bandara Cooray Dias Ekanayake Fonseka Gamage Hettiarachchi Jayawardena '
              'Karunaratne Liyanage Mendis Nanayakkara Pathirana Ranasinghe Samarasinghe '
              'Tennakoon Weerasinghe').split()


class SimulationError(Exception):
    pass


def default_rounds(swiss_no_repeats=12, swiss_repeats=8, koth=4, spread_cap=300):
    ''' Swiss, then Swiss with one repeat, then king of the hill to finish '''
    systems = (['SWISS'] * swiss_no_repeats + ['SWISS'] * swiss_repeats + ['KOTH'] * koth)
    return [{'round_no': i, 'pairing_system': system, 'spread_cap': spread_cap,
             'repeats': 1 if system == 'SWISS' and i > swiss_no_repeats else 0,
             'based_on': i - 1}
            for i, system in enumerate(systems, start=1)]


class Simulation:
    '''
    client: a logged in rest_framework.test.APIClient (or anything with the
    same get/post/patch methods).

    After run(), `rounds` has one entry per round:
        {'round_no', 'system', 'repeats', 'before': standings before pairing,
         'games': [(participant_id, opponent_id), ...], 'bye': participant_id or None,
         'pairing_seconds': float}
    and `scores` maps (round_no, participant_id) to (score_for, score_against)
    as finally entered.
    '''

    def __init__(self, client, name='Simulated Open', players=50, rounds=None, seed=2026,
                 withdrawals=None, corrections=0.03):
        self.client = client
        self.name = name
        self.num_players = players
        self.round_settings = rounds or default_rounds()
        self.rng = random.Random(seed)
        # {round_no: how many players go home after that round}
        self.withdrawals = {8: 1} if withdrawals is None else withdrawals
        self.corrections = corrections
        self.tournament = None
        self.ratings = {}      # participant id -> rating
        self.names = {}        # participant id -> name
        self.withdrawn = {}    # participant id -> last round played
        self.rounds = []
        self.scores = {}
        self.corrected = 0

    # -- talking to the API -------------------------------------------------

    def call(self, method, url, data=None, expect=(200, 201, 204)):
        response = getattr(self.client, method)(url, data, format='json')
        if response.status_code not in expect:
            raise SimulationError('{0} {1} -> {2}: {3}'.format(
                method.upper(), url, response.status_code, getattr(response, 'data', '')))
        return response.data if response.status_code != 204 else None

    def url(self, rest):
        return '/api/{0}/{1}'.format(self.tournament['id'], rest)

    def standings(self):
        return self.call('get', self.url('participant/'))

    # -- setting up ---------------------------------------------------------

    def make_field(self):
        ''' Distinct names and club-like ratings, a few strong players and a long tail '''
        names = [first + ' ' + last for first in FIRST_NAMES for last in LAST_NAMES]
        self.rng.shuffle(names)
        field = []
        for name in names[:self.num_players]:
            rating = int(min(2100, max(500, self.rng.gauss(1200, 280))))
            field.append((name, rating))
        return field

    def setup(self):
        self.tournament = self.call('post', '/api/', {
            'name': self.name, 'start_date': '2026-12-29', 'rated': True,
            'rounds': self.round_settings})
        for name, rating in self.make_field():
            player = Player.objects.filter(full_name=name).first()
            if player is None:
                player = self.call('post', '/api/player/', {
                    'full_name': name, 'country': 'SL', 'national_rating': rating})
                player_id = player['id']
            else:
                player_id, rating = player.id, player.national_rating or rating
            participant = self.call('post', self.url('participant/'), {'player_id': player_id})
            self.ratings[participant['id']] = rating
            self.names[participant['id']] = name

    # -- playing ------------------------------------------------------------

    def play_game(self, one, two):
        '''
        Scores for one game. The stronger player wins more often and by more,
        but there is a lot of luck in the bag.
        '''
        edge = (self.ratings[one] - self.ratings[two]) * 0.22
        margin = int(round(self.rng.gauss(edge, 105)))
        total = int(round(self.rng.gauss(790, 60)))
        score_one = max(180, (total + margin) // 2)
        return score_one, max(150, score_one - margin)

    def enter(self, row, score_for, score_against):
        self.call('patch', self.url('results/{0}/'.format(row['id'])),
                  {'score_for': score_for, 'score_against': score_against})
        self.scores[(row['round_no'], row['participant_id'])] = (score_for, score_against)
        self.scores[(row['round_no'], row['opponent_id'])] = (score_against, score_for)

    def play_round(self, setting):
        round_no = setting['round_no']
        before = self.standings()

        started = time.perf_counter()
        rows = self.call('post', self.url('pair/'), {})
        elapsed = time.perf_counter() - started

        games, bye = [], None
        for row in rows:
            if row['opponent'] == 'Bye':
                bye = row['participant_id']
                self.scores[(round_no, bye)] = (row['score_for'], row['score_against'])
            elif row['participant_id'] < row['opponent_id']:
                games.append(row)

        self.rng.shuffle(games)  # results come in in no particular order
        mistakes = []
        for row in games:
            score_for, score_against = self.play_game(row['participant_id'], row['opponent_id'])
            if self.rng.random() < self.corrections:
                # the slip was entered the wrong way round
                self.enter(row, score_against, score_for)
                mistakes.append((row, score_for, score_against))
            else:
                self.enter(row, score_for, score_against)
        for row, score_for, score_against in mistakes:
            self.enter(row, score_for, score_against)
            self.corrected += 1

        self.rounds.append({
            'round_no': round_no, 'system': setting['pairing_system'],
            'repeats': setting.get('repeats', 0), 'before': before,
            'games': [(row['participant_id'], row['opponent_id']) for row in games],
            'bye': bye, 'pairing_seconds': elapsed})

        for _ in range(self.withdrawals.get(round_no, 0)):
            active = [p for p in self.standings() if not p['offed']]
            leaver = self.rng.choice(active[len(active) // 2:])  # somebody out of the running
            self.call('patch', self.url('participant/{0}/'.format(leaver['id'])), {'offed': 1})
            self.withdrawn[leaver['id']] = round_no

    def run(self):
        self.setup()
        for setting in self.round_settings:
            self.play_round(setting)
        return self.standings()
