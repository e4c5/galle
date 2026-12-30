import itertools
import random
import time
from collections import Counter
from types import SimpleNamespace

from django.db import IntegrityError, transaction
from django.test import SimpleTestCase, TestCase

from pair import pairing, round_robin, swiss
from pair.models import BYE_SLUG, RoundResult, TournamentRound
from pair.pairing import BYE_SPREAD, Entrant, PairingError, pair_round, unpair_round
from pair.tests.util import add_player, games_of, make_tournament, play_round


def fake_entrants(count, wins=None):
    ''' Entrants that have nothing to do with the database, in standings order '''
    entrants = []
    for i in range(count):
        participant = SimpleNamespace(
            id=i + 1, player=SimpleNamespace(full_name='P{0:02d}'.format(i + 1)),
            wins=wins[i] if wins else 0, spread=0, old_rating=2000 - i, seed=i + 1)
        entrant = Entrant(participant)
        entrant.rank = i
        entrants.append(entrant)
    return entrants


def record(pairs):
    for one, two in pairs:
        one.opponents[two.id] += 1
        two.opponents[one.id] += 1


def names(pairs):
    return [(one.name, two.name) for one, two in pairs]


def has_perfect_matching(ids, played):
    ''' Brute force: can everybody be paired without a rematch? '''
    if not ids:
        return True
    first, rest = ids[0], ids[1:]
    for other in rest:
        if frozenset([first, other]) not in played:
            if has_perfect_matching([i for i in rest if i != other], played):
                return True
    return False


