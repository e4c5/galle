import os
import tempfile
from io import StringIO

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase

from pair.models import Participant, Player, RoundResult, Tournament, TournamentRound
from tools import plinrat, tsh_to_json

DATA = os.path.join(os.path.dirname(__file__), 'data')
AT_FILE = os.path.join(DATA, 'a.t')
CONFIG_FILE = os.path.join(DATA, 'config.tsh')

SMALL_CONFIG = '''
config event_name = "Capped Open"
config event_date = "June 1-2, 2019"
config spread_cap = [100, 150]   # per round
autopair a 0 1 ns 0 0 a
autopair a 1 2 ns 0 1 a
autopair a 2 3 koth 2 2 a
'''

# Four players, three rounds; the third has been paired but not played yet. Carol has withdrawn
SMALL_DATA = '''
Alice Able      1500 2 3 4; 500 400 ; p12 1 2 1
Bob Baker       1400 1 4 3; 300 450 ; p12 2 1 2
Carol Clark     1300 4 1 2; 420 380 ; p12 1 1 1; off 1
Dave Dunn       1200 3 2 1; 410 450 ; p12 2 2 2
'''


def read(path):
    with open(path) as f:
        return f.read()


class ParseTests(TestCase):

    def test_process_at(self):
        players = tsh_to_json.tsh_to_json(AT_FILE)
        self.assertEqual(9, len(players))
        self.assertEqual("bye", players[0]['name'])
        amanda = players[1]
        self.assertEqual(amanda['name'], 'Amanda Hoffman')
        self.assertEqual(amanda['old_rating'], '1071')
        self.assertEqual(len(amanda['opponents']), 16)
        self.assertEqual(amanda['opponents'][:4], ['5', '5', '3', '3'])
        self.assertEqual(amanda['scores'][:2], ['539', '535'])
        self.assertEqual(amanda['p12'][:3], ['2', '1', '2'])
        self.assertEqual(amanda['newr'][-1], '1072')
        self.assertFalse(amanda['off'])

    def test_junk_is_ignored(self):
        players = tsh_to_json.tsh_to_json_data(['', '   ', '# a comment', 'Just Entered 1200',
                                                'Solo Player 1200 ; ;'])
        self.assertEqual([p['name'] for p in players], ['bye', 'Just Entered', 'Solo Player'])
        self.assertEqual(players[1]['scores'], [])
        self.assertEqual(players[2]['opponents'], [])

    def test_line_that_is_not_a_player_is_refused(self):
        ''' Leaving it out would renumber every player after it '''
        for junk in ('no rating here', 'Name 1200 x y ; 400 300', '; 400 300'):
            with self.assertRaises(tsh_to_json.TSHImportError) as raised:
                tsh_to_json.tsh_to_json_data(['Solo Player 1200 ; ;', junk])
            self.assertIn('Line 2', str(raised.exception))

    def test_round_trip(self):
        players = tsh_to_json.tsh_to_json(AT_FILE)
        lines = tsh_to_json.json_to_tsh(players)
        self.assertEqual(len(lines), 8)
        self.assertIn('; p12 2 1 2', lines[0])
        again = tsh_to_json.tsh_to_json_data(lines)
        for one, two in zip(players[1:], again[1:]):
            for key in ('name', 'old_rating', 'opponents', 'scores', 'p12'):
                self.assertEqual(one[key], two[key])

    def test_parse_config(self):
        config = tsh_to_json.parse_config(SMALL_CONFIG)
        self.assertEqual(config['name'], 'Capped Open')
        self.assertEqual(config['start_date'], '2019-06-01')
        self.assertEqual(config['spread_caps'], {1: 100, 2: 150})
        self.assertEqual([r['round_no'] for r in config['rounds']], [1, 2, 3])
        self.assertEqual([r['pairing_system'] for r in config['rounds']], ['SWISS', 'SWISS', 'KOTH'])
        self.assertEqual(config['rounds'][2]['repeats'], 2)
        self.assertEqual(config['rounds'][2]['based_on'], 2)

        config = tsh_to_json.parse_config('config spread_cap = 250\nconfig event_name = "X"')
        self.assertEqual(config['default_cap'], 250)
        self.assertEqual(tsh_to_json.spread_cap_for(config, 7), 250)

    def test_dates(self):
        for text, expected in [('May 25, 2019', '2019-05-25'), ('May 25-26, 2019', '2019-05-25'),
                               ('Dec 7 & 8, 2019', '2019-12-07'), ('2019-05-25', '2019-05-25'),
                               ('some day', 'some day')]:
            self.assertEqual(tsh_to_json.parse_date(text), expected)

    def test_process_config(self):
        data = read(CONFIG_FILE)
        tourney, created = tsh_to_json.process_config_tsh(data)
        self.assertTrue(created)
        self.assertEqual(tourney.name, 'Round Robin Tournament')
        self.assertEqual(tourney.start_date, '2019-05-25')
        self.assertEqual(tourney.slug, 'round-robin-tournament')
        self.assertEqual(
            list(tourney.rounds.values_list('round_no', 'pairing_system', 'repeats', 'based_on')),
            [(15, 'KOTH', 4, 15), (16, 'KOTH', 4, 16)])

        tourney, created = tsh_to_json.process_config_tsh(data)
        self.assertFalse(created)
        self.assertEqual(1, Tournament.objects.count())
        self.assertEqual(2, TournamentRound.objects.count())

    def test_config_without_a_name(self):
        with self.assertRaises(tsh_to_json.TSHImportError):
            tsh_to_json.process_config_tsh('config max_rounds = 5\n')
        self.assertEqual(Tournament.objects.count(), 0)


