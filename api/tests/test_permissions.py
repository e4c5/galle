from rest_framework.test import APIClient

from pair.models import Participant, Player, Tournament

from api.tests.util import ApiTestCase


class PermissionTests(ApiTestCase):

    def setUp(self):
        super().setUp()
        self.tournament = self.create_tournament()
        self.tid = self.tournament['id']
        self.participants = self.register(self.tournament, self.create_players(4))
        self.rows = self.client.post('/api/{0}/pair/'.format(self.tid), {}, 'json').data

    def test_anonymous_can_read(self):
        for url in ['/api/', '/api/3round/', '/api/me/', '/api/player/', '/api/player/search/?q=play',
                    '/api/player/{0}/'.format(Player.objects.first().id),
                    '/api/{0}/participant/'.format(self.tid),
                    '/api/{0}/participant/{1}/'.format(self.tid, self.participants[0]['id']),
                    '/api/{0}/results/'.format(self.tid),
                    '/api/{0}/results/?round=1'.format(self.tid),
                    '/api/{0}/results/{1}/'.format(self.tid, self.rows[0]['id'])]:
            response = self.anon.get(url)
            self.assertEqual(response.status_code, 200, url)

    def test_anonymous_cannot_write(self):
        pid = self.participants[0]['id']
        rid = self.rows[0]['id']
        scores = {'score_for': 400, 'score_against': 300}
        attempts = [
            ('post', '/api/', self.simple),
            ('put', '/api/3round/', self.simple),
            ('patch', '/api/3round/', {'name': 'Hacked'}),
            ('delete', '/api/3round/', None),
            ('post', '/api/player/', {'full_name': 'Mallory'}),
            ('patch', '/api/player/{0}/'.format(Player.objects.first().id), {'full_name': 'Mallory'}),
            ('post', '/api/{0}/participant/'.format(self.tid), {'player_id': 1}),
            ('patch', '/api/{0}/participant/{1}/'.format(self.tid, pid), {'offed': 1}),
            ('delete', '/api/{0}/participant/{1}/'.format(self.tid, pid), None),
            ('patch', '/api/{0}/results/{1}/'.format(self.tid, rid), scores),
            ('put', '/api/{0}/results/{1}/'.format(self.tid, rid), scores),
            ('post', '/api/{0}/pair/'.format(self.tid), {}),
            ('delete', '/api/{0}/pair/'.format(self.tid), None),
            ('post', '/api/upload/', {}),
        ]
        for method, url, body in attempts:
            response = getattr(self.anon, method)(url, body, 'json')
            self.assertEqual(response.status_code, 403, '{0} {1}'.format(method, url))

        self.assertEqual(Tournament.objects.get().name, '3round')
        self.assertEqual(Participant.objects.filter(offed=1).count(), 0)
        self.assertFalse(Player.objects.filter(full_name='Mallory').exists())

    def test_me(self):
        response = self.anon.get('/api/me/')
        self.assertEqual(response.data, {'username': None, 'is_authenticated': False})
        self.assertIn('csrftoken', response.cookies)

        response = self.client.get('/api/me/')
        self.assertEqual(response.data, {'username': 'director', 'is_authenticated': True})
        self.assertIn('csrftoken', response.cookies)

    def test_writes_need_the_csrf_token(self):
        client = APIClient(enforce_csrf_checks=True)
        self.assertTrue(client.login(username='director', password='secret'))
        token = client.get('/api/me/').cookies['csrftoken'].value

        body = {'full_name': 'New Player'}
        self.assertEqual(client.post('/api/player/', body, 'json').status_code, 403)
        response = client.post('/api/player/', body, 'json', HTTP_X_CSRFTOKEN=token)
        self.assertEqual(response.status_code, 201)

    def test_login_and_logout_pages(self):
        client = self.client_class()
        response = client.get('/accounts/login/')
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'name="username"')
        self.assertContains(response, 'name="password"')
        self.assertContains(response, 'csrfmiddlewaretoken')

        response = client.post('/accounts/login/', {'username': 'director', 'password': 'wrong'})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "didn't match")

        response = client.post('/accounts/login/', {'username': 'director', 'password': 'secret'})
        self.assertRedirects(response, '/', fetch_redirect_response=False)
        self.assertTrue(client.get('/api/me/').data['is_authenticated'])

        response = client.post('/accounts/logout/')
        self.assertRedirects(response, '/', fetch_redirect_response=False)
        self.assertFalse(client.get('/api/me/').data['is_authenticated'])