class SwissAlgorithmTests(SimpleTestCase):

    def test_first_round_is_top_half_v_bottom_half(self):
        pairs, bye = swiss.swiss_pairs(fake_entrants(8))
        self.assertIsNone(bye)
        self.assertEqual(names(pairs), [('P01', 'P05'), ('P02', 'P06'), ('P03', 'P07'), ('P04', 'P08')])

    def test_first_round_odd(self):
        pairs, bye = swiss.swiss_pairs(fake_entrants(7))
        self.assertEqual(bye.name, 'P07')
        self.assertEqual(names(pairs), [('P01', 'P04'), ('P02', 'P05'), ('P03', 'P06')])

    def test_score_groups(self):
        entrants = fake_entrants(8, wins=[1, 1, 1, 1, 0, 0, 0, 0])
        pairs, _ = swiss.swiss_pairs(entrants)
        self.assertEqual(names(pairs), [('P01', 'P03'), ('P02', 'P04'), ('P05', 'P07'), ('P06', 'P08')])

    def test_downfloater(self):
        entrants = fake_entrants(6, wins=[2, 1, 1, 1, 0, 0])
        pairs, _ = swiss.swiss_pairs(entrants)
        # the leader is alone in his group and meets the best of the next one
        self.assertEqual(names(pairs), [('P01', 'P02'), ('P03', 'P04'), ('P05', 'P06')])

    def test_rematch_is_avoided(self):
        entrants = fake_entrants(4, wins=[1, 1, 0, 0])
        record([(entrants[0], entrants[1]), (entrants[2], entrants[3])])
        pairs, _ = swiss.swiss_pairs(entrants)
        self.assertEqual(names(pairs), [('P01', 'P03'), ('P02', 'P04')])

    def test_rematch_when_there_is_no_other_way(self):
        entrants = fake_entrants(2)
        record([(entrants[0], entrants[1])])
        pairs, bye = swiss.swiss_pairs(entrants)
        self.assertEqual(names(pairs), [('P01', 'P02')])

    def test_repeats_setting(self):
        entrants = fake_entrants(4, wins=[1, 1, 0, 0])
        record([(entrants[0], entrants[1]), (entrants[2], entrants[3])])
        pairs, _ = swiss.swiss_pairs(entrants, repeats=1)
        # with one repeat allowed the natural pairing is fine
        self.assertEqual(names(pairs), [('P01', 'P02'), ('P03', 'P04')])

    def test_backtracking(self):
        '''
        P01 would take P03 and P02 would take P04, but that leaves P05 and
        P06 who have met already.
        '''
        entrants = fake_entrants(6)
        record([(entrants[4], entrants[5])])
        pairs, _ = swiss.swiss_pairs(entrants)
        played = {frozenset([one.id, two.id]) for one, two in pairs}
        self.assertEqual(len(pairs), 3)
        self.assertNotIn(frozenset([5, 6]), played)

    def test_bye_goes_to_someone_who_has_not_had_one(self):
        entrants = fake_entrants(5)
        entrants[4].byes = 1
        pairs, bye = swiss.swiss_pairs(entrants)
        self.assertEqual(bye.name, 'P04')
        for entrant in entrants:
            entrant.byes = 1
        entrants[2].byes = 2
        pairs, bye = swiss.swiss_pairs(entrants)
        self.assertEqual(bye.name, 'P05')

    def test_small_fields_only_repeat_when_they_must(self):
        ''' Checked against a brute force search, for every field size and many tournaments '''
        for size in (4, 5, 6, 7, 8, 9):
            for seed in range(8):
                rng = random.Random(seed * 100 + size)
                entrants = fake_entrants(size)
                played = set()
                for round_no in range(1, size + 2):
                    entrants.sort(key=lambda e: (-e.wins, -e.spread, e.seed))
                    for rank, entrant in enumerate(entrants):
                        entrant.rank = rank
                    pairs, bye = swiss.swiss_pairs(entrants)

                    seen = [e.id for pair in pairs for e in pair] + ([bye.id] if bye else [])
                    self.assertEqual(sorted(seen), list(range(1, size + 1)))
                    self.assertEqual(bye is None, size % 2 == 0)

                    rematches = [p for p in pairs if frozenset([p[0].id, p[1].id]) in played]
                    if rematches:
                        candidates = swiss.bye_candidates(entrants)[:swiss.MAX_BYE_CANDIDATES] \
                            if size % 2 else [None]
                        for candidate in candidates:
                            ids = [e.id for e in entrants if e is not candidate]
                            self.assertFalse(
                                has_perfect_matching(ids, played),
                                'needless rematch: {0} players, seed {1}, round {2}'.format(
                                    size, seed, round_no))

                    record(pairs)
                    for one, two in pairs:
                        played.add(frozenset([one.id, two.id]))
                        winner, loser = (one, two) if rng.random() < 0.6 else (two, one)
                        margin = rng.randint(1, 150)
                        winner.wins += 1
                        winner.spread += margin
                        loser.spread -= margin
                    if bye:
                        bye.byes += 1
                        bye.wins += 1
                        bye.spread += BYE_SPREAD

    def test_transposition_inside_the_group_beats_floating_down(self):
        '''
        Six players on three wins, two on one. Top half v bottom half gives
        P03 v P06, who have met. Pairing from the top down would send P03 and
        P06 down to the tail-enders; exchanging opponents inside the group
        keeps everybody on their own score.
        '''
        entrants = fake_entrants(8, wins=[3, 3, 3, 3, 3, 3, 1, 1])
        record([(entrants[2], entrants[5])])
        pairs, _ = swiss.swiss_pairs(entrants)
        self.assertTrue(all(one.wins == two.wins for one, two in pairs), names(pairs))
        self.assertIn(('P07', 'P08'), names(pairs))
        self.assertNotIn(('P03', 'P06'), names(pairs))

    def test_windowed_search_falls_back_to_the_whole_field(self):
        ''' Everybody has met everybody nearby: opponents must come from far away '''
        entrants = fake_entrants(20)
        record([(one, two) for i, one in enumerate(entrants) for two in entrants[i + 1:i + 6]])
        pairs, bye = swiss.swiss_pairs(entrants, window=4)
        seen = sorted(e.id for pair in pairs for e in pair)
        self.assertEqual(seen, list(range(1, 21)))
        self.assertTrue(all(one.met(two) == 0 for one, two in pairs))

    def test_large_field_is_fast(self):
        rng = random.Random(7)
        entrants = fake_entrants(199)
        played = set()
        started = time.monotonic()
        for round_no in range(12):
            entrants.sort(key=lambda e: (-e.wins, -e.spread, e.seed))
            for rank, entrant in enumerate(entrants):
                entrant.rank = rank
            pairs, bye = swiss.swiss_pairs(entrants)
            self.assertEqual(len(pairs), 99)
            self.assertEqual(len({e.id for pair in pairs for e in pair} | {bye.id}), 199)
            for one, two in pairs:
                game = frozenset([one.id, two.id])
                self.assertNotIn(game, played)
                played.add(game)
                winner, loser = (one, two) if rng.random() < 0.6 else (two, one)
                winner.wins += 1
                winner.spread += 50
                loser.spread -= 50
            record(pairs)
            bye.byes += 1
            bye.wins += 1
        self.assertLess(time.monotonic() - started, 20)


