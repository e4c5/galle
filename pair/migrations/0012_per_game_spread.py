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

    recompute_standings(apps)


def recompute_standings(apps):
    '''
    The totals of the participants were built from the running totals, so
    they have to follow. Historical models have no methods: this repeats
    what Tournament.recompute_standings does.
    '''
    RoundResult = apps.get_model('pair', 'RoundResult')
    Participant = apps.get_model('pair', 'Participant')

    totals = {}
    played = RoundResult.objects.filter(score_for__isnull=False, score_against__isnull=False)
    for participant_id, score_for, score_against, spread in played.values_list(
            'participant_id', 'score_for', 'score_against', 'spread').iterator():
        games, wins, total = totals.get(participant_id, (0, 0, 0))
        if score_for > score_against:
            wins += 1
        elif score_for == score_against:
            wins += 0.5
        totals[participant_id] = (games + 1, wins, total + spread)

    by_tournament = {}
    for participant in Participant.objects.select_related('player').iterator():
        participant.games, participant.wins, participant.spread = totals.get(participant.id, (0, 0, 0))
        by_tournament.setdefault(participant.tournament_id, []).append(participant)

    for participants in by_tournament.values():
        ranked = sorted(
            (p for p in participants if p.player.slug != 'bye'),
            key=lambda p: (-(p.wins or 0), -(p.spread or 0), -(p.old_rating or 0), p.seed or 0, p.id))
        for position, participant in enumerate(ranked, start=1):
            participant.position = position
        for participant in participants:
            if participant.player.slug == 'bye':
                participant.position = None  # the bye is not in the standings
        Participant.objects.bulk_update(participants, ['games', 'wins', 'spread', 'position'])


class Migration(migrations.Migration):

    dependencies = [
        ('pair', '0011_standings_cleanup'),
    ]

    operations = [
        migrations.RunPython(per_game_spread, migrations.RunPython.noop),
    ]
