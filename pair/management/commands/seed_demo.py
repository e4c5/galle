from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand

from pair.models import Player

PLAYERS = [
    ('Nigel Fernando', 1890),
    ('Amara Perera', 1815),
    ('Dilan Jayasuriya', 1760),
    ('Ruwani Silva', 1702),
    ('Kasun Wickramasinghe', 1655),
    ('Tharushi Gunawardena', 1590),
    ('Mahesh Rodrigo', 1534),
    ('Sanduni Dissanayake', 1476),
    ('Chamara de Mel', 1420),
    ('Ishara Rajapakse', 1361),
    ('Lakshan Peiris', 1298),
    ('Nimali Herath', 1240),
]


class Command(BaseCommand):
    help = 'Creates a demo administrator (admin/admin) and a dozen players. Safe to run again.'

    def handle(self, *args, **options):
        User = get_user_model()
        if not User.objects.filter(username='admin').exists():
            User.objects.create_superuser('admin', 'admin@example.com', 'admin')
            self.stdout.write('Created the superuser admin (password: admin)')

        created = 0
        for name, rating in PLAYERS:
            player, is_new = Player.get_by_name(name)
            if is_new:
                player.national_rating = rating
                player.wespa_rating = rating - 100
                player.save()
                created += 1

        self.stdout.write(self.style.SUCCESS('{0} players created'.format(created)))