class ImportTests(TestCase):

    def test_import_sample(self):
        tourney, _ = tsh_to_json.process_config_tsh(read(CONFIG_FILE))
        tsh_to_json.import_tournament(tsh_to_json.tsh_to_json(AT_FILE), tourney)

        self.assertEqual(tourney.participants.count(), 8)
        self.assertEqual(tourney.num_rounds, 16)
        self.assertEqual(tourney.current_round, 16)
        self.assertTrue(tourney.is_round_complete(16))
        self.assertEqual(RoundResult.objects.count(), 8 * 16)
        self.assertEqual(tourney.rounds.get(round_no=3).pairing_system, 'MANUAL')
        self.assertEqual(tourney.rounds.get(round_no=15).pairing_system, 'KOTH')

        participants = list(tourney.participants.select_related('player').order_by('position'))
        self.assertEqual([p.position for p in participants], list(range(1, 9)))
        self.assertEqual(sum(p.wins for p in participants), 64)
        self.assertEqual(sum(p.spread for p in participants), 0)
        self.assertEqual({p.games for p in participants}, {16})

        # each row has the spread of its own game, not a running total
        for row in RoundResult.objects.all():
            self.assertEqual(row.spread, row.score_for - row.score_against)

        amanda = tourney.participants.get(player__full_name='Amanda Hoffman')
        rows = list(RoundResult.objects.filter(participant=amanda).order_by('game__round_no'))
        self.assertEqual((rows[0].score_for, rows[0].score_against), (539, 362))
        self.assertEqual(rows[0].opponent.player.full_name, 'Nicole Salazar')
        self.assertEqual([r.first for r in rows[:3]], [2, 1, 2])
        self.assertEqual(amanda.old_rating, 1071)
        self.assertEqual(amanda.new_rating, 1072)
        self.assertEqual(amanda.seed, 1)
        self.assertEqual(amanda.wins, sum(1 for r in rows if r.score_for > r.score_against)
                         + sum(0.5 for r in rows if r.score_for == r.score_against))
        self.assertEqual(amanda.spread, sum(r.score_for - r.score_against for r in rows))

        # the mirror rows agree with each other
        for row in rows:
            mirror = RoundResult.objects.get(game=row.game, participant=row.opponent, opponent=amanda)
            self.assertEqual((mirror.score_for, mirror.score_against, mirror.spread),
                             (row.score_against, row.score_for, -row.spread))

    def test_same_as_live_entry(self):
        ''' Saving an imported row again changes nothing: one way of working out the standings '''
        tourney, _ = tsh_to_json.process_config_tsh(read(CONFIG_FILE))
        tsh_to_json.import_tournament(tsh_to_json.tsh_to_json(AT_FILE), tourney)
        before = list(tourney.participants.order_by('id').values_list('wins', 'spread', 'games', 'position'))
        spreads = list(RoundResult.objects.order_by('id').values_list('spread', flat=True))
        for row in RoundResult.objects.filter(game__round_no__in=[1, 9, 16]):
            row.save()
        after = list(tourney.participants.order_by('id').values_list('wins', 'spread', 'games', 'position'))
        self.assertEqual(before, after)
        self.assertEqual(spreads, list(RoundResult.objects.order_by('id').values_list('spread', flat=True)))

    def test_spread_caps_byes_and_unplayed_games(self):
        tourney, created = tsh_to_json.process_config_tsh(SMALL_CONFIG)
        tsh_to_json.import_tournament(tsh_to_json.tsh_to_json_data(SMALL_DATA.splitlines()), tourney)

        self.assertEqual(list(tourney.rounds.values_list('round_no', 'spread_cap')),
                         [(1, 100), (2, 150), (3, None)])
        people = {p.player.full_name: p for p in tourney.participants.select_related('player')}
        self.assertEqual(set(people), {'Alice Able', 'Bob Baker', 'Carol Clark', 'Dave Dunn'})

        def row(name, round_no):
            return RoundResult.objects.get(participant=people[name], game__round_no=round_no)

        # round one: 500-300 is capped at 100, 420-410 is not
        self.assertEqual(row('Alice Able', 1).spread, 100)
        self.assertEqual(row('Bob Baker', 1).spread, -100)
        self.assertEqual(row('Carol Clark', 1).spread, 10)
        # round two: 400-380 and 450-450
        self.assertEqual(row('Alice Able', 2).spread, 20)
        self.assertEqual(row('Bob Baker', 2).spread, 0)
        # round three has been paired, nothing more
        third = row('Alice Able', 3)
        self.assertIsNone(third.score_for)
        self.assertEqual(third.opponent, people['Dave Dunn'])
        self.assertEqual((third.first, row('Dave Dunn', 3).first), (1, 2))

        alice, bob, carol, dave = (people[n] for n in ('Alice Able', 'Bob Baker', 'Carol Clark', 'Dave Dunn'))
        self.assertEqual((alice.wins, alice.spread, alice.games, alice.position), (2, 120, 2, 1))
        self.assertEqual((carol.wins, carol.spread, carol.games, carol.position), (1, -10, 2, 2))
        self.assertEqual((bob.wins, bob.spread, bob.games, bob.position), (0.5, -100, 2, 4))
        self.assertEqual((dave.wins, dave.spread, dave.games, dave.position), (0.5, -10, 2, 3))
        self.assertEqual(carol.offed, 1)
        self.assertEqual(tourney.current_round, 3)
        self.assertTrue(tourney.is_round_complete(2))
        self.assertFalse(tourney.is_round_complete(3))

    def test_bye(self):
        data = ['Alice Able 1500 2 0; 400 50;', 'Bob Baker 1400 1 3; 300 420;',
                'Carol Clark 1300 0 2; -50 380;']
        tourney, _ = tsh_to_json.process_config_tsh(SMALL_CONFIG)
        tsh_to_json.import_tournament(tsh_to_json.tsh_to_json_data(data), tourney)

        people = {p.player.full_name: p for p in tourney.participants.select_related('player')}
        self.assertEqual(set(people), {'Alice Able', 'Bob Baker', 'Carol Clark', 'Bye'})
        bye = RoundResult.objects.get(participant=people['Alice Able'], game__round_no=2)
        self.assertEqual((bye.opponent, bye.score_for, bye.score_against, bye.spread),
                         (people['Bye'], 50, 0, 50))
        forfeit = RoundResult.objects.get(participant=people['Carol Clark'], game__round_no=1)
        self.assertEqual((forfeit.score_for, forfeit.score_against, forfeit.spread), (0, 50, -50))
        self.assertEqual(RoundResult.objects.count(), 8)

        self.assertEqual((people['Alice Able'].wins, people['Alice Able'].spread), (2, 150))
        self.assertEqual((people['Carol Clark'].wins, people['Carol Clark'].spread), (0, -90))
        self.assertEqual(sorted(p.position for n, p in people.items() if n != 'Bye'), [1, 2, 3])

    def test_bad_data(self):
        tourney, _ = tsh_to_json.process_config_tsh(SMALL_CONFIG)
        for data in ([], ['nothing useful'], ['Alice Able 1500 7; 400;', 'Bob Baker 1400 1; 300;'],
                     ['Alice Able 1500 2; 4x0;', 'Bob Baker 1400 1; 300;']):
            with self.assertRaises(tsh_to_json.TSHImportError):
                tsh_to_json.import_tournament(tsh_to_json.tsh_to_json_data(data), tourney)
            self.assertEqual(RoundResult.objects.count(), 0)
            self.assertEqual(Participant.objects.count(), 0)

    def test_management_command(self):
        out = StringIO()
        call_command('tsh', CONFIG_FILE, AT_FILE, stdout=out)
        self.assertIn('Imported Round Robin Tournament (8 players)', out.getvalue())
        self.assertEqual(RoundResult.objects.count(), 128)

        with self.assertRaises(CommandError):
            call_command('tsh', CONFIG_FILE, AT_FILE, stdout=out)
        self.assertEqual(RoundResult.objects.count(), 128)
        with self.assertRaises(CommandError):
            call_command('tsh', '/no/such/file', AT_FILE, stdout=out)


