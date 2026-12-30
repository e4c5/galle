from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from tools import tsh_to_json


class Command(BaseCommand):
    help = 'A tool for importing a tsh configuration file and data'

    def add_arguments(self, parser):
        parser.add_argument('config')
        parser.add_argument('data')

    @transaction.atomic
    def handle(self, *args, **options):
        try:
            with open(options['config']) as fp:
                tourney, created = tsh_to_json.process_config_tsh(fp.read())
            if not created:
                raise CommandError('A tournament by that name exists: {0}'.format(tourney.slug))
            players = tsh_to_json.tsh_to_json(options['data'])
            tsh_to_json.import_tournament(players, tourney)
        except (OSError, tsh_to_json.TSHImportError) as e:
            raise CommandError(str(e))

        self.stdout.write(self.style.SUCCESS('Imported {0} ({1} players)'.format(
            tourney.name, len(players) - 1)))
