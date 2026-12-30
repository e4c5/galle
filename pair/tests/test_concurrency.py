'''
Two directors pressing "pair" at the same moment. This needs a database with
real row locks, so it only runs on PostgreSQL (set DATABASE_URL).
'''
import threading

from django.db import connection
from django.test import TransactionTestCase, skipUnlessDBFeature

from pair.models import RoundResult, Tournament
from pair.pairing import PairingError, pair_round
from pair.tests.util import make_tournament


@skipUnlessDBFeature('has_select_for_update')
class ConcurrentPairingTests(TransactionTestCase):

    def test_round_is_paired_once(self):
        tournament_id = make_tournament(8, 3).pk
        start = threading.Barrier(4)
        outcomes = []

        def press():
            try:
                start.wait(timeout=10)
                pair_round(Tournament.objects.get(pk=tournament_id), 1)
                outcomes.append('paired')
            except PairingError as e:
                outcomes.append(str(e))
            except Exception as e:  # anything else is a failure of the test
                outcomes.append(repr(e))
            finally:
                connection.close()

        threads = [threading.Thread(target=press) for _ in range(4)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=30)

        self.assertEqual(sorted(outcomes),
                         ['Round 1 has already been paired'] * 3 + ['paired'], outcomes)
        # eight players: four games, two rows each
        self.assertEqual(RoundResult.objects.filter(tournament_id=tournament_id).count(), 8)
