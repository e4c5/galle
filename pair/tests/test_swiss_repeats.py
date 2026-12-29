'''
Swiss pairing with repeats: a round may allow players to meet again a given
number of times. That is not FIDE Swiss, but it is how Scrabble tournaments
keep the leaders playing each other in the late rounds.
'''
from collections import Counter

from django.test import SimpleTestCase

from pair import swiss
from pair.models import RoundResult, TournamentRound
from pair.pairing import pair_round
from pair.tests.test_pairing import PairingTestCase, fake_entrants, names, record
from pair.tests.util import games_of, make_tournament, play_round


def pairs_of(tournament, round_no=None):
    return [players for _, players in games_of(tournament, round_no)]


def enter(tournament, round_no, winner, loser, score=(450, 350)):
    row = RoundResult.objects.get(
        tournament=tournament, game__round_no=round_no,
        participant__player__full_name=winner, opponent__player__full_name=loser)
    row.score_for, row.score_against = score
    row.save()


class SwissRepeatsAlgorithmTests(SimpleTestCase):

    def leader_and_chasers(self):
        '''
        After two rounds P01 is 2-0 and has beaten P02 and P03, who are 1-1;
        P04 is 0-2.
        '''
        entrants = fake_entrants(4, wins=[2, 1, 1, 0])
        record([(entrants[0], entrants[2]), (entrants[1], entrants[3])])
        record([(entrants[0], entrants[1]), (entrants[2], entrants[3])])
        return entrants

    def test_without_repeats_the_leader_gets_the_only_fresh_opponent(self):
        pairs, _ = swiss.swiss_pairs(self.leader_and_chasers(), repeats=0)
        self.assertEqual(names(pairs), [('P01', 'P04'), ('P02', 'P03')])

    def test_with_a_repeat_the_leader_meets_the_best_chaser_again(self):
        pairs, _ = swiss.swiss_pairs(self.leader_and_chasers(), repeats=1)
        self.assertEqual(names(pairs), [('P01', 'P02'), ('P03', 'P04')])

    def test_limit_counts_earlier_meetings(self):
        ''' Two repeats allowed: a pair that met twice may play, three times not '''
        entrants = fake_entrants(4, wins=[1, 1, 0, 0])
        record([(entrants[0], entrants[1]), (entrants[2], entrants[3])] * 2)
        pairs, _ = swiss.swiss_pairs(entrants, repeats=2)
        self.assertEqual(names(pairs), [('P01', 'P02'), ('P03', 'P04')])

        record([(entrants[0], entrants[1])])
        pairs, _ = swiss.swiss_pairs(entrants, repeats=2)
        self.assertNotIn(('P01', 'P02'), names(pairs))

    def test_fresh_and_repeated_opponents_are_equal_within_the_limit(self):
        '''
        With repeats allowed the pairing is the natural top half v bottom
        half one, whoever has met whom.
        '''
        entrants = fake_entrants(8)
        record([(entrants[i], entrants[i + 4]) for i in range(4)])
        pairs, _ = swiss.swiss_pairs(entrants, repeats=1)
        self.assertEqual(names(pairs), [('P01', 'P05'), ('P02', 'P06'), ('P03', 'P07'), ('P04', 'P08')])

    def test_odd_field_still_gets_a_bye(self):
        entrants = fake_entrants(5, wins=[2, 1, 1, 0, 0])
        record([(entrants[0], entrants[1]), (entrants[2], entrants[3])])
        pairs, bye = swiss.swiss_pairs(entrants, repeats=1)
        self.assertEqual(len(pairs), 2)
        self.assertIsNotNone(bye)
        self.assertEqual(len({e.id for pair in pairs for e in pair} | {bye.id}), 5)


class SwissRepeatsTournamentTests(PairingTestCase):

    def play_two_rounds(self, repeats_in_round_three):
        tournament = make_tournament(4, 3)
        TournamentRound.objects.filter(tournament=tournament, round_no=3).update(
            repeats=repeats_in_round_three)
        pair_round(tournament)
        enter(tournament, 1, 'P01', 'P03')
        enter(tournament, 1, 'P02', 'P04')
        pair_round(tournament)
        enter(tournament, 2, 'P01', 'P02')
        enter(tournament, 2, 'P03', 'P04', score=(400, 390))
        pair_round(tournament)
        self.assert_round_is_sound(tournament, 3)
        return pairs_of(tournament, 3)

    def test_round_without_repeats(self):
        self.assertCountEqual(self.play_two_rounds(0),
                              [frozenset(['P01', 'P04']), frozenset(['P02', 'P03'])])

    def test_setting_applies_per_round(self):
        self.assertCountEqual(self.play_two_rounds(1),
                              [frozenset(['P01', 'P02']), frozenset(['P03', 'P04'])])

    def test_double_round_robin_length(self):
        '''
        Four players, six rounds, one repeat: every round can be paired and
        nobody meets anybody more than twice.
        '''
        tournament = make_tournament(4, 6, repeats=1)
        self.play_tournament(tournament, 6)
        meetings = Counter(pairs_of(tournament))
        self.assertEqual(len(meetings), 6)
        self.assertEqual(set(meetings.values()), {2})

    def test_limit_holds_over_a_long_tournament(self):
        for players in (8, 9):
            with self.subTest(players=players):
                tournament = make_tournament(players, 10, repeats=1, name='Long {0}'.format(players))
                self.play_tournament(tournament, 10)
                meetings = Counter(g for g in pairs_of(tournament) if 'Bye' not in g)
                self.assertLessEqual(max(meetings.values()), 2)
                # repeats were really used: ten rounds need them
                self.assertIn(2, meetings.values())

    def test_no_repeats_is_still_the_default(self):
        tournament = make_tournament(8, 5)
        self.play_tournament(tournament, 5)
        self.assertEqual(set(Counter(pairs_of(tournament)).values()), {1})