class RoundRobinScheduleTests(SimpleTestCase):

    def test_everyone_meets_everyone_once(self):
        for size in range(2, 12):
            table = round_robin.schedule(size)
            self.assertEqual(len(table), size - 1 if size % 2 == 0 else size)
            met = Counter()
            for rnd in table:
                in_round = [i for pair in rnd for i in pair]
                self.assertEqual(sorted(i for i in in_round if i is not None), list(range(size)))
                self.assertEqual(in_round.count(None), size % 2)
                for one, two in rnd:
                    if one is not None and two is not None:
                        met[frozenset([one, two])] += 1
            expected = {frozenset(c) for c in itertools.combinations(range(size), 2)}
            self.assertEqual(set(met), expected)
            self.assertEqual(set(met.values()), {1})

    def test_tiny(self):
        self.assertEqual(round_robin.schedule(0), [])
        self.assertEqual(round_robin.schedule(2), [[(0, 1)]])


class PairingTestCase(TestCase):

    def assert_round_is_sound(self, tournament, round_no, expect_bye=None):
        ''' Every active participant is in exactly one game of the round '''
        rows = RoundResult.objects.filter(tournament=tournament, game__round_no=round_no)
        active = set(tournament.active_participants().values_list('id', flat=True))
        players = [r.participant_id for r in rows if r.participant.player.slug != BYE_SLUG]
        self.assertEqual(sorted(players), sorted(active))

        byes = [r for r in rows if r.opponent.player.slug == BYE_SLUG]
        if expect_bye is None:
            expect_bye = len(active) % 2 == 1
        self.assertEqual(len(byes), 1 if expect_bye else 0)
        for bye in byes:
            self.assertEqual((bye.score_for, bye.score_against, bye.spread), (BYE_SPREAD, 0, BYE_SPREAD))

        for row in rows:
            if row.opponent.player.slug != BYE_SLUG and row.participant.player.slug != BYE_SLUG:
                mirror = rows.get(participant=row.opponent, opponent=row.participant)
                self.assertEqual({row.first, mirror.first}, {1, 2})
        games_of(tournament, round_no)  # checks the mirror rows
        return byes[0].participant if byes else None

    def play_tournament(self, tournament, rounds):
        byes = []
        for round_no in range(1, rounds + 1):
            pair_round(tournament)
            self.assertEqual(tournament.current_round, round_no)
            bye = self.assert_round_is_sound(tournament, round_no)
            if bye:
                byes.append(bye.player.full_name)
            play_round(tournament, round_no)
            self.assertTrue(tournament.is_round_complete(round_no))
        return byes