class RatingListTests(TestCase):
    '''
    There is no sample RT2 file; this is the layout that the old code implied
    '''
    lines = [
        'National rating list 20190601',
        '   1 SL  Hayati Rassool           120  948',
        '   2 SL  Rassool, Someone          15 1204',
        '   3 IN  New Person                 0  500',
        '',
        'garbage',
    ]

    def write(self, lines):
        handle = tempfile.NamedTemporaryFile('w', suffix='.RT2', delete=False)
        self.addCleanup(os.unlink, handle.name)
        with handle:
            handle.write('\n'.join(lines) + '\n')
        return handle.name

    def test_import(self):
        Player.objects.create(full_name='Hayati Rassool', national_rating=900)
        self.assertEqual(plinrat.old_rating(self.write(self.lines)), 3)

        hayati = Player.objects.get(slug='hayati-rassool')
        self.assertEqual((hayati.national_rating, hayati.national_games), (948, 120))
        self.assertEqual(str(hayati.last_national), '2019-06-01')
        self.assertEqual(Player.objects.get(slug='someone-rassool').national_rating, 1204)
        self.assertEqual(Player.objects.get(slug='new-person').country, 'IN')

    def test_older_list_does_not_overwrite(self):
        path = self.write(self.lines)
        plinrat.old_rating(path)
        older = ['National rating list 20180101', '   1 SL  Hayati Rassool           100  901']
        self.assertEqual(plinrat.old_rating(self.write(older)), 0)
        self.assertEqual(Player.objects.get(slug='hayati-rassool').national_rating, 948)

    def test_command(self):
        out = StringIO()
        call_command('ratings', self.write(self.lines), stdout=out)
        self.assertIn('Updated 3 players', out.getvalue())
        with self.assertRaises(CommandError):
            call_command('ratings', self.write(['no date here']), stdout=out)
