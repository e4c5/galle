from pair.models import Player, RoundResult, TournamentRound
from pair.pairing import BYE_SPREAD

from api.tests.util import ApiTestCase

RESULT_FIELDS = {'id', 'round_no', 'participant', 'participant_id', 'opponent', 'opponent_id',
                 'score_for', 'score_against', 'spread', 'first'}


class PairApiTests(ApiTestCase):

    def setUp(self):
        super().setUp()
        self.tournament = self.create_tournament()
        self.tid = self.tournament['id']
        self.pair_url = '/api/{0}/pair/'.format(self.tid)
        self.results_url = '/api/{0}/results/'.format(self.tid)

    def pair(self, body=None):
        return self.client.post(self.pair_url, body or {}, 'json')

    def test_pair_next_round(self):
        self.register(self.tournament, self.create_players(6))
        response = self.pair()
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(len(response.data), 6)
        for row in response.data:
            self.assertEqual(set(row), RESULT_FIELDS)
            self.assertEqual(row['round_no'], 1)
            self.assertIsNone(row['score_for'])
            self.assertIsNone(row['score_against'])
            self.assertIn(row['first'], (1, 2))
        self.assertEqual(sorted(r['participant'] for r in response.data),
                         ['Player {0:02d}'.format(i) for i in range(1, 7)])
        # two rows for each game
        games = {frozenset([r['participant_id'], r['opponent_id']]) for r in response.data}
        self.assertEqual(len(games), 3)
        self.assertEqual(response.data, self.client.get(self.results_url, {'round': 1}).data)

    def test_bye(self):
        self.register(self.tournament, self.create_players(5))
        response = self.pair()
        self.assertEqual(response.status_code, 201)
        self.assertEqual(len(response.data), 5)  # the row of the Bye itself is not shown
        self.assertNotIn('Bye', [r['participant'] for r in response.data])
        byes = [r for r in response.data if r['opponent'] == 'Bye']
        self.assertEqual(len(byes), 1)
        self.assertEqual(byes[0]['participant'], 'Player 05')
        self.assertEqual((byes[0]['score_for'], byes[0]['score_against'], byes[0]['spread']),
                         (BYE_SPREAD, 0, BYE_SPREAD))
        self.assertEqual(BYE_SPREAD, 50)
        self.assertEqual(RoundResult.objects.count(), 6)

        standings = self.client.get('/api/{0}/participant/'.format(self.tid)).data
        self.assertEqual(standings[0]['player']['full_name'], 'Player 05')
        self.assertEqual((standings[0]['wins'], standings[0]['spread']), (1, 50))

    def test_explicit_round(self):
        self.register(self.tournament, self.create_players(4))
        self.assertEqual(self.pair({'round_no': 1}).status_code, 201)

    def test_errors(self):
        response = self.pair()
        self.assertEqual(response.status_code, 400)
        self.assertEqual(set(response.data), {'detail'})
        self.assertIn('two active players', response.data['detail'])

        self.register(self.tournament, self.create_players(4))
        self.assertEqual(self.pair({'round_no': 2}).status_code, 400)  # round 1 comes first
        self.assertEqual(self.pair({'round_no': 9}).status_code, 400)  # no such round
        self.assertEqual(self.pair({'round_no': 'x'}).status_code, 400)
        self.assertEqual(self.pair({'round_no': 0}).status_code, 400)
        self.assertEqual(RoundResult.objects.count(), 0)

        self.assertEqual(self.pair().status_code, 201)
        response = self.pair({'round_no': 1})
        self.assertEqual(response.status_code, 400)
        self.assertIn('already been paired', response.data['detail'])

        response = self.pair()
        self.assertEqual(response.status_code, 400)
        self.assertIn('without scores', response.data['detail'])
        self.assertEqual(RoundResult.objects.count(), 4)

        for round_no in (1, 2, 3):
            self.enter_scores(self.tournament, round_no)
            if round_no < 3:
                self.assertEqual(self.pair().status_code, 201)
        response = self.pair()
        self.assertEqual(response.status_code, 400)
        self.assertIn('Round 4 has not been configured', response.data['detail'])

    def test_manual_rounds_are_refused(self):
        tournament = self.create_tournament(name='Manual', rounds=[{'round_no': 1, 'pairing_system': 'MANUAL'}])
        self.register(tournament, self.create_players(4))
        response = self.client.post('/api/{0}/pair/'.format(tournament['id']), {}, 'json')
        self.assertEqual(response.status_code, 400)
        self.assertIn('Manual', response.data['detail'])

    def test_every_system(self):
        for system in ('SWISS', 'ROUND_ROBIN', 'KOTH', 'RANDOM'):
            tournament = self.create_tournament(
                name=system, rounds=[{'round_no': 1, 'pairing_system': system},
                                     {'round_no': 2, 'pairing_system': system}])
            if system == 'SWISS':
                players = self.create_players(5)
            self.register(tournament, players)
            for round_no in (1, 2):
                response = self.client.post('/api/{0}/pair/'.format(tournament['id']), {}, 'json')
                self.assertEqual(response.status_code, 201, system)
                self.assertEqual(len(response.data), 5)
                self.assertEqual(len({r['participant_id'] for r in response.data}), 5)
                self.enter_scores(tournament, round_no)

    def test_unpair(self):
        self.register(self.tournament, self.create_players(5))
        self.assertEqual(self.client.delete(self.pair_url).status_code, 400)

        self.pair()
        response = self.client.delete(self.pair_url + '?round_no=1')
        self.assertEqual(response.status_code, 204)
        self.assertEqual(RoundResult.objects.count(), 0)
        self.assertEqual(self.client.get('/api/3round/').data['current_round'], 0)
        standings = self.client.get('/api/{0}/participant/'.format(self.tid)).data
        self.assertEqual([p['wins'] for p in standings], [0] * 5)

        self.pair()
        self.enter_scores(self.tournament, 1)
        response = self.client.delete(self.pair_url + '?round_no=1')
        self.assertEqual(response.status_code, 400)
        self.assertIn('scores', response.data['detail'])

        self.pair()
        response = self.client.delete(self.pair_url + '?round_no=1')
        self.assertEqual(response.status_code, 400)
        self.assertIn('latest', response.data['detail'])
        self.assertEqual(self.client.delete(self.pair_url + '?round_no=x').status_code, 400)
        self.assertEqual(self.client.delete(self.pair_url).status_code, 204)  # the latest by default
        self.assertEqual(self.client.get('/api/3round/').data['current_round'], 1)