class SwissTournamentTests(PairingTestCase):

    def test_even_field(self):
        tournament = make_tournament(12, 7)
        byes = self.play_tournament(tournament, 7)
        self.assertEqual(byes, [])
        games = games_of(tournament)
        self.assertEqual(len(games), 6 * 7)
        self.assertEqual(len({players for _, players in games}), 6 * 7, 'there are rematches')

        first_round = {players for rnd, players in games if rnd == 1}
        self.assertEqual(first_round, {frozenset(['P{0:02d}'.format(i), 'P{0:02d}'.format(i + 6)])
                                       for i in range(1, 7)})

        for participant in tournament.participants.all():
            self.assertEqual(participant.games, 7)
        self.assertEqual(sum(p.wins for p in tournament.participants.all()), 42)
        self.assertEqual(sum(p.spread for p in tournament.participants.all()), 0)
        positions = sorted(p.position for p in tournament.participants.all())
        self.assertEqual(positions, list(range(1, 13)))

    def test_odd_field(self):
        tournament = make_tournament(11, 6)
        byes = self.play_tournament(tournament, 6)
        self.assertEqual(len(byes), 6)
        self.assertEqual(len(set(byes)), 6, 'somebody had two byes: {0}'.format(byes))
        self.assertEqual(byes[0], 'P11')  # the lowest rated player in the first round

        games = [players for _, players in games_of(tournament) if 'Bye' not in players]
        self.assertEqual(len(games), 5 * 6)
        self.assertEqual(len(set(games)), 5 * 6, 'there are rematches')

        first_round = {players for rnd, players in games_of(tournament, 1) if 'Bye' not in players}
        self.assertEqual(first_round, {frozenset(['P{0:02d}'.format(i), 'P{0:02d}'.format(i + 5)])
                                       for i in range(1, 6)})

        # the bye is a win with a spread of 50
        winner = tournament.participants.get(player__full_name='P11')
        results = RoundResult.objects.filter(participant=winner, game__round_no=1)
        self.assertEqual([(r.score_for, r.score_against) for r in results], [(50, 0)])

    def test_bye_goes_to_lowest_ranked_without_one(self):
        tournament = make_tournament(5, 3)
        pair_round(tournament)
        play_round(tournament, 1, upsets=0)
        ranked = tournament.recompute_standings()
        had_bye = RoundResult.objects.get(game__round_no=1, opponent__player__slug=BYE_SLUG).participant
        expected = [p for p in ranked if p != had_bye][-1]

        pair_round(tournament)
        second = RoundResult.objects.get(game__round_no=2, opponent__player__slug=BYE_SLUG).participant
        self.assertEqual(second, expected)

    def test_winners_meet_winners(self):
        tournament = make_tournament(8, 2)
        pair_round(tournament)
        play_round(tournament, 1, upsets=0)
        pair_round(tournament)
        for row in RoundResult.objects.filter(tournament=tournament, game__round_no=2):
            self.assertEqual(row.participant.wins, row.opponent.wins)

    def test_withdrawn_players_are_left_out(self):
        tournament = make_tournament(8, 2)
        pair_round(tournament)
        play_round(tournament, 1)
        gone = tournament.participants.get(player__full_name='P03')
        gone.offed = 1
        gone.save()

        pair_round(tournament)
        self.assert_round_is_sound(tournament, 2, expect_bye=True)
        self.assertFalse(RoundResult.objects.filter(game__round_no=2, participant=gone).exists())
        self.assertFalse(RoundResult.objects.filter(game__round_no=2, opponent=gone).exists())

    def test_no_bye_player_needed_beforehand(self):
        ''' Pairing used to crash when there was no player called Bye '''
        tournament = make_tournament(3, 1)
        pair_round(tournament)
        self.assert_round_is_sound(tournament, 1)

    def test_more_rounds_than_opponents(self):
        ''' Four players, five rounds: rematches cannot be avoided for ever '''
        tournament = make_tournament(4, 5)
        self.play_tournament(tournament, 5)
        games = Counter(players for _, players in games_of(tournament))
        self.assertEqual(sum(games.values()), 10)
        # the first three rounds are a complete round robin
        self.assertEqual(len({p for rnd, p in games_of(tournament) if rnd <= 3}), 6)

    def test_late_entrant(self):
        tournament = make_tournament(6, 3)
        pair_round(tournament)
        play_round(tournament, 1)
        add_player(tournament, 'Late Comer', 1500)
        pair_round(tournament)
        self.assert_round_is_sound(tournament, 2, expect_bye=True)


