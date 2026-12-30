from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase


class PerGameSpreadMigrationTests(TransactionTestCase):
    '''
    0012 turns running totals of the spread into per-game spreads. The totals
    of the participants have to be rebuilt with them.
    '''
    before = [('pair', '0011_standings_cleanup')]
    after = [('pair', '0012_per_game_spread')]

    def migrate(self, target):
        executor = MigrationExecutor(connection)
        executor.migrate(target)
        return MigrationExecutor(connection).loader.project_state(target).apps

    def tearDown(self):
        executor = MigrationExecutor(connection)
        executor.migrate(executor.loader.graph.leaf_nodes())

    def test_spreads_and_standings(self):
        apps = self.migrate(self.before)
        Player = apps.get_model('pair', 'Player')
        Tournament = apps.get_model('pair', 'Tournament')
        TournamentRound = apps.get_model('pair', 'TournamentRound')
        Participant = apps.get_model('pair', 'Participant')
        RoundResult = apps.get_model('pair', 'RoundResult')

        tournament = Tournament.objects.create(name='Old Open', slug='old-open', start_date='2019-05-25')
        rounds = [TournamentRound.objects.create(tournament=tournament, round_no=n, spread_cap=cap,
                                                 pairing_system='MANUAL')
                  for n, cap in ((1, 100), (2, None))]
        # stale totals and positions, as an import of running totals left them
        ann, bob = [Participant.objects.create(
            tournament=tournament, player=Player.objects.create(full_name=name, slug=name.lower()),
            old_rating=rating, games=0, wins=wins, spread=spread, position=position)
            for name, rating, wins, spread, position in (('Ann', 1500, 0, -999, 2), ('Bob', 1400, 2, 999, 1))]

        # round 1: Ann 500 Bob 300 (capped at 100); round 2: Bob 420 Ann 400.
        # The rows carry the running totals of the uncapped spread.
        for game, one, two, score_for, score_against, running in (
                (rounds[0], ann, bob, 500, 300, 200), (rounds[0], bob, ann, 300, 500, -200),
                (rounds[1], ann, bob, 400, 420, 180), (rounds[1], bob, ann, 420, 400, -180)):
            RoundResult.objects.create(tournament=tournament, game=game, participant=one, opponent=two,
                                       score_for=score_for, score_against=score_against, spread=running)

        apps = self.migrate(self.after)
        RoundResult = apps.get_model('pair', 'RoundResult')
        Participant = apps.get_model('pair', 'Participant')

        spreads = list(RoundResult.objects.order_by('id').values_list('spread', flat=True))
        self.assertEqual(spreads, [100, -100, -20, 20])

        ann, bob = Participant.objects.get(pk=ann.pk), Participant.objects.get(pk=bob.pk)
        self.assertEqual((ann.games, ann.wins, ann.spread, ann.position), (2, 1, 80, 1))
        self.assertEqual((bob.games, bob.wins, bob.spread, bob.position), (2, 1, -80, 2))


class OneGameARoundMigrationTests(PerGameSpreadMigrationTests):
    ''' 0013 removes results that were imported twice before forbidding them '''
    before = [('pair', '0012_per_game_spread')]
    after = [('pair', '0013_one_game_a_round')]

    def test_spreads_and_standings(self):
        apps = self.migrate(self.before)
        Player = apps.get_model('pair', 'Player')
        Tournament = apps.get_model('pair', 'Tournament')
        TournamentRound = apps.get_model('pair', 'TournamentRound')
        Participant = apps.get_model('pair', 'Participant')
        RoundResult = apps.get_model('pair', 'RoundResult')

        tournament = Tournament.objects.create(name='Twice', slug='twice', start_date='2019-05-25')
        rnd = TournamentRound.objects.create(tournament=tournament, round_no=1, pairing_system='MANUAL')
        # the totals count every game twice
        ann, bob = [Participant.objects.create(
            tournament=tournament, player=Player.objects.create(full_name=name, slug=name.lower()),
            games=2, wins=wins, spread=spread, position=position)
            for name, wins, spread, position in (('Ann', 2, 200, 1), ('Bob', 0, -200, 2))]
        for _ in range(2):
            RoundResult.objects.create(tournament=tournament, game=rnd, participant=ann, opponent=bob,
                                       score_for=450, score_against=350, spread=100)
            RoundResult.objects.create(tournament=tournament, game=rnd, participant=bob, opponent=ann,
                                       score_for=350, score_against=450, spread=-100)

        apps = self.migrate(self.after)
        RoundResult = apps.get_model('pair', 'RoundResult')
        Participant = apps.get_model('pair', 'Participant')
        self.assertEqual(RoundResult.objects.count(), 2)
        ann, bob = Participant.objects.get(pk=ann.pk), Participant.objects.get(pk=bob.pk)
        self.assertEqual((ann.games, ann.wins, ann.spread), (1, 1, 100))
        self.assertEqual((bob.games, bob.wins, bob.spread), (1, 0, -100))
