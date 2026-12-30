from importlib import import_module

from django.db import migrations, models
from django.db.models import Count, Min


def remove_duplicate_results(apps, schema_editor):
    '''
    A TSH file that was uploaded twice used to be imported twice. Of the rows
    for the same player in the same round only the first is kept, and if any
    were removed the standings are rebuilt.
    '''
    RoundResult = apps.get_model('pair', 'RoundResult')
    duplicates = (RoundResult.objects.values('game_id', 'participant_id')
                  .annotate(rows=Count('id'), first=Min('id')).filter(rows__gt=1))
    removed = 0
    for duplicate in list(duplicates):
        extra = RoundResult.objects.filter(
            game_id=duplicate['game_id'], participant_id=duplicate['participant_id']
        ).exclude(pk=duplicate['first'])
        removed += extra.count()
        extra.delete()

    if removed:
        import_module('pair.migrations.0012_per_game_spread').recompute_standings(apps)


class Migration(migrations.Migration):

    dependencies = [
        ('pair', '0012_per_game_spread'),
    ]

    operations = [
        migrations.RunPython(remove_duplicate_results, migrations.RunPython.noop),
        migrations.AddConstraint(
            model_name='roundresult',
            constraint=models.UniqueConstraint(fields=('game', 'participant'), name='one_game_a_round'),
        ),
    ]