class RoundRobinTournamentTests(PairingTestCase):

    def test_even(self):
        tournament = make_tournament(6, 5, system=TournamentRound.ROUND_ROBIN)
        self.play_tournament(tournament, 5)
        games = [players for _, players in games_of(tournament)]
        self.assertEqual(len(games), 15)
        self.assertEqual(len(set(games)), 15)

    def test_odd(self):
        tournament = make_tournament(5, 5, system=TournamentRound.ROUND_ROBIN)
        byes = self.play_tournament(tournament, 5)
        self.assertEqual(sorted(byes), ['P01', 'P02', 'P03', 'P04', 'P05'])
        games = [players for _, players in games_of(tournament) if 'Bye' not in players]
        self.assertEqual(len(games), 10)
        self.assertEqual(len(set(games)), 10)

    def test_double_round_robin(self):
        tournament = make_tournament(4, 6, system=TournamentRound.ROUND_ROBIN)
        self.play_tournament(tournament, 6)
        games = Counter(players for _, players in games_of(tournament))
        self.assertEqual(len(games), 6)
        self.assertEqual(set(games.values()), {2})

    def test_pair_all(self):
        tournament = make_tournament(6, 5, system=TournamentRound.ROUND_ROBIN)
        rr = round_robin.RoundRobin(tournament)
        self.assertEqual(rr.pair_all(), [1, 2, 3, 4, 5])
        self.assertEqual(rr.pair_all(), [])
        games = [players for _, players in games_of(tournament)]
        self.assertEqual(len(set(games)), 15)
        self.assertEqual(RoundResult.objects.filter(tournament=tournament).count(), 30)
        for round_no in range(1, 6):
            self.assert_round_is_sound(tournament, round_no)

    def test_database_refuses_a_second_pairing(self):
        '''
        Two requests that both get past the check: the constraint stops the
        second, on any database, and it is reported as an ordinary refusal.
        '''
        from unittest import mock
        tournament = make_tournament(4, 3)
        pair_round(tournament)
        rows = RoundResult.objects.filter(tournament=tournament).count()
        with self.assertRaises(IntegrityError), transaction.atomic():
            first = RoundResult.objects.filter(tournament=tournament).first()
            RoundResult.objects.create(tournament=tournament, game=first.game,
                                       participant=first.participant, opponent=first.opponent)

        # the same through pair_round, with its own check blinded
        with mock.patch.object(type(tournament), 'current_round', new=0), \
                mock.patch('pair.pairing.RoundResult.objects.filter') as blind:
            blind.return_value.exists.return_value = False
            blind.return_value.count.return_value = 1  # but it does have results
            with self.assertRaises(PairingError) as raised:
                pair_round(tournament, 1)
        self.assertIn('already been paired', str(raised.exception))
        self.assertEqual(RoundResult.objects.filter(tournament=tournament).count(), rows)

    def test_other_database_errors_are_not_explained_away(self):
        ''' Only a round that has results is reported as already paired '''
        from unittest import mock
        tournament = make_tournament(4, 3)
        with mock.patch('pair.pairing.create_results', side_effect=IntegrityError('NOT NULL')):
            with self.assertRaises(IntegrityError):
                pair_round(tournament)
        with mock.patch('pair.round_robin.create_results', side_effect=IntegrityError('NOT NULL')):
            with self.assertRaises(IntegrityError):
                round_robin.RoundRobin(tournament).pair_round(1)
        self.assertEqual(RoundResult.objects.filter(tournament=tournament).count(), 0)

    def test_nobody_to_pair(self):
        tournament = make_tournament(0, 3, system=TournamentRound.ROUND_ROBIN)
        with self.assertRaises(PairingError):
            round_robin.RoundRobin(tournament).pair_round(1)
        with self.assertRaises(PairingError):
            round_robin.round_robin_pairs([], 1)

    def test_round_cannot_be_paired_twice(self):
        tournament = make_tournament(4, 3, system=TournamentRound.ROUND_ROBIN)
        rr = round_robin.RoundRobin(tournament)
        rr.pair_round(1)
        with self.assertRaises(PairingError):
            rr.pair_round(1)
        self.assertEqual(RoundResult.objects.filter(tournament=tournament).count(), 4)

    def test_pair_one_round(self):
        tournament = make_tournament(4, 3, system=TournamentRound.ROUND_ROBIN)
        rows = round_robin.RoundRobin(tournament).pair_round(2)
        self.assertEqual(len(rows), 4)
        self.assertEqual({row.game.round_no for row in rows}, {2})


