from io import StringIO

from django.core.management import call_command
from django.test import TestCase

from pair.models import (NameCorrection, Participant, Player, RoundResult, Tournament,
                         TournamentRound)
from pair.tests.util import add_player, make_tournament


class ScoringTests(TestCase):

    def setUp(self):
        self.tournament = make_tournament(4, 3, spread_cap=None)
        self.rounds = {r.round_no: r for r in self.tournament.rounds.all()}
        self.p = list(self.tournament.participants.order_by('id'))

    def game(self, one, two, round_no=1):
        ''' The two rows of an unplayed game '''
        rnd = self.rounds[round_no]
        row = RoundResult.objects.create(tournament=self.tournament, game=rnd,
                                         participant=one, opponent=two, first=1)
        mirror = RoundResult.objects.create(tournament=self.tournament, game=rnd,
                                            participant=two, opponent=one, first=2)
        return row, mirror

    def reload(self, *objs):
        for obj in objs:
            obj.refresh_from_db()

    def test_unplayed_rows_can_be_saved_and_are_not_ties(self):
        self.game(self.p[0], self.p[1])
        self.reload(*self.p)
        for participant in self.p:
            self.assertEqual(participant.wins, 0)
            self.assertEqual(participant.games, 0)
            self.assertEqual(participant.spread, 0)

    def test_win_is_stored_with_its_spread(self):
        ''' A 500-300 win used to end up as half a win with a spread of 0 '''
        row, mirror = self.game(self.p[0], self.p[1])
        row.score_for, row.score_against = 500, 300
        row.save()

        self.reload(row, mirror, *self.p)
        self.assertEqual(row.spread, 200)
        self.assertEqual((mirror.score_for, mirror.score_against, mirror.spread), (300, 500, -200))
        self.assertEqual((self.p[0].wins, self.p[0].spread, self.p[0].games), (1, 200, 1))
        self.assertEqual((self.p[1].wins, self.p[1].spread, self.p[1].games), (0, -200, 1))

    def test_saving_the_losers_row(self):
        row, mirror = self.game(self.p[0], self.p[1])
        mirror.score_for, mirror.score_against = 310, 420
        mirror.save()

        self.reload(row, *self.p)
        self.assertEqual((row.score_for, row.score_against, row.spread), (420, 310, 110))
        self.assertEqual(self.p[0].wins, 1)
        self.assertEqual(self.p[1].wins, 0)

    def test_spread_cap(self):
        TournamentRound.objects.filter(tournament=self.tournament).update(spread_cap=150)
        self.rounds = {r.round_no: r for r in self.tournament.rounds.all()}
        row, mirror = self.game(self.p[0], self.p[1])
        row.score_for, row.score_against = 600, 300
        row.save()
        row2, mirror2 = self.game(self.p[2], self.p[3])
        row2.score_for, row2.score_against = 400, 300  # under the cap
        row2.save()

        self.reload(row, mirror, row2, mirror2, *self.p)
        self.assertEqual(row.spread, 150)
        self.assertEqual(mirror.spread, -150)
        self.assertEqual(row2.spread, 100)
        self.assertEqual(mirror2.spread, -100)
        self.assertEqual(self.p[0].spread, 150)
        self.assertEqual(self.p[1].spread, -150)

    def test_capped_spread(self):
        self.assertEqual(RoundResult.capped_spread(500, 300), 200)
        self.assertEqual(RoundResult.capped_spread(500, 300, 100), 100)
        self.assertEqual(RoundResult.capped_spread(300, 500, 100), -100)
        self.assertEqual(RoundResult.capped_spread(300, 350, 100), -50)
        self.assertEqual(RoundResult.capped_spread(None, None, 100), 0)
        self.assertEqual(RoundResult.capped_spread(400, 400, 100), 0)

    def test_tie(self):
        row, _ = self.game(self.p[0], self.p[1])
        row.score_for, row.score_against = 400, 400
        row.save()
        self.reload(*self.p)
        self.assertEqual(self.p[0].wins, 0.5)
        self.assertEqual(self.p[1].wins, 0.5)
        self.assertEqual(self.p[0].spread, 0)

    def test_totals_and_positions(self):
        a, b, c, d = self.p
        for one, two, score_for, score_against, rnd in [
                (a, b, 450, 400, 1), (c, d, 500, 300, 1),
                (a, c, 380, 420, 2), (b, d, 400, 400, 2)]:
            row, _ = self.game(one, two, rnd)
            row.score_for, row.score_against = score_for, score_against
            row.save()
        # round three is paired but not played
        self.game(a, d, 3)
        self.game(b, c, 3)

        self.reload(a, b, c, d)
        self.assertEqual((c.wins, c.spread, c.games, c.position), (2, 240, 2, 1))
        self.assertEqual((a.wins, a.spread, a.games, a.position), (1, 10, 2, 2))
        self.assertEqual((b.wins, b.spread, b.games, b.position), (0.5, -50, 2, 3))
        self.assertEqual((d.wins, d.spread, d.games, d.position), (0.5, -200, 2, 4))

    def test_correcting_and_clearing_a_score(self):
        row, mirror = self.game(self.p[0], self.p[1])
        row.score_for, row.score_against = 500, 300
        row.save()
        row.score_for, row.score_against = 300, 500
        row.save()
        self.reload(*self.p)
        self.assertEqual((self.p[0].wins, self.p[0].spread), (0, -200))
        self.assertEqual((self.p[1].wins, self.p[1].spread, self.p[1].position), (1, 200, 1))

        row.score_for = row.score_against = None
        row.save()
        self.reload(mirror, *self.p)
        self.assertIsNone(mirror.score_for)
        self.assertEqual(mirror.spread, 0)
        self.assertEqual((self.p[1].wins, self.p[1].spread, self.p[1].games), (0, 0, 0))

    def test_bye_is_not_ranked(self):
        bye = self.tournament.get_bye_participant()
        row, _ = self.game(self.p[0], bye)
        row.score_for, row.score_against = 50, 0
        row.save()
        bye.refresh_from_db()
        self.reload(*self.p)
        self.assertEqual(sorted(p.position for p in self.p), [1, 2, 3, 4])
        self.assertEqual(self.p[0].position, 1)
        self.assertEqual(bye.position, 0)
        self.assertEqual(self.tournament.active_participants().count(), 4)

    def test_same_players_in_two_rounds(self):
        ''' The mirror row is the one from the same round '''
        row1, mirror1 = self.game(self.p[0], self.p[1], 1)
        row2, mirror2 = self.game(self.p[0], self.p[1], 2)
        row2.score_for, row2.score_against = 400, 350
        row2.save()
        self.reload(mirror1, mirror2)
        self.assertIsNone(mirror1.score_for)
        self.assertEqual(mirror2.score_for, 350)


