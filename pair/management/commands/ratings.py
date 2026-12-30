from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from tools import plinrat


class Command(BaseCommand):
    help = 'A tool for importing ratings from .RT2 files'

    def add_arguments(self, parser):
        parser.add_argument('filename')

    @transaction.atomic
    def handle(self, *args, **options):
        try:
            count = plinrat.old_rating(options['filename'])
        except (OSError, ValueError) as e:
            raise CommandError(str(e))
        self.stdout.write(self.style.SUCCESS('Updated {0} players'.format(count)))
