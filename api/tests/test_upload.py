import os

from django.core.files.uploadedfile import SimpleUploadedFile

from pair.models import Participant, RoundResult, Tournament, TournamentRound
from tools.tests import test_tsh

from api.tests.util import ApiTestCase


class UploadTests(ApiTestCase):

    def upload(self, config=None, data=None, client=None, **names):
        files = {}
        if config is not False:
            files['config'] = SimpleUploadedFile(
                names.get('config_name', 'config.tsh'),
                config if config is not None else test_tsh.read(test_tsh.CONFIG_FILE).encode())
        if data is not False:
            files['data'] = SimpleUploadedFile(
                names.get('data_name', 'a.t'),
                data if data is not None else test_tsh.read(test_tsh.AT_FILE).encode())
        return (client or self.client).post('/api/upload/', files, format='multipart')

    def counts(self):
        return (Tournament.objects.count(), TournamentRound.objects.count(),
                Participant.objects.count(), RoundResult.objects.count())

    def test_upload_once_only(self):
        '''
        A new tournament used to be refused (and left behind empty), after
        which every further upload added the results once more.
        '''
        response = self.upload()
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data, {'status': 'ok', 'slug': 'round-robin-tournament'})
        self.assertEqual(self.counts(), (1, 16, 8, 128))

        for _ in range(2):
            response = self.upload()
            self.assertEqual(response.status_code, 400)
            self.assertEqual(set(response.data), {'error'})
            self.assertIn('exists', response.data['error'])
            self.assertEqual(self.counts(), (1, 16, 8, 128))

    def test_imported_tournament_through_the_api(self):
        self.upload()
        detail = self.anon.get('/api/round-robin-tournament/').data
        self.assertEqual((detail['num_rounds'], detail['current_round']), (16, 16))
        standings = self.anon.get('/api/{0}/participant/'.format(detail['id'])).data
        self.assertEqual(len(standings), 8)
        self.assertEqual(sum(p['wins'] for p in standings), 64)
        self.assertEqual(sum(p['spread'] for p in standings), 0)
        results = self.anon.get('/api/{0}/results/'.format(detail['id']), {'round': 16}).data
        self.assertEqual(len(results), 8)
        for row in results:
            self.assertEqual(row['spread'], row['score_for'] - row['score_against'])

    def test_spread_caps_are_applied(self):
        response = self.upload(config=test_tsh.SMALL_CONFIG.encode(), data=test_tsh.SMALL_DATA.encode())
        self.assertEqual(response.status_code, 200, response.data)
        tid = Tournament.objects.get(slug=response.data['slug']).id
        first = self.client.get('/api/{0}/results/'.format(tid), {'round': 1}).data
        by_name = {r['participant']: r for r in first}
        self.assertEqual((by_name['Alice Able']['score_for'], by_name['Alice Able']['score_against']), (500, 300))
        self.assertEqual(by_name['Alice Able']['spread'], 100)
        self.assertEqual(by_name['Bob Baker']['spread'], -100)
        standings = self.client.get('/api/{0}/participant/'.format(tid)).data
        self.assertEqual([(p['player']['full_name'], p['wins'], p['spread']) for p in standings],
                         [('Alice Able', 2, 120), ('Carol Clark', 1, -10), ('Dave Dunn', 0.5, -10),
                          ('Bob Baker', 0.5, -100)])

    def test_nothing_is_left_behind_when_the_data_is_bad(self):
        for data in (b'', b'rubbish', b'Alice Able 1500 9; 400;\nBob Baker 1400 1; 300;\n', b'\xff\xfe\x00'):
            response = self.upload(data=data)
            self.assertEqual(response.status_code, 400, data)
            self.assertIn('error', response.data)
            self.assertEqual(self.counts(), (0, 0, 0, 0))

        response = self.upload(config=b'config max_rounds = 4\n')
        self.assertEqual(response.status_code, 400)
        self.assertEqual(self.counts(), (0, 0, 0, 0))

    def test_missing_files(self):
        for kwargs in ({'config': False}, {'data': False}, {'config': False, 'data': False}):
            response = self.upload(**kwargs)
            self.assertEqual(response.status_code, 400)
            self.assertIn('error', response.data)

    def test_too_big(self):
        response = self.upload(config=b'#' * (100 * 1024 + 1))
        self.assertEqual(response.status_code, 400)
        self.assertIn('Max size', response.data['error'])

    def test_anonymous(self):
        self.assertEqual(self.upload(client=self.anon).status_code, 403)
        self.assertEqual(self.counts(), (0, 0, 0, 0))

    def test_wrong_files_get_a_clear_message(self):
        ''' The files are recognised by what is in them, not by their names '''
        config = test_tsh.read(test_tsh.CONFIG_FILE).encode()
        data = test_tsh.read(test_tsh.AT_FILE).encode()
        before = self.counts()

        swapped = self.upload(config=data, data=config)
        self.assertEqual(swapped.status_code, 400)
        self.assertIn('event name', swapped.data['error'])

        twice = self.upload(config=config, data=config)
        self.assertEqual(twice.status_code, 400)
        self.assertIn('is not a player', twice.data['error'])
        self.assertEqual(self.counts(), before)

        # one bad line must not shift the numbering of everybody after it
        lines = data.decode().splitlines()
        lines[2] = 'this is not a player; 1 2 3'
        damaged = self.upload(data='\n'.join(lines).encode())
        self.assertEqual(damaged.status_code, 400)
        self.assertIn('Line 3', damaged.data['error'])
        self.assertEqual(self.counts(), before)

        # a second division of TSH is b.t, c.t ...: any name will do
        renamed = self.upload(config_name='my-event.tsh', data_name='b.t')
        self.assertEqual(renamed.status_code, 200)

    def test_date_that_is_not_understood(self):
        config = test_tsh.read(test_tsh.CONFIG_FILE).replace('"May 25, 2019"', '"some day soon"').encode()
        before = self.counts()
        response = self.upload(config=config)
        self.assertEqual(response.status_code, 400)
        self.assertIn('some day soon', response.data['error'])
        self.assertEqual(self.counts(), before)

        # the right shape is not enough, it has to be a day of the calendar
        config = test_tsh.read(test_tsh.CONFIG_FILE).replace('"May 25, 2019"', '"2019-02-31"').encode()
        response = self.upload(config=config)
        self.assertEqual(response.status_code, 400)
        self.assertIn('2019-02-31', response.data['error'])
        self.assertEqual(self.counts(), before)