class TournamentTests(TestCase):

    def test_current_round_and_completion(self):
        tournament = make_tournament(2, 2)
        self.assertEqual(tournament.current_round, 0)
        self.assertFalse(tournament.is_round_complete(1))

        one, two = tournament.participants.order_by('id')
        rnd = tournament.rounds.get(round_no=1)
        row = RoundResult.objects.create(tournament=tournament, game=rnd, participant=one, opponent=two)
        RoundResult.objects.create(tournament=tournament, game=rnd, participant=two, opponent=one)
        self.assertEqual(tournament.current_round, 1)
        self.assertFalse(tournament.is_round_complete(1))

        row.score_for, row.score_against = 400, 399
        row.save()
        self.assertTrue(tournament.is_round_complete(1))
        self.assertFalse(tournament.is_round_complete(2))
        self.assertEqual(tournament.current_round, 1)

    def test_slug(self):
        self.assertEqual(Tournament.tournament_slug('Colombo Open (SL)'), 'colombo-open')
        self.assertEqual(Tournament.tournament_slug('Colombo Open SL'), 'colombo-open')
        tournament = Tournament.objects.create(name='Kandy Masters', start_date='2026-01-01')
        self.assertEqual(tournament.slug, 'kandy-masters')
        self.assertEqual(tournament.get_absolute_url(), '/tournament/kandy-masters/')
        self.assertEqual(str(tournament), 'Kandy Masters')

    def test_get_by_name(self):
        one = Tournament.get_by_name('Kandy Masters', '2026-01-01')
        two = Tournament.get_by_name('kandy masters', '2026-02-02')
        self.assertEqual(one.pk, two.pk)
        self.assertEqual(Tournament.objects.count(), 1)

    def test_delete_with_results(self):
        tournament = make_tournament(2, 1)
        one, two = tournament.participants.order_by('id')
        rnd = tournament.rounds.get()
        RoundResult.objects.create(tournament=tournament, game=rnd, participant=one, opponent=two)
        tournament.delete()
        self.assertEqual(RoundResult.objects.count(), 0)
        self.assertEqual(Participant.objects.count(), 0)
        self.assertEqual(Player.objects.count(), 2)


