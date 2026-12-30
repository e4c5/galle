from pair.models import RoundResult, Tournament, TournamentRound

from api.tests.util import ApiTestCase


class TournamentApiTests(ApiTestCase):

    def test_create(self):
        '''
        Test create new tournament
        '''
        response = self.client.post('/api/', self.simple, 'json')
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data['num_rounds'], 3)
        self.assertEqual(response.data['current_round'], 0)
        self.assertEqual(len(response.data['rounds']), 3)
        self.assertEqual(response.data['slug'], '3round')
        self.assertIs(response.data['rated'], True)
        self.assertEqual(
            set(response.data),
            {'id', 'name', 'start_date', 'rated', 'slug', 'num_rounds', 'current_round', 'rounds'})
        self.assertEqual(
            set(response.data['rounds'][0]),
            {'id', 'round_no', 'spread_cap', 'pairing_system', 'repeats', 'based_on'})

        response = self.anon.get('/api/3round/', format='json')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data['rounds']), 3)
        self.assertEqual([r['round_no'] for r in response.data['rounds']], [1, 2, 3])

    def test_list(self):
        self.create_tournament()
        self.create_tournament(name='Another one', start_date='2020-01-05')
        response = self.anon.get('/api/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 2)
        self.assertEqual(set(response.data[0]), {'id', 'name', 'start_date', 'rated', 'slug'})
        self.assertEqual(response.data[0]['name'], 'Another one')  # the latest comes first

    def test_rated_accepts_booleans_and_numbers(self):
        for i, (value, expected) in enumerate([(True, True), (False, False), (1, True), (0, False),
                                               ('1', True), ('0', False)]):
            data = self.create_tournament(name='Tournament {0}'.format(i), rated=value)
            self.assertIs(data['rated'], expected)
        response = self.client.post('/api/', {'name': 'No rated', 'start_date': '2020-01-01'}, 'json')
        self.assertEqual(response.status_code, 201)
        self.assertIs(response.data['rated'], True)
        self.assertEqual(response.data['rounds'], [])

    def test_duplicate_name_is_a_400(self):
        self.create_tournament()
        for name in ('3round', '3ROUND', ' 3Round ', '3round (SL)'):
            response = self.client.post('/api/', dict(self.simple, name=name), 'json')
            self.assertEqual(response.status_code, 400, name)
            self.assertIn('name', response.data)
        self.assertEqual(Tournament.objects.count(), 1)

    def test_bad_input(self):
        for changes in ({'name': ''}, {'name': '!!!'}, {'name': 'Player'}, {'name': 'me'},
                        {'name': 'upload'},
                        {'rounds': [{'round_no': 1, 'pairing_system': 'NONSENSE'}]},
                        {'rounds': [{'round_no': 0, 'pairing_system': 'SWISS'}]},
                        {'rounds': [{'round_no': 1, 'pairing_system': 'SWISS'},
                                    {'round_no': 1, 'pairing_system': 'KOTH'}]},
                        {'rounds': [{'round_no': 1, 'pairing_system': 'SWISS', 'spread_cap': -5}]}):
            response = self.client.post('/api/', dict(self.simple, **changes), 'json')
            self.assertEqual(response.status_code, 400, changes)
        self.assertEqual(Tournament.objects.count(), 0)
        self.assertEqual(TournamentRound.objects.count(), 0)

    def test_all_pairing_systems_are_accepted(self):
        systems = ['SWISS', 'ROUND_ROBIN', 'KOTH', 'RANDOM', 'MANUAL']
        rounds = [{'round_no': i + 1, 'pairing_system': s} for i, s in enumerate(systems)]
        data = self.create_tournament(rounds=rounds)
        self.assertEqual([r['pairing_system'] for r in data['rounds']], systems)
        self.assertEqual([r['spread_cap'] for r in data['rounds']], [None] * 5)
        self.assertEqual([r['repeats'] for r in data['rounds']], [0] * 5)

    def test_patch(self):
        self.create_tournament()
        response = self.client.patch('/api/3round/', {'start_date': '2020-02-02', 'rated': False}, 'json')
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data['start_date'], '2020-02-02')
        self.assertIs(response.data['rated'], False)
        self.assertEqual(response.data['num_rounds'], 3)  # the rounds are still there

        response = self.client.patch('/api/3round/', {'name': 'Renamed'}, 'json')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['name'], 'Renamed')
        self.assertEqual(response.data['slug'], '3round')  # links keep working

        response = self.client.patch('/api/3round/', {'name': 'Renamed'}, 'json')
        self.assertEqual(response.status_code, 200)  # not a duplicate of itself

    def test_put_syncs_the_rounds(self):
        ''' This used to be an AssertionError '''
        created = self.create_tournament()
        ids = {r['round_no']: r['id'] for r in created['rounds']}
        body = dict(self.simple, rounds=[
            {'round_no': 1, 'pairing_system': 'ROUND_ROBIN', 'spread_cap': 200, 'repeats': 0, 'based_on': 0},
            {'round_no': 2, 'pairing_system': 'SWISS', 'spread_cap': None, 'repeats': 1, 'based_on': 1},
            {'round_no': 4, 'pairing_system': 'KOTH', 'spread_cap': None, 'repeats': 3, 'based_on': 3},
        ])
        response = self.client.put('/api/3round/', body, 'json')
        self.assertEqual(response.status_code, 200, response.data)
        rounds = {r['round_no']: r for r in response.data['rounds']}
        self.assertEqual(sorted(rounds), [1, 2, 4])
        self.assertEqual(response.data['num_rounds'], 3)
        self.assertEqual(rounds[1]['id'], ids[1])
        self.assertEqual(rounds[1]['pairing_system'], 'ROUND_ROBIN')
        self.assertEqual(rounds[1]['spread_cap'], 200)
        self.assertEqual(rounds[2]['repeats'], 1)
        self.assertEqual(rounds[4]['pairing_system'], 'KOTH')
        self.assertFalse(TournamentRound.objects.filter(pk=ids[3]).exists())
        self.assertEqual(TournamentRound.objects.count(), 3)

    def test_paired_rounds_cannot_be_removed(self):
        tournament = self.create_tournament()
        self.register(tournament, self.create_players(4))
        self.assertEqual(self.client.post('/api/{0}/pair/'.format(tournament['id']), {}, 'json').status_code, 201)

        response = self.client.patch('/api/3round/', {'rounds': self.simple['rounds'][1:]}, 'json')
        self.assertEqual(response.status_code, 400)
        self.assertEqual(TournamentRound.objects.count(), 3)

        response = self.client.patch('/api/3round/', {'rounds': self.simple['rounds'][:2]}, 'json')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(TournamentRound.objects.count(), 2)

    def test_changing_the_cap_updates_the_spreads(self):
        tournament = self.create_tournament()
        self.register(tournament, self.create_players(2))
        self.client.post('/api/{0}/pair/'.format(tournament['id']), {}, 'json')
        self.enter_scores(tournament, 1, scores=(600, 300))

        rounds = [dict(r, spread_cap=100) for r in self.simple['rounds']]
        response = self.client.patch('/api/3round/', {'rounds': rounds}, 'json')
        self.assertEqual(response.status_code, 200)
        standings = self.client.get('/api/{0}/participant/'.format(tournament['id'])).data
        self.assertEqual([p['spread'] for p in standings], [100, -100])

    def test_delete(self):
        tournament = self.create_tournament()
        self.register(tournament, self.create_players(4))
        self.client.post('/api/{0}/pair/'.format(tournament['id']), {}, 'json')
        self.enter_scores(tournament, 1)

        response = self.client.delete('/api/3round/')
        self.assertEqual(response.status_code, 204)
        self.assertEqual(Tournament.objects.count(), 0)
        self.assertEqual(RoundResult.objects.count(), 0)
        self.assertEqual(self.client.get('/api/3round/').status_code, 404)

    def test_current_round(self):
        tournament = self.create_tournament()
        self.register(tournament, self.create_players(4))
        self.client.post('/api/{0}/pair/'.format(tournament['id']), {}, 'json')
        self.assertEqual(self.client.get('/api/3round/').data['current_round'], 1)

    def test_not_found(self):
        self.assertEqual(self.client.get('/api/nothing-here/').status_code, 404)
