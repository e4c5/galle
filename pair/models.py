import re

from django.db import models, transaction
from django.utils.text import slugify

BYE_NAME = 'Bye'
BYE_SLUG = 'bye'


class Player(models.Model):
    '''
    A list of all known players.

    This table needs to be rather complicated because we cannot have records
    of all the tournaments that a player has taken part in. If we did we
    could have simply used a join to get that data.
    '''
    full_name = models.TextField()
    country = models.TextField(default='SL')
    slug = models.TextField(unique=True, blank=True)
    wespa_rating = models.IntegerField(null=True, blank=True)
    national_rating = models.IntegerField(null=True, blank=True)
    wespa_games = models.IntegerField(default=0)
    national_games = models.IntegerField(default=0)
    last_national = models.DateField(null=True, blank=True)
    last_wespa = models.DateField(null=True, blank=True)

    def __str__(self):
        return self.full_name

    @property
    def is_bye(self):
        return self.slug == BYE_SLUG

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.full_name)
        super().save(*args, **kwargs)

    @classmethod
    def get_bye(cls):
        ''' The pseudo player that stands in as the opponent in a bye '''
        player, _ = cls.objects.get_or_create(slug=BYE_SLUG, defaults={'full_name': BYE_NAME})
        return player

    @classmethod
    def get_by_name(cls, name, country='SL', create=True):
        '''
        Player names have extra spaces and other junk.

        This method will sift through that junk, clean up the user name
        and fetch the user from the database if a record is available.

        Some usernames are known to have errors, in such cases the NameCorrections
        models comes into place.

        Last but not least, if a user instance isn't found a new one will be
        created (provided that the create flag is set to True)

        Always returns a (player, created) tuple. The player is None when the
        name is blank.
        '''
        nl = (name or '').strip().lower()
        if not nl:
            return None, False

        parts = [part.strip() for part in nl.split(',')]
        if len(parts) > 1:
            # Surname, Firstname
            parts.reverse()
            name = " ".join(part for part in parts if part)
        else:
            name = nl
        slug = slugify(name)
        if not slug:
            return None, False

        correction = NameCorrection.objects.select_related('player').filter(
            slug=slug, player__isnull=False).first()
        if correction:
            return correction.player, False

        player = Player.objects.filter(slug=slug).first()
        if player is None:
            # slugs used to be truncated at 19 characters.
            player = Player.objects.filter(slug=slug[:19]).first()
        if player:
            return player, False

        player = Player(slug=slug, full_name=name.title(), country=country)
        if create:
            player.save()
        return player, True