class PlayerTests(TestCase):

    def test_blank_names(self):
        for name in ('', '   ', None, '\r', ' , '):
            self.assertEqual(Player.get_by_name(name), (None, False))
        self.assertEqual(Player.objects.count(), 0)

    def test_get_by_name(self):
        player, created = Player.get_by_name('  Hayati RASSOOL \r')
        self.assertTrue(created)
        self.assertEqual(player.full_name, 'Hayati Rassool')
        self.assertEqual(player.slug, 'hayati-rassool')

        again, created = Player.get_by_name('Rassool, Hayati')
        self.assertFalse(created)
        self.assertEqual(again.pk, player.pk)

    def test_no_stale_cache(self):
        ''' Players used to be kept in the cache for ever '''
        player, _ = Player.get_by_name('Hayati Rassool')
        Player.objects.filter(pk=player.pk).update(national_rating=1234)
        again, created = Player.get_by_name('Hayati Rassool')
        self.assertEqual(again.national_rating, 1234)

        player.delete()
        again, created = Player.get_by_name('Hayati Rassool')
        self.assertTrue(created)
        self.assertTrue(Player.objects.filter(pk=again.pk).exists())

    def test_do_not_create(self):
        player, created = Player.get_by_name('Nobody Here', create=False)
        self.assertTrue(created)
        self.assertIsNone(player.pk)

    def test_name_correction(self):
        right, _ = Player.get_by_name('Hayati Rassool')
        wrong, _ = Player.get_by_name('Hayathi Rasool')
        tournament = Tournament.objects.create(name='T', start_date='2026-01-01')
        Participant.objects.create(tournament=tournament, player=wrong)

        NameCorrection.objects.create(player=right, slug='hayathi-rasool', correct_form='Hayati Rassool')
        self.assertFalse(Player.objects.filter(pk=wrong.pk).exists())
        self.assertEqual(Participant.objects.get().player, right)
        self.assertEqual(Player.get_by_name('Hayathi Rasool'), (right, False))

    def test_slug_is_generated(self):
        player = Player.objects.create(full_name='Some One')
        self.assertEqual(player.slug, 'some-one')

    def test_participant_needs_a_name(self):
        tournament = Tournament.objects.create(name='T', start_date='2026-01-01')
        with self.assertRaises(ValueError):
            Participant.get_by_player('  ', tournament)
        participant = Participant.get_by_player('Some One', tournament)
        self.assertEqual(str(participant), 'Some One')

    def test_bye(self):
        bye = Player.get_bye()
        self.assertTrue(bye.is_bye)
        self.assertEqual(Player.get_bye().pk, bye.pk)
        self.assertEqual(Player.get_by_name('bye')[0].pk, bye.pk)
        self.assertFalse(Player.objects.create(full_name='Some One').is_bye)


class SeedDemoTests(TestCase):

    def test_idempotent(self):
        from django.contrib.auth import get_user_model
        from django.test import override_settings
        User = get_user_model()

        # outside debug mode there is no well known login
        call_command('seed_demo', stdout=StringIO())
        self.assertFalse(User.objects.filter(username='admin').exists())
        call_command('seed_demo', admin_password='s3cret', stdout=StringIO())
        self.assertTrue(User.objects.get(username='admin').check_password('s3cret'))
        User.objects.all().delete()

        with override_settings(DEBUG=True):
            call_command('seed_demo', stdout=StringIO())
        players = Player.objects.count()
        self.assertGreaterEqual(players, 12)
        call_command('seed_demo', stdout=StringIO())
        self.assertEqual(Player.objects.count(), players)

        admin = User.objects.get(username='admin')
        self.assertTrue(admin.is_superuser)
        self.assertTrue(admin.check_password('admin'))
        self.assertTrue(self.client.login(username='admin', password='admin'))
        self.assertTrue(Player.objects.filter(national_rating__isnull=False).count() >= 12)
