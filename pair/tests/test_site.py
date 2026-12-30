import os
import subprocess
import sys

from django.conf import settings
from django.test import SimpleTestCase
from django.urls import resolve, Resolver404

from pair import views


class RouteTests(SimpleTestCase):

    def test_spa_routes(self):
        for url in ('/', '/tournament/', '/tournament/galle-open/', '/tournament/galle-open/round/3/',
                    '/tournament', '/new/', '/import/'):
            self.assertIs(resolve(url).func, views.home, url)

    def test_old_form_pages_are_gone(self):
        with self.assertRaises(Resolver404):
            resolve('/start/')
        with self.assertRaises(Resolver404):
            resolve('/newsletter/')

    def test_other_routes(self):
        self.assertEqual(resolve('/accounts/login/').url_name, 'login')
        self.assertEqual(resolve('/accounts/logout/').url_name, 'logout')
        self.assertEqual(resolve('/admin/').app_name, 'admin')
        self.assertEqual(resolve('/api/me/').url_name, 'me')
        self.assertEqual(resolve('/api/upload/').url_name, 'upload')
        self.assertEqual(resolve('/api/player/').url_name, 'player-list')
        self.assertEqual(resolve('/api/player/search/').url_name, 'player-search')
        self.assertEqual(resolve('/api/7/pair/').url_name, 'pair')
        self.assertEqual(resolve('/api/7/results/').url_name, 'result-list')
        self.assertEqual(resolve('/api/7/participant/3/').url_name, 'participant-detail')
        self.assertEqual(resolve('/api/galle-open/').url_name, 'tournament-detail')
        self.assertEqual(resolve('/api/').url_name, 'tournament-list')


class SettingsTests(SimpleTestCase):

    def settings_with(self, **env):
        ''' Loads the settings in a fresh interpreter with the given environment '''
        code = ('import json; from pair import settings as s; '
                'print(json.dumps([s.DEBUG, s.SECRET_KEY, s.ALLOWED_HOSTS, str(s.DATABASES["default"]["NAME"])]))')
        environ = {k: v for k, v in os.environ.items() if not k.startswith('GALLE_')}
        environ.update(env)
        return subprocess.run([sys.executable, '-c', code], cwd=settings.BASE_DIR, env=environ,
                              capture_output=True, text=True)

    def test_debug_is_off_by_default(self):
        ''' A deployment that sets nothing but the key must not run in debug mode '''
        import json
        debug, key, hosts, db = json.loads(self.settings_with(GALLE_SECRET_KEY='s3cret').stdout)
        self.assertFalse(debug)
        # and with nothing at all it refuses to start rather than use a known key
        result = self.settings_with()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('GALLE_SECRET_KEY', result.stderr)

    def test_development_defaults(self):
        import json
        debug, key, hosts, db = json.loads(self.settings_with(GALLE_DEBUG='1').stdout)
        self.assertTrue(debug)
        self.assertTrue(key)
        self.assertEqual(hosts, [])
        self.assertTrue(db.endswith('db.sqlite3'))

    def test_environment(self):
        import json
        result = self.settings_with(GALLE_DEBUG='0', GALLE_SECRET_KEY='s3cret',
                                    GALLE_ALLOWED_HOSTS='example.com, www.example.com',
                                    GALLE_DB_PATH='/tmp/elsewhere.sqlite3')
        debug, key, hosts, db = json.loads(result.stdout)
        self.assertFalse(debug)
        self.assertEqual(key, 's3cret')
        self.assertEqual(hosts, ['example.com', 'www.example.com'])
        self.assertEqual(db, '/tmp/elsewhere.sqlite3')

    def test_production_needs_a_secret_key(self):
        result = self.settings_with(GALLE_DEBUG='false')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('GALLE_SECRET_KEY', result.stderr)