class ResultApiTests(ApiTestCase):

    def setUp(self):
        super().setUp()
        self.tournament = self.create_tournament()
        self.tid = self.tournament['id']
        self.url = '/api/{0}/results/'.format(self.tid)
        self.participants = self.register(self.tournament, self.create_players(4))
        self.rows = self.client.post('/api/{0}/pair/'.format(self.tid), {}, 'json').data
        self.row = self.rows[0]
        self.row_url = '{0}{1}/'.format(self.url, self.row['id'])
        self.mirror = [r for r in self.rows if r['participant_id'] == self.row['opponent_id']][0]

    def test_patch(self):
        ''' PATCH and PUT used to fail on opponent_id '''
        response = self.client.patch(self.row_url, {'score_for': 500, 'score_against': 300}, 'json')
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(set(response.data), RESULT_FIELDS)
        self.assertEqual((response.data['score_for'], response.data['score_against']), (500, 300))
        self.assertEqual(response.data['spread'], 200)
        self.assertEqual(response.data['opponent_id'], self.row['opponent_id'])

        mirror = self.client.get('{0}{1}/'.format(self.url, self.mirror['id'])).data
        self.assertEqual((mirror['score_for'], mirror['score_against'], mirror['spread']), (300, 500, -200))

        standings = self.client.get('/api/{0}/participant/'.format(self.tid)).data
        self.assertEqual(standings[0]['id'], self.row['participant_id'])
        self.assertEqual((standings[0]['wins'], standings[0]['spread'], standings[0]['games']), (1, 200, 1))
        self.assertEqual(standings[-1]['id'], self.row['opponent_id'])
        self.assertEqual((standings[-1]['wins'], standings[-1]['spread']), (0, -200))

    def test_put(self):
        body = dict(self.row, score_for=380, score_against=410, opponent_id=9999, spread=77,
                    participant='Somebody else', first=0, round_no=3)
        response = self.client.put(self.row_url, body, 'json')
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data['spread'], -30)
        # everything but the scores is read only
        for field in ('opponent_id', 'participant', 'participant_id', 'first', 'round_no'):
            self.assertEqual(response.data[field], self.row[field])

    def test_spread_cap(self):
        TournamentRound.objects.filter(tournament_id=self.tid).update(spread_cap=100)
        response = self.client.patch(self.row_url, {'score_for': 300, 'score_against': 550}, 'json')
        self.assertEqual(response.data['spread'], -100)
        mirror = self.client.get('{0}{1}/'.format(self.url, self.mirror['id'])).data
        self.assertEqual(mirror['spread'], 100)

    def test_clear(self):
        self.client.patch(self.row_url, {'score_for': 500, 'score_against': 300}, 'json')
        response = self.client.patch(self.row_url, {'score_for': None, 'score_against': None}, 'json')
        self.assertEqual(response.status_code, 200, response.data)
        self.assertIsNone(response.data['score_for'])
        self.assertEqual(response.data['spread'], 0)
        standings = self.client.get('/api/{0}/participant/'.format(self.tid)).data
        self.assertEqual([p['wins'] for p in standings], [0, 0, 0, 0])
        self.assertEqual([p['games'] for p in standings], [0, 0, 0, 0])

    def test_validation(self):
        for body in ({'score_for': 400}, {'score_against': 400}, {},
                     {'score_for': 400, 'score_against': None},
                     {'score_for': None, 'score_against': 400},
                     {'score_for': -1, 'score_against': 400},
                     {'score_for': 2001, 'score_against': 400},
                     {'score_for': 'abc', 'score_against': 400},
                     {'score_for': 400.5, 'score_against': 400}):
            response = self.client.patch(self.row_url, body, 'json')
            self.assertEqual(response.status_code, 400, body)
        self.assertEqual(RoundResult.objects.filter(score_for__isnull=False).count(), 0)

        response = self.client.patch(self.row_url, {'score_for': 0, 'score_against': 2000}, 'json')
        self.assertEqual(response.status_code, 200)

    def test_no_create_or_delete(self):
        self.assertEqual(self.client.post(self.url, {}, 'json').status_code, 405)
        self.assertEqual(self.client.delete(self.row_url).status_code, 405)

    def test_filters(self):
        self.enter_scores(self.tournament, 1)
        self.client.post('/api/{0}/pair/'.format(self.tid), {}, 'json')

        self.assertEqual(len(self.client.get(self.url).data), 8)
        round_two = self.client.get(self.url, {'round': 2}).data
        self.assertEqual(len(round_two), 4)
        self.assertEqual({r['round_no'] for r in round_two}, {2})
        self.assertEqual(self.client.get(self.url, {'round': 3}).data, [])

        pid = self.participants[0]['id']
        mine = self.client.get(self.url, {'participant': pid}).data
        self.assertEqual([r['round_no'] for r in mine], [1, 2])
        self.assertEqual({r['participant_id'] for r in mine}, {pid})

        self.assertEqual(self.client.get(self.url, {'round': 'abc'}).status_code, 400)
        self.assertEqual(self.client.get(self.url, {'participant': 'abc'}).status_code, 400)

    def test_scoped_to_the_tournament(self):
        other = self.create_tournament(name='Other')
        self.assertEqual(self.client.get('/api/{0}/results/'.format(other['id'])).data, [])
        url = '/api/{0}/results/{1}/'.format(other['id'], self.row['id'])
        self.assertEqual(self.client.get(url).status_code, 404)
        response = self.client.patch(url, {'score_for': 500, 'score_against': 300}, 'json')
        self.assertEqual(response.status_code, 404)
        self.assertEqual(RoundResult.objects.filter(score_for__isnull=False).count(), 0)

    def test_bye_rows(self):
        other = self.create_tournament(name='Odd')
        self.register(other, list(Player.objects.order_by('id')[:3]))
        rows = self.client.post('/api/{0}/pair/'.format(other['id']), {}, 'json').data
        bye = [r for r in rows if r['opponent'] == 'Bye'][0]
        url = '/api/{0}/results/{1}/'.format(other['id'], bye['id'])
        response = self.client.patch(url, {'score_for': None, 'score_against': None}, 'json')
        self.assertEqual(response.status_code, 400)

        hidden = RoundResult.objects.get(tournament_id=other['id'], participant__player__slug='bye')
        response = self.client.get('/api/{0}/results/{1}/'.format(other['id'], hidden.id))
        self.assertEqual(response.status_code, 404)