class KothAndRandomTests(PairingTestCase):

    def test_koth(self):
        tournament = make_tournament(8, 3, system=TournamentRound.KOTH)
        pair_round(tournament)
        play_round(tournament, 1)
        ranked = [p.player.full_name for p in tournament.recompute_standings()]
        pair_round(tournament)
        self.assert_round_is_sound(tournament, 2)
        games = {players for _, players in games_of(tournament, 2)}
        self.assertEqual(games, {frozenset(ranked[i:i + 2]) for i in range(0, 8, 2)})

    def test_koth_repeats_are_fine(self):
        tournament = make_tournament(2, 3, system=TournamentRound.KOTH)
        self.play_tournament(tournament, 3)
        self.assertEqual(len(games_of(tournament)), 3)

    def test_koth_odd(self):
        tournament = make_tournament(7, 3, system=TournamentRound.KOTH)
        byes = self.play_tournament(tournament, 3)
        self.assertEqual(len(set(byes)), 3)

    def test_random(self):
        for size in (6, 7):
            tournament = make_tournament(size, 2, system=TournamentRound.RANDOM,
                                         name='Random {0}'.format(size))
            self.play_tournament(tournament, 2)

    def test_random_is_seedable(self):
        entrants = fake_entrants(9)
        one = pairing.random_pairs(entrants, random.Random(3))
        two = pairing.random_pairs(entrants, random.Random(3))
        self.assertEqual(names(one[0]), names(two[0]))
        self.assertEqual(one[1], two[1])
        self.assertEqual(one[1].name, 'P09')

    def test_mixed_systems(self):
        tournament = make_tournament(8, 4)
        TournamentRound.objects.filter(tournament=tournament, round_no=3).update(
            pairing_system=TournamentRound.ROUND_ROBIN)
        TournamentRound.objects.filter(tournament=tournament, round_no=4).update(
            pairing_system=TournamentRound.KOTH)
        self.play_tournament(tournament, 4)


class PairRoundRulesTests(PairingTestCase):

    def test_previous_round_must_be_complete(self):
        tournament = make_tournament(4, 3)
        pair_round(tournament)
        with self.assertRaisesMessage(PairingError, 'Round 1 still has games without scores'):
            pair_round(tournament)
        play_round(tournament, 1)
        results = pair_round(tournament)
        self.assertEqual(len(results), 4)

    def test_already_paired(self):
        tournament = make_tournament(4, 3)
        pair_round(tournament)
        with self.assertRaisesMessage(PairingError, 'already been paired'):
            pair_round(tournament, 1)
        self.assertEqual(RoundResult.objects.count(), 4)

    def test_round_not_configured(self):
        tournament = make_tournament(4, 1)
        pair_round(tournament)
        play_round(tournament, 1)
        with self.assertRaisesMessage(PairingError, 'Round 2 has not been configured'):
            pair_round(tournament)

    def test_rounds_cannot_be_skipped(self):
        tournament = make_tournament(4, 3)
        with self.assertRaisesMessage(PairingError, 'Round 1 has to be paired first'):
            pair_round(tournament, 2)

    def test_too_few_players(self):
        tournament = make_tournament(1, 1)
        with self.assertRaisesMessage(PairingError, 'At least two'):
            pair_round(tournament)
        tournament = make_tournament(3, 1, name='Other')
        tournament.participants.exclude(player__full_name='P01').update(offed=1)
        with self.assertRaisesMessage(PairingError, 'At least two'):
            pair_round(tournament)

    def test_manual(self):
        tournament = make_tournament(4, 1, system=TournamentRound.MANUAL)
        with self.assertRaisesMessage(PairingError, 'Manual'):
            pair_round(tournament)
        self.assertEqual(RoundResult.objects.count(), 0)

    def test_unpair(self):
        tournament = make_tournament(5, 2)
        with self.assertRaisesMessage(PairingError, 'not been paired'):
            unpair_round(tournament)

        pair_round(tournament)
        self.assertEqual(tournament.participants.get(player__full_name='P05').wins, 1)
        unpair_round(tournament)  # only the bye has a score
        self.assertEqual(RoundResult.objects.count(), 0)
        self.assertEqual(tournament.current_round, 0)
        self.assertEqual(tournament.participants.get(player__full_name='P05').wins, 0)

        pair_round(tournament)
        play_round(tournament, 1)
        with self.assertRaisesMessage(PairingError, 'already has scores'):
            unpair_round(tournament, 1)

        pair_round(tournament)
        with self.assertRaisesMessage(PairingError, 'Only the latest round'):
            unpair_round(tournament, 1)
        with self.assertRaisesMessage(PairingError, 'not been paired'):
            unpair_round(tournament, 3)
        unpair_round(tournament, 2)
        self.assertEqual(tournament.current_round, 1)
        pair_round(tournament)
        self.assertEqual(tournament.current_round, 2)

    def test_bye_spread_respects_the_cap(self):
        tournament = make_tournament(3, 1, spread_cap=30)
        pair_round(tournament)
        bye = RoundResult.objects.get(opponent__player__slug=BYE_SLUG)
        self.assertEqual(bye.spread, 30)
