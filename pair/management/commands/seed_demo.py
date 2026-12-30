from django.conf import settings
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
    help = 'Creates a dozen demo players and, in debug mode, the administrator admin/admin. Safe to run again.'

    def add_arguments(self, parser):
        parser.add_argument('--admin-password',
                            help='password for the admin user; without it the user is only '
                                 'created in debug mode, with the password "admin"')

    def handle(self, *args, **options):
        User = get_user_model()
        password = options.get('admin_password')
        if not User.objects.filter(username='admin').exists():
            if password:
                User.objects.create_superuser('admin', 'admin@example.com', password)
                self.stdout.write('Created the superuser admin')
            elif settings.DEBUG:
                User.objects.create_superuser('admin', 'admin@example.com', 'admin')
                self.stdout.write('Created the superuser admin (password: admin)')
            else:
                # a well known login must never appear on a real site by accident
                self.stdout.write('No admin user created: debug is off and no --admin-password given')

        created = 0
        for name, rating in PLAYERS:
            player, is_new = Player.get_by_name(name)
            if is_new:
                player.national_rating = rating
                player.wespa_rating = rating - 100
                player.save()
                created += 1

        self.stdout.write(self.style.SUCCESS('{0} players created'.format(created)))
