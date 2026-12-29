from django.contrib.auth import get_user_model
from rest_framework.test import APITestCase

from pair.models import Player


class ApiTestCase(APITestCase):
    '''
    Logged in as a director by default; self.anon is a client that is not logged in.
    '''
    simple = {
        "name": "3round", "start_date": "2019-12-27", "rated": "1",
        "rounds": [{"based_on": 0, "round_no": 1, "pairing_system": "SWISS", "spread_cap": 1000},
                   {"based_on": 1, "round_no": 2, "pairing_system": "SWISS", "spread_cap": 1000},
                   {"based_on": 2, "round_no": 3, "pairing_system": "SWISS", "spread_cap": 1000}],
    }

    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create_user('director', password='secret')

    def setUp(self):
        self.anon = self.client_class()
        self.client.force_login(self.user)

    def create_tournament(self, **changes):
        response = self.client.post('/api/', dict(self.simple, **changes), 'json')
        self.assertEqual(response.status_code, 201, response.data)
        return response.data

    def create_players(self, count):
        return [Player.objects.create(full_name='Player {0:02d}'.format(i), national_rating=2000 - 10 * i)
                for i in range(1, count + 1)]

    def register(self, tournament, players):
        ''' Registers the players through the API, returns the participants '''
        participants = []
        for player in players:
            response = self.client.post('/api/{0}/participant/'.format(tournament['id']),
                                        {'player_id': player.id}, 'json')
            self.assertEqual(response.status_code, 201, response.data)
            participants.append(response.data)
        return participants

    def enter_scores(self, tournament, round_no, scores=None):
        '''
        Enters the score of every unplayed game of the round through the API.
        The player listed first on a row wins unless `scores` says otherwise.
        '''
        url = '/api/{0}/results/'.format(tournament['id'])
        done = set()
        for row in self.client.get(url, {'round': round_no}).data:
            if row['id'] in done or row['opponent'] == 'Bye' or row['score_for'] is not None:
                continue
            score_for, score_against = scores or (420 + row['id'] % 30, 350)
            response = self.client.patch('{0}{1}/'.format(url, row['id']),
                                         {'score_for': score_for, 'score_against': score_against}, 'json')
            self.assertEqual(response.status_code, 200, response.data)
            mirror = [r for r in self.client.get(url, {'round': round_no}).data
                      if r['participant_id'] == row['opponent_id']]
            done.update(r['id'] for r in mirror)
