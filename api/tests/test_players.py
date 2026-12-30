from pair.models import Participant, Player, RoundResult

from api.tests.util import ApiTestCase


class PlayerApiTests(ApiTestCase):
    player = {"full_name": "Hayati Rassool", "country": "SL", "wespa_rating": None,
              "national_rating": 948}

    def test_add_player(self):
        response = self.client.post('/api/player/', self.player, 'json')
        self.assertEqual(response.status_code, 201)
        self.assertEqual(Player.objects.count(), 1)
        self.assertEqual(response.data['slug'], 'hayati-rassool')
        self.assertEqual(
            set(response.data), {'id', 'full_name', 'country', 'slug', 'wespa_rating', 'national_rating'})

    def test_minimal_player(self):
        response = self.client.post('/api/player/', {'full_name': 'Some One'}, 'json')
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data['country'], 'SL')
        self.assertIsNone(response.data['national_rating'])

    def test_explicit_slug(self):
        response = self.client.post('/api/player/', dict(self.player, slug='hayati'), 'json')
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data['slug'], 'hayati')
        response = self.client.post('/api/player/', dict(self.player, slug='not a slug'), 'json')
        self.assertEqual(response.status_code, 400)

    def test_duplicate_is_a_400(self):
        self.client.post('/api/player/', self.player, 'json')
        for body in (self.player, dict(self.player, full_name='hayati  rassool'),
                     dict(self.player, full_name='Someone Else', slug='hayati-rassool'),
                     {'full_name': 'Bye'}, {'full_name': '???'}, {'full_name': ''}, {}):
            response = self.client.post('/api/player/', body, 'json')
            self.assertEqual(response.status_code, 400, body)
        self.assertEqual(Player.objects.count(), 1)

    def test_update(self):
        created = self.client.post('/api/player/', self.player, 'json').data
        url = '/api/player/{0}/'.format(created['id'])
        response = self.client.patch(url, {'national_rating': 1001}, 'json')
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data['national_rating'], 1001)
        self.assertEqual(response.data['slug'], 'hayati-rassool')
        response = self.client.put(url, dict(self.player, country='IN'), 'json')
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data['country'], 'IN')
        self.assertEqual(self.client.delete(url).status_code, 405)

    def test_rename(self):
        created = self.client.post('/api/player/', self.player, 'json').data
        other = self.client.post('/api/player/', {'full_name': 'Some One Else'}, 'json').data
        url = '/api/player/{0}/'.format(created['id'])

        # not to the name of somebody else, nor to the bye
        for name in ('Some One Else', 'some  one else', 'Bye'):
            response = self.client.patch(url, {'full_name': name}, 'json')
            self.assertEqual(response.status_code, 400, name)
        self.assertEqual(Player.objects.get(pk=created['id']).full_name, self.player['full_name'])

        # a new name brings its slug along
        response = self.client.patch(url, {'full_name': 'Hayati Rasool'}, 'json')
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data['slug'], 'hayati-rasool')
        self.assertEqual(Player.objects.get(pk=other['id']).slug, 'some-one-else')

    def test_list_leaves_out_the_bye(self):
        Player.get_bye()
        self.create_players(3)
        response = self.anon.get('/api/player/')
        self.assertEqual([p['full_name'] for p in response.data],
                         ['Player 01', 'Player 02', 'Player 03'])

    def test_search(self):
        self.create_players(3)
        Player.objects.create(full_name='Hayati Rassool')
        Player.get_bye()

        # without a query this used to be a ValueError
        for url in ('/api/player/search/', '/api/player/search/?q=', '/api/player/search/?q=%20'):
            response = self.anon.get(url)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.data, [])

        response = self.anon.get('/api/player/search/', {'q': 'RASS'})
        self.assertEqual([p['full_name'] for p in response.data], ['Hayati Rassool'])
        self.assertEqual(len(self.anon.get('/api/player/search/', {'q': 'player'}).data), 3)
        self.assertEqual(self.anon.get('/api/player/search/', {'q': 'bye'}).data, [])
        self.assertEqual(self.anon.get('/api/player/search/', {'q': 'zzz'}).data, [])