class FullTournamentTests(ApiTestCase):

    def test_five_rounds_of_swiss_with_nine_players(self):
        rounds = [{'round_no': i, 'pairing_system': 'SWISS', 'spread_cap': 200, 'repeats': 0,
                   'based_on': i - 1} for i in range(1, 6)]
        tournament = self.create_tournament(name='Galle Open', rounds=rounds)
        tid = tournament['id']
        players = []
        for i in range(1, 10):
            response = self.client.post(
                '/api/player/', {'full_name': 'Entrant {0}'.format(i), 'national_rating': 1900 - i * 25}, 'json')
            self.assertEqual(response.status_code, 201)
            players.append(response.data)
            response = self.client.post('/api/{0}/participant/'.format(tid), {'player_id': response.data['id']}, 'json')
            self.assertEqual(response.status_code, 201)

        byes = []
        met = set()
        for round_no in range(1, 6):
            response = self.client.post('/api/{0}/pair/'.format(tid), {}, 'json')
            self.assertEqual(response.status_code, 201, response.data)
            rows = response.data
            self.assertEqual(len(rows), 9)
            self.assertEqual(len({r['participant_id'] for r in rows}), 9)
            byes += [r['participant'] for r in rows if r['opponent'] == 'Bye']
            for row in rows:
                if row['opponent'] != 'Bye' and row['participant_id'] < row['opponent_id']:
                    game = (row['participant_id'], row['opponent_id'])
                    self.assertNotIn(game, met)
                    met.add(game)

            detail = self.client.get('/api/galle-open/').data
            self.assertEqual(detail['current_round'], round_no)
            self.enter_scores(tournament, round_no, scores=(480, 230) if round_no == 1 else None)

        self.assertEqual(len(byes), 5)
        self.assertEqual(len(set(byes)), 5)
        self.assertEqual(len(met), 20)

        standings = self.anon.get('/api/{0}/participant/'.format(tid)).data
        self.assertEqual(len(standings), 9)
        self.assertEqual([p['position'] for p in standings], list(range(1, 10)))
        self.assertEqual(sum(p['wins'] for p in standings), 25)  # 20 games and 5 byes
        self.assertEqual(sum(p['spread'] for p in standings), 5 * 50)
        self.assertEqual(sum(p['games'] for p in standings), 45)
        keys = [(-p['wins'], -p['spread']) for p in standings]
        self.assertEqual(keys, sorted(keys))

        # the first round scores of 480-230 were capped at 200
        first = self.anon.get('/api/{0}/results/'.format(tid), {'round': 1}).data
        self.assertEqual(sorted({r['spread'] for r in first}), [-200, 50, 200])

        # every participant can see their own five games
        for participant in standings:
            games = self.anon.get('/api/{0}/results/'.format(tid), {'participant': participant['id']}).data
            self.assertEqual([g['round_no'] for g in games], [1, 2, 3, 4, 5])
            wins = sum(1 for g in games if g['score_for'] > g['score_against'])
            self.assertEqual(wins, participant['wins'])
            self.assertEqual(sum(g['spread'] for g in games), participant['spread'])

        response = self.client.post('/api/{0}/pair/'.format(tid), {}, 'json')
        self.assertEqual(response.status_code, 400)
