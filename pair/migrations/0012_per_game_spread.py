from django.db import migrations


def per_game_spread(apps, schema_editor):
    '''
    Imported results used to carry the running total of the spread. From now
    on a row has the spread of its own game, limited by the cap of the round.
    '''
    RoundResult = apps.get_model('pair', 'RoundResult')
    for result in RoundResult.objects.select_related('game').iterator():
        if result.score_for is None or result.score_against is None:
            spread = 0
        else:
            spread = result.score_for - result.score_against
            cap = result.game.spread_cap
            if cap is not None:
                spread = max(-cap, min(cap, spread))
        if spread != result.spread:
            result.spread = spread
            result.save(update_fields=['spread'])


class Migration(migrations.Migration):

    dependencies = [
        ('pair', '0011_standings_cleanup'),
    ]

    operations = [
        migrations.RunPython(per_game_spread, migrations.RunPython.noop),
    ]
