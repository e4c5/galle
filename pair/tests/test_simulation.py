'''
A realistic tournament from start to finish through the API: 50 players, 24
rounds (12 Swiss, 8 Swiss with one repeat, 4 king of the hill), a spread cap,
a withdrawal after round 8 (so there is a bye from then on) and some scores
that are entered wrongly and corrected.
'''
from collections import Counter

from django.contrib.auth import get_user_model
from rest_framework.test import APITestCase

from pair.models import RoundResult, Tournament
from pair.pairing import BYE_SPREAD
from pair.simulate import Simulation

PLAYERS = 50
SPREAD_CAP = 300


class FullTournamentSimulation(APITestCase):

    @classmethod
    def setUpTestData(cls):
        user = get_user_model().objects.create_user('director', password='secret')
        client = cls.client_class()
        client.force_login(user)
        cls.sim = Simulation(client, players=PLAYERS, seed=2026)
        cls.final = cls.sim.run()
        cls.rounds = cls.sim.rounds

    def active_before(self, rnd):
        return [p['id'] for p in rnd['before'] if not p['offed']]

    def test_shape_of_the_event(self):
        self.assertEqual(len(self.final), PLAYERS)
        self.assertEqual([r['system'] for r in self.rounds], ['SWISS'] * 20 + ['KOTH'] * 4)
        self.assertEqual(len(self.sim.withdrawn), 1)
        self.assertGreater(self.sim.corrected, 5)
        tournament = Tournament.objects.get(pk=self.sim.tournament['id'])
        self.assertEqual(tournament.current_round, 24)
        self.assertTrue(tournament.is_round_complete(24))

    def test_everybody_plays_exactly_once_a_round(self):
        for rnd in self.rounds:
            with self.subTest(round=rnd['round_no']):
                active = self.active_before(rnd)
                seen = [p for game in rnd['games'] for p in game]
                if rnd['bye']:
                    seen.append(rnd['bye'])
                self.assertEqual(sorted(seen), sorted(active))
                self.assertEqual(rnd['bye'] is not None, len(active) % 2 == 1)

    def test_byes(self):
        ''' 50 players until the withdrawal, 49 after it: 16 byes for 16 different players '''
        byes = [rnd['bye'] for rnd in self.rounds if rnd['bye']]
        self.assertEqual([rnd['bye'] is not None for rnd in self.rounds], [False] * 8 + [True] * 16)
        self.assertEqual(len(set(byes)), 16)
        # in Swiss rounds it goes to somebody near the bottom
        for rnd in self.rounds[8:20]:
            position = self.active_before(rnd).index(rnd['bye'])
            self.assertGreaterEqual(position, 49 - 16, rnd['round_no'])

    def test_no_rematches_until_repeats_are_allowed(self):
        met = Counter()
        for rnd in self.rounds[:12]:
            for game in rnd['games']:
                met[frozenset(game)] += 1
        self.assertEqual(set(met.values()), {1})

    def test_at_most_one_repeat_in_the_later_swiss_rounds(self):
        met = Counter()
        repeats = 0
        for rnd in self.rounds[:20]:
            for game in rnd['games']:
                met[frozenset(game)] += 1
                if rnd['round_no'] > 12 and met[frozenset(game)] == 2:
                    repeats += 1
        self.assertEqual(max(met.values()), 2)
        # the setting is really used: contenders meet again
        self.assertGreater(repeats, 10)

    def test_swiss_pairs_neighbours_in_the_standings(self):
        '''
        Measured in places, not wins: late on a tail-ender can be several
        wins behind the next player and still has to play somebody.
        '''
        for rnd in self.rounds[1:20]:
            with self.subTest(round=rnd['round_no']):
                active = self.active_before(rnd)
                place = {p: i for i, p in enumerate(active)}
                distances = [abs(place[one] - place[two]) for one, two in rnd['games']]

                # never further apart than half the field, the round 1 distance
                self.assertLessEqual(max(distances), len(active) // 2)
                if rnd['round_no'] >= 9:
                    # by now the score groups are small
                    self.assertLessEqual(sum(distances) / len(distances), 5)
                    self.assertLessEqual(max(distances), 9)

    def test_no_swap_of_opponents_improves_a_swiss_round(self):
        '''
        Take any two games of a round and exchange the opponents: if the
        repeats rule allows the new games, they must not bring the players
        closer together in wins than the games that were paired. This is
        what stops leftovers piling up at the bottom of the standings.
        '''
        met = Counter()
        for rnd in self.rounds[:20]:
            wins = {p['id']: p['wins'] for p in rnd['before']}

            def cost(one, two):
                return (wins[one] - wins[two]) ** 2

            def allowed(one, two):
                return met[frozenset([one, two])] <= rnd['repeats']

            games = rnd['games']
            for i, (a, b) in enumerate(games):
                self.assertTrue(allowed(a, b), rnd['round_no'])
                for c, d in games[i + 1:]:
                    paired = cost(a, b) + cost(c, d)
                    for (p, q), (r, s) in (((a, c), (b, d)), ((a, d), (b, c))):
                        if allowed(p, q) and allowed(r, s):
                            self.assertGreaterEqual(
                                cost(p, q) + cost(r, s), paired,
                                'round {0}: {1} v {2} and {3} v {4} is better'.format(
                                    rnd['round_no'], p, q, r, s))
            for game in games:
                met[frozenset(game)] += 1

    def test_leaders_meet_in_swiss(self):
        ''' The two leaders play each other unless a repeat rule forbids it '''
        met = Counter()
        for rnd in self.rounds[:20]:
            first, second = self.active_before(rnd)[:2]
            pair = frozenset([first, second])
            same_score = rnd['before'][0]['wins'] == rnd['before'][1]['wins']
            if rnd['round_no'] > 1 and met[pair] <= rnd['repeats'] and not same_score:
                # the leader is alone on his score and floats down to the next player
                self.assertIn(pair, [frozenset(game) for game in rnd['games']], rnd['round_no'])
            for game in rnd['games']:
                met[frozenset(game)] += 1

    def test_king_of_the_hill(self):
        ''' First v second, third v fourth ... on the standings before the round '''
        for rnd in self.rounds[20:]:
            with self.subTest(round=rnd['round_no']):
                order = [p for p in self.active_before(rnd) if p != rnd['bye']]
                expected = {frozenset(order[i:i + 2]) for i in range(0, len(order), 2)}
                self.assertEqual({frozenset(game) for game in rnd['games']}, expected)

    def test_standings_match_the_scores(self):
        ''' Recompute everything from the scores the simulation entered '''
        totals = {}
        byes = {rnd['round_no']: rnd['bye'] for rnd in self.rounds}
        for (round_no, participant), (score_for, score_against) in self.sim.scores.items():
            games, wins, spread = totals.get(participant, (0, 0, 0))
            margin = score_for - score_against
            if byes[round_no] == participant:
                self.assertEqual(margin, BYE_SPREAD)
            wins += 1 if margin > 0 else 0.5 if margin == 0 else 0
            totals[participant] = (games + 1, wins, spread + max(-SPREAD_CAP, min(SPREAD_CAP, margin)))

        for row in self.final:
            self.assertEqual((row['games'], row['wins'], row['spread']), totals[row['id']],
                             row['player']['full_name'])

        expected_order = sorted(self.final, key=lambda r: (-r['wins'], -r['spread'], -r['old_rating']))
        self.assertEqual([r['id'] for r in self.final], [r['id'] for r in expected_order])
        self.assertEqual([r['position'] for r in self.final], list(range(1, PLAYERS + 1)))

    def test_totals_add_up(self):
        games = sum(len(rnd['games']) for rnd in self.rounds)
        byes = sum(1 for rnd in self.rounds if rnd['bye'])
        self.assertEqual(games, 8 * 25 + 16 * 24)
        self.assertEqual(sum(r['wins'] for r in self.final), games + byes)
        self.assertEqual(sum(r['spread'] for r in self.final), byes * BYE_SPREAD)
        self.assertEqual(sum(r['games'] for r in self.final), 2 * games + byes)
        # two rows a game, plus two for each bye
        self.assertEqual(RoundResult.objects.count(), 2 * games + 2 * byes)
        self.assertFalse(RoundResult.objects.filter(score_for__isnull=True).exists())

    def test_withdrawn_player_stops_playing(self):
        (leaver, last_round), = self.sim.withdrawn.items()
        self.assertEqual(last_round, 8)
        row = next(r for r in self.final if r['id'] == leaver)
        self.assertEqual((row['games'], row['offed']), (8, 1))

    def test_spread_cap_was_exercised(self):
        margins = [abs(a - b) for a, b in self.sim.scores.values()]
        self.assertGreater(max(margins), SPREAD_CAP)
        self.assertFalse(RoundResult.objects.filter(spread__gt=SPREAD_CAP).exists())
        self.assertFalse(RoundResult.objects.filter(spread__lt=-SPREAD_CAP).exists())

    def test_strong_players_finish_high(self):
        ''' Spearman correlation between rating and final position '''
        rated = sorted(self.final, key=lambda r: -r['old_rating'])
        n = len(rated)
        d2 = sum((rank - row['position']) ** 2 for rank, row in enumerate(rated, start=1))
        correlation = 1 - 6 * d2 / (n * (n * n - 1))
        self.assertGreater(correlation, 0.7)
        # and the winner is one of the top seeds, on a believable record
        winner = self.final[0]
        self.assertIn(winner['id'], [r['id'] for r in rated[:8]])
        self.assertGreaterEqual(winner['wins'], 15)
        self.assertLess(winner['wins'], 24)

    def test_pairing_is_fast(self):
        slowest = max(rnd['pairing_seconds'] for rnd in self.rounds)
        # takes about 0.06s; the bound only has to catch a search that blows up
        self.assertLess(slowest, 10.0)
