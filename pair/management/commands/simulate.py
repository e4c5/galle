from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from rest_framework.test import APIClient

from pair.simulate import Simulation, SimulationError, default_rounds


class Command(BaseCommand):
    help = ('Plays a complete, realistic tournament (Swiss, Swiss with repeats, then king of '
            'the hill) so that there is something to look at.')

    def add_arguments(self, parser):
        parser.add_argument('--name', default='Simulated Open')
        parser.add_argument('--players', type=int, default=50)
        parser.add_argument('--swiss', type=int, default=12, help='Swiss rounds without repeats')
        parser.add_argument('--repeat-swiss', type=int, default=8, help='Swiss rounds with one repeat')
        parser.add_argument('--koth', type=int, default=4, help='king of the hill rounds at the end')
        parser.add_argument('--seed', type=int, default=2026)

    def handle(self, *args, **options):
        User = get_user_model()
        user = User.objects.filter(is_superuser=True).first()
        if user is None:
            raise CommandError('Create a superuser first (createsuperuser or seed_demo)')
        client = APIClient(SERVER_NAME='localhost')
        client.force_authenticate(user)

        simulation = Simulation(
            client, name=options['name'], players=options['players'], seed=options['seed'],
            rounds=default_rounds(options['swiss'], options['repeat_swiss'], options['koth']))
        try:
            standings = simulation.run()
        except SimulationError as e:
            raise CommandError(str(e))

        for row in standings[:10]:
            self.stdout.write('{0:>3} {1:<28} {2:>4}-{3:<4} {4:+d}'.format(
                row['position'], row['player']['full_name'], row['wins'],
                row['games'] - row['wins'], row['spread']))
        self.stdout.write(self.style.SUCCESS('{0} rounds played, see /tournament/{1}/'.format(
            len(simulation.rounds), simulation.tournament['slug'])))