class Tournament(models.Model):
    ''' A tournament can sometimes have many sections, they can be rated or unrated.
    But one thing for sure they will have at least two players
    '''
    start_date = models.TextField()
    name = models.TextField()
    rated = models.BooleanField(default=True)
    slug = models.TextField(unique=True, blank=True)

    players = models.ManyToManyField(Player, through='Participant')

    @classmethod
    def tournament_slug(cls, name):
        ''' Slugify tournament names so that we can use them in links '''
        name = re.sub(r'\(?sl\)?$', '', name.strip().lower())
        return slugify(name.strip())

    @classmethod
    def get_by_name(cls, tournament_name, start_date, rated=True):
        ''' Fetches a tournament instance from the databse, creates one if needed '''
        slug = cls.tournament_slug(tournament_name)
        tourney, _ = cls.objects.get_or_create(
            slug=slug, defaults={'name': tournament_name, 'rated': rated, 'start_date': start_date})
        return tourney

    def __str__(self):
        return self.name

    def get_absolute_url(self):
        return "/tournament/{0}/".format(self.slug)

    @property
    def num_rounds(self):
        '''
        Returns the number of rounds in the tournament
        '''
        return self.rounds.count()

    @property
    def current_round(self):
        '''
        The latest round that has been paired.

        That is the highest round number that has any results rows (with or
        without scores). 0 when nothing has been paired yet.
        '''
        latest = RoundResult.objects.filter(tournament=self).aggregate(
            latest=models.Max('game__round_no'))['latest']
        return latest or 0

    def is_round_complete(self, round_no):
        '''
        True when the round has been paired and every game in it has a score
        '''
        results = RoundResult.objects.filter(tournament=self, game__round_no=round_no)
        if not results.exists():
            return False
        return not results.filter(
            models.Q(score_for__isnull=True) | models.Q(score_against__isnull=True)).exists()

    def active_participants(self):
        ''' Participants who are still playing; never includes the Bye '''
        return self.participants.select_related('player').exclude(
            player__slug=BYE_SLUG).exclude(offed__gt=0)

    def get_bye_participant(self):
        participant, _ = Participant.objects.get_or_create(
            tournament=self, player=Player.get_bye())
        return participant

    def recompute_standings(self):
        '''
        Rebuilds games, wins, spread and position for every participant from
        the results. This is the only place where those numbers are produced.

        Only rows that have scores count; a game that has been paired but not
        played is neither a win, a loss nor a tie.
        '''
        totals = {}
        played = RoundResult.objects.filter(
            tournament=self, score_for__isnull=False, score_against__isnull=False
        ).values_list('participant_id', 'score_for', 'score_against', 'spread')

        for participant_id, score_for, score_against, spread in played:
            games, wins, total = totals.get(participant_id, (0, 0, 0))
            if score_for > score_against:
                wins += 1
            elif score_for == score_against:
                wins += 0.5
            totals[participant_id] = (games + 1, wins, total + spread)

        participants = list(self.participants.select_related('player'))
        for participant in participants:
            participant.games, participant.wins, participant.spread = totals.get(
                participant.id, (0, 0, 0))

        ranked = sorted((p for p in participants if not p.player.is_bye),
                        key=Participant.standing_key)
        for position, participant in enumerate(ranked, start=1):
            participant.position = position

        Participant.objects.bulk_update(participants, ['games', 'wins', 'spread', 'position'])
        return ranked

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = self.tournament_slug(self.name)

        super().save(*args, **kwargs)

    @transaction.atomic
    def delete(self, *args, **kwargs):
        # the results protect the participants and the rounds, so they go first
        RoundResult.objects.filter(tournament=self).delete()
        return super().delete(*args, **kwargs)


class TournamentRound(models.Model):
    ROUND_ROBIN = "ROUND_ROBIN"
    SWISS = "SWISS"
    KOTH = "KOTH"
    RANDOM = "RANDOM"
    MANUAL = "MANUAL"

    PAIRING_CHOICES = ([ROUND_ROBIN, 'Round Robin'], [SWISS, 'Swiss'],
                       [KOTH, 'KOTH'], [RANDOM, 'Random'], [MANUAL, "Manual"])

    tournament = models.ForeignKey(Tournament, on_delete=models.CASCADE, related_name='rounds')
    round_no = models.IntegerField()
    spread_cap = models.IntegerField(null=True, blank=True)
    pairing_system = models.CharField(max_length=16, choices=PAIRING_CHOICES)
    repeats = models.IntegerField(default=0)
    based_on = models.IntegerField(null=True, blank=True)

    class Meta:
        ordering = ['round_no']
        constraints = [
            models.UniqueConstraint(fields=['tournament', 'round_no'], name='unique_round_no'),
        ]

    def __str__(self):
        return 'Round {0}'.format(self.round_no)


class Rating(models.Model):
    player = models.ForeignKey(Player, on_delete=models.CASCADE)
    old_rating = models.IntegerField(default=0, null=True)
    new_rating = models.IntegerField(default=0, null=True)
    games = models.IntegerField(default=0, null=True)
    wins = models.FloatField(default=0, null=True)
    expected = models.FloatField(default=0, null=True)
    tournament = models.ForeignKey(Tournament, on_delete=models.CASCADE)


class NameCorrection(models.Model):
    '''
    There are countless mispellings in the tournament records. These leads
    to some players have two different recordsd and sometimes even ratings
    errors
    '''

    player = models.ForeignKey(Player, blank=True, null=True, on_delete=models.CASCADE)
    slug = models.TextField()
    correct_form = models.TextField()

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        if self.player_id is None:
            return

        old_player = Player.objects.filter(slug=self.slug).exclude(pk=self.player_id).first()
        if old_player:
            with transaction.atomic():
                Rating.objects.filter(player=old_player).update(player=self.player)
                Participant.objects.filter(player=old_player).update(player=self.player)
                old_player.delete()