class ParticipantApiTests(ApiTestCase):

    def setUp(self):
        super().setUp()
        self.tournament = self.create_tournament()
        self.url = '/api/{0}/participant/'.format(self.tournament['id'])

    def test_add_participant(self):
        player = Player.objects.create(full_name='Hayati Rassool', national_rating=948)
        response = self.client.post(self.url, {'player_id': player.id}, 'json')
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data['player']['full_name'], 'Hayati Rassool')
        self.assertEqual(
            set(response.data), {'id', 'player', 'games', 'wins', 'spread', 'old_rating',
                                 'new_rating', 'position', 'offed', 'seed'})
        self.assertEqual(
            set(response.data['player']),
            {'id', 'full_name', 'country', 'slug', 'wespa_rating', 'national_rating'})
        self.assertEqual(response.data['old_rating'], 948)
        self.assertEqual((response.data['games'], response.data['wins'], response.data['spread']), (0, 0, 0))
        self.assertEqual((response.data['seed'], response.data['position'], response.data['offed']), (1, 1, 0))

    def test_add_participant_no_player(self):
        '''
        Add a first time player as a Participant
        '''
        response = self.client.post(self.url, {'player_id': 10}, 'json')
        self.assertEqual(response.status_code, 400)
        self.assertEqual(self.client.post(self.url, {}, 'json').status_code, 400)
        self.assertEqual(self.client.post(self.url, {'player_id': 'x'}, 'json').status_code, 400)

    def test_cannot_register_twice(self):
        player = self.create_players(1)[0]
        self.assertEqual(self.client.post(self.url, {'player_id': player.id}, 'json').status_code, 201)
        response = self.client.post(self.url, {'player_id': player.id}, 'json')
        self.assertEqual(response.status_code, 400)
        self.assertEqual(Participant.objects.count(), 1)

    def test_cannot_register_the_bye(self):
        response = self.client.post(self.url, {'player_id': Player.get_bye().id}, 'json')
        self.assertEqual(response.status_code, 400)

    def test_unknown_tournament(self):
        player = self.create_players(1)[0]
        self.assertEqual(self.client.get('/api/9999/participant/').status_code, 404)
        self.assertEqual(self.client.post('/api/9999/participant/', {'player_id': player.id}, 'json').status_code, 404)
        self.assertEqual(self.client.get('/api/9999/results/').status_code, 404)
        self.assertEqual(self.client.post('/api/9999/pair/', {}, 'json').status_code, 404)

    def test_list_is_in_standings_order_without_the_bye(self):
        self.register(self.tournament, self.create_players(5))
        self.client.post('/api/{0}/pair/'.format(self.tournament['id']), {}, 'json')
        self.enter_scores(self.tournament, 1)

        response = self.anon.get(self.url)
        self.assertEqual(len(response.data), 5)
        self.assertEqual([p['position'] for p in response.data], [1, 2, 3, 4, 5])
        self.assertNotIn('Bye', [p['player']['full_name'] for p in response.data])
        keys = [(-p['wins'], -p['spread']) for p in response.data]
        self.assertEqual(keys, sorted(keys))
        self.assertEqual(sum(p['wins'] for p in response.data), 3)
        self.assertEqual(Participant.objects.count(), 6)  # the bye is there, only hidden

    def test_participants_of_other_tournaments_are_not_shown(self):
        players = self.create_players(3)
        other = self.create_tournament(name='Other')
        mine = self.register(self.tournament, players[:2])
        theirs = self.register(other, players[2:])
        self.assertEqual(len(self.client.get(self.url).data), 2)
        response = self.client.get('{0}{1}/'.format(self.url, theirs[0]['id']))
        self.assertEqual(response.status_code, 404)
        response = self.client.patch('{0}{1}/'.format(self.url, theirs[0]['id']), {'offed': 1}, 'json')
        self.assertEqual(response.status_code, 404)

    def test_withdraw_and_reinstate(self):
        participant = self.register(self.tournament, self.create_players(1))[0]
        url = '{0}{1}/'.format(self.url, participant['id'])
        for value, expected in ((1, 1), (0, 0), (True, 1), (False, 0)):
            response = self.client.patch(url, {'offed': value}, 'json')
            self.assertEqual(response.status_code, 200, response.data)
            self.assertEqual(response.data['offed'], expected)
            self.assertEqual(Participant.objects.get().offed, expected)

        self.assertEqual(self.client.patch(url, {'offed': 2}, 'json').status_code, 400)
        self.assertEqual(self.client.patch(url, {'offed': 'yes'}, 'json').status_code, 400)

    def test_only_offed_can_be_changed(self):
        participant = self.register(self.tournament, self.create_players(1))[0]
        url = '{0}{1}/'.format(self.url, participant['id'])
        response = self.client.patch(url, {'wins': 10, 'spread': 999, 'position': 7, 'seed': 9}, 'json')
        self.assertEqual(response.status_code, 200)
        self.assertEqual((response.data['wins'], response.data['spread']), (0, 0))
        self.assertEqual((response.data['position'], response.data['seed']), (1, 1))

    def test_delete(self):
        participants = self.register(self.tournament, self.create_players(3))
        url = '{0}{1}/'.format(self.url, participants[0]['id'])
        self.assertEqual(self.client.delete(url).status_code, 204)
        self.assertEqual([p['position'] for p in self.client.get(self.url).data], [1, 2])

        # the next one in does not get a seed that is already taken
        extra = Player.objects.create(full_name='Late Comer', national_rating=900)
        self.register(self.tournament, [extra])
        seeds = [p['seed'] for p in self.client.get(self.url).data]
        self.assertEqual(len(set(seeds)), len(seeds), seeds)
        self.client.delete('{0}{1}/'.format(self.url, self.client.get(self.url).data[-1]['id']))

        self.client.post('/api/{0}/pair/'.format(self.tournament['id']), {}, 'json')
        url = '{0}{1}/'.format(self.url, participants[1]['id'])
        response = self.client.delete(url)
        self.assertEqual(response.status_code, 400)
        self.assertIn('detail', response.data)
        self.assertEqual(Participant.objects.filter(pk=participants[1]['id']).count(), 1)
        self.assertEqual(RoundResult.objects.count(), 2)