class Participant(models.Model):
    ''' This is a Player who has taken part in a Tournament.
    Tournaments and players are linked 'through' this model.

    games, wins, spread and position are derived from the results, see
    Tournament.recompute_standings
    '''
    player = models.ForeignKey(Player, on_delete=models.CASCADE)
    old_rating = models.IntegerField(default=0, null=True)
    new_rating = models.IntegerField(default=0, null=True)
    games = models.IntegerField(default=0, null=True)
    wins = models.FloatField(default=0, null=True)

    tournament = models.ForeignKey(Tournament, on_delete=models.CASCADE, related_name='participants')

    spread = models.IntegerField(default=0, null=True)
    position = models.IntegerField(default=0, null=True)
    offed = models.IntegerField(default=0, null=True)
    seed = models.IntegerField(default=0, null=True)

    @classmethod
    def get_by_player(cls, player_name, tournament):
        player, _ = Player.get_by_name(player_name)
        if player is None:
            raise ValueError('A player name is required')
        participant, _ = Participant.objects.get_or_create(tournament=tournament, player=player)

        return participant

    def standing_key(self):
        ''' Sort key that puts the leader first '''
        return (-(self.wins or 0), -(self.spread or 0), -(self.old_rating or 0),
                self.seed or 0, self.id)

    def has_results(self):
        return RoundResult.objects.filter(
            models.Q(participant=self) | models.Q(opponent=self)).exists()

    def __str__(self):
        return str(self.player)

    class Meta:
        unique_together = ['player', 'tournament']


class RoundResult(models.Model):
    '''
    The result of a single round in a tournament, from one player's point of view.

    Every game has two rows that mirror each other. If the score_for and
    score_against are blank that means we haven't got the score just yet.
    '''
    participant = models.ForeignKey(Participant, related_name='player1', on_delete=models.PROTECT)
    opponent = models.ForeignKey(Participant, related_name='player2', on_delete=models.PROTECT)
    tournament = models.ForeignKey(Tournament, on_delete=models.CASCADE)
    game = models.ForeignKey(TournamentRound, on_delete=models.PROTECT)
    spread = models.IntegerField(default=0)  # the spread for this game.
        # in tournamens where there is a spread cap, this value will not be the difference between
        # score for and score against.
    position = models.IntegerField(default=0, null=True)  # the position at the end of this round
    score_for = models.IntegerField(null=True, blank=True)  # the players score
    score_against = models.IntegerField(null=True, blank=True)  # the opponent's score
    first = models.IntegerField(default=0)  # who start 1 means this player, 2 means the other 0 means tossed.

    class Meta:
        ordering = ['game__round_no', 'id']
        constraints = [
            # a player has one game a round: this is what stops a round from
            # being paired twice, whatever the database makes of row locks
            models.UniqueConstraint(fields=['game', 'participant'], name='one_game_a_round'),
        ]

    def __str__(self):
        return '{0} v {1} round {2}'.format(self.participant, self.opponent, self.game.round_no)

    @staticmethod
    def capped_spread(score_for, score_against, spread_cap=None):
        '''
        The spread of a game, limited to +/- spread_cap when there is a cap.
        A game without scores has no spread.
        '''
        if score_for is None or score_against is None:
            return 0
        spread = score_for - score_against
        if spread_cap is not None:
            spread = max(-spread_cap, min(spread_cap, spread))
        return spread

    @property
    def is_played(self):
        return self.score_for is not None and self.score_against is not None

    @transaction.atomic
    def save(self, *args, **kwargs):
        '''
        Saves the result to the disk.

        Limits the spread to the spread cap of the round, copies the score to
        the opponent's row for the same game and then updates the standings to
        reflect the new results.
        '''
        self.spread = self.capped_spread(self.score_for, self.score_against, self.game.spread_cap)
        super().save(*args, **kwargs)

        RoundResult.objects.filter(
            game_id=self.game_id, participant_id=self.opponent_id, opponent_id=self.participant_id
        ).exclude(pk=self.pk).update(
            spread=-self.spread, score_for=self.score_against, score_against=self.score_for)

        self.tournament.recompute_standings()

    @property
    def round_no(self):
        return self.game.round_no
