from django.db import transaction
from django.utils.text import slugify
from rest_framework import serializers

from pair.models import (BYE_SLUG, TournamentRound, RoundResult, Participant, Tournament,
                         Player)

MAX_SCORE = 2000
# these would be swallowed by other routes under /api/
RESERVED_SLUGS = {'me', 'player', 'upload'}


class PlayerSerializer(serializers.ModelSerializer):
    slug = serializers.CharField(required=False, allow_blank=True)

    class Meta:
        model = Player
        fields = ['id', 'full_name', 'country', 'slug', 'wespa_rating', 'national_rating']

    def validate(self, attrs):
        slug = attrs.get('slug')
        if not slug:
            renamed = (self.instance is not None and 'full_name' in attrs
                       and attrs['full_name'] != self.instance.full_name)
            if self.instance is not None and not renamed:
                attrs.pop('slug', None)
                return attrs
            # a new name brings a new slug: that is what players are found by
            slug = slugify(attrs.get('full_name', ''))
            if not slug:
                raise serializers.ValidationError({'full_name': 'A proper name is required'})
        elif slug != slugify(slug):
            raise serializers.ValidationError({'slug': 'Only letters, numbers and hyphens please'})

        others = Player.objects.filter(slug=slug)
        if self.instance is not None:
            others = others.exclude(pk=self.instance.pk)
        if slug == BYE_SLUG or others.exists():
            raise serializers.ValidationError({'full_name': 'That player already exists'})

        attrs['slug'] = slug
        return attrs


class RoundSerializer(serializers.ModelSerializer):
    '''
    A round in our tournament

    The information includes pairing system, number of repeates, which round
    standings are used for pairing etc
    '''
    round_no = serializers.IntegerField(min_value=1)
    spread_cap = serializers.IntegerField(min_value=0, allow_null=True, required=False)
    repeats = serializers.IntegerField(min_value=0, required=False)

    class Meta:
        model = TournamentRound
        fields = ('id', 'round_no', 'spread_cap', 'pairing_system', 'repeats', 'based_on')
        validators = []  # (tournament, round_no) is looked after by the tournament serializer


class ResultSerializer(serializers.ModelSerializer):
    '''
    Results of a given round.

    Only the scores can be changed. Either both are numbers or both are null,
    the latter clears the result.
    '''
    participant = serializers.StringRelatedField()
    opponent = serializers.StringRelatedField()
    participant_id = serializers.IntegerField(read_only=True)
    opponent_id = serializers.IntegerField(read_only=True)
    round_no = serializers.IntegerField(read_only=True)
    score_for = serializers.IntegerField(min_value=0, max_value=MAX_SCORE, allow_null=True)
    score_against = serializers.IntegerField(min_value=0, max_value=MAX_SCORE, allow_null=True)

    class Meta:
        model = RoundResult
        fields = ('id', 'round_no', 'participant', 'participant_id', 'opponent', 'opponent_id',
                  'score_for', 'score_against', 'spread', 'first')
        read_only_fields = ('id', 'spread', 'first')

    def validate(self, attrs):
        missing = [name for name in ('score_for', 'score_against') if name not in attrs]
        if missing:
            raise serializers.ValidationError({name: 'This field is required.' for name in missing})
        if (attrs['score_for'] is None) != (attrs['score_against'] is None):
            raise serializers.ValidationError('Both scores are needed, or neither')
        if self.instance is not None and (
                self.instance.opponent.player.is_bye or self.instance.participant.player.is_bye):
            raise serializers.ValidationError('A bye is scored automatically')
        return attrs


class OffedField(serializers.Field):
    ''' 0 or 1, true or false '''

    def to_representation(self, value):
        return value or 0

    def to_internal_value(self, data):
        if data in (0, 1, '0', '1', True, False):
            return int(data)
        raise serializers.ValidationError('Must be 0 or 1')


class ParticipantSerializer(serializers.ModelSerializer):
    '''
    Used for the standings. Only the withdrawn flag (offed) can be changed
    '''
    player = PlayerSerializer(read_only=True)
    offed = OffedField()

    class Meta:
        model = Participant
        fields = ('id', 'player', 'games', 'wins', 'spread',
                  'old_rating', 'new_rating', 'position', 'offed', 'seed')
        read_only_fields = ('id', 'games', 'wins', 'spread', 'old_rating', 'new_rating',
                            'position', 'seed')


class ParticipantCreateSerializer(serializers.Serializer):
    player_id = serializers.IntegerField()


class PairSerializer(serializers.Serializer):
    round_no = serializers.IntegerField(min_value=1, required=False, allow_null=True)


class TournamentListSerializer(serializers.ModelSerializer):
    '''
    This serializer is only used to display the list of tournaments
    '''
    class Meta:
        model = Tournament
        fields = ('id', 'name', 'start_date', 'rated', 'slug')


class TournamentDetailSerializer(serializers.ModelSerializer):
    '''
    This serializer is for individual tournaments
    '''
    rounds = RoundSerializer(many=True, required=False)
    rated = serializers.BooleanField(required=False, default=True)

    class Meta:
        model = Tournament
        fields = ('id', 'name', 'start_date', 'rated', 'slug', 'num_rounds', 'current_round',
                  'rounds')
        read_only_fields = ('id', 'slug')

    def validate_name(self, name):
        slug = Tournament.tournament_slug(name)
        if not slug or slug in RESERVED_SLUGS:
            raise serializers.ValidationError('Please choose a different name')

        others = Tournament.objects.all()
        if self.instance is not None:
            others = others.exclude(pk=self.instance.pk)
        if others.filter(slug=slug).exists() or others.filter(name__iexact=name.strip()).exists():
            raise serializers.ValidationError('A tournament by that name already exists')
        return name.strip()

    def validate_rounds(self, rounds):
        numbers = [rnd['round_no'] for rnd in rounds]
        if len(numbers) != len(set(numbers)):
            raise serializers.ValidationError('Round numbers have to be unique')
        return rounds

    @transaction.atomic
    def create(self, validated_data):
        rounds = validated_data.pop('rounds', [])
        tournament = Tournament.objects.create(**validated_data)
        for rnd in rounds:
            TournamentRound.objects.create(tournament=tournament, **rnd)

        return tournament

    @transaction.atomic
    def update(self, instance, validated_data):
        '''
        The rounds are matched by round_no: existing ones are updated, new
        ones created and those that were left out are deleted - unless
        they have been paired already. Without `rounds` they are left alone.
        '''
        rounds = validated_data.pop('rounds', None)
        for name, value in validated_data.items():
            setattr(instance, name, value)
        instance.save()

        if rounds is not None:
            self.sync_rounds(instance, rounds)
        return instance

    def sync_rounds(self, tournament, rounds):
        existing = {rnd.round_no: rnd for rnd in tournament.rounds.all()}
        recompute = False

        for data in rounds:
            rnd = existing.pop(data['round_no'], None)
            if rnd is None:
                TournamentRound.objects.create(tournament=tournament, **data)
                continue

            old_cap = rnd.spread_cap
            for name, value in data.items():
                setattr(rnd, name, value)
            rnd.save()
            if rnd.spread_cap != old_cap:
                # the spreads of the games already played have to follow
                results = list(RoundResult.objects.filter(game=rnd))
                for result in results:
                    result.spread = RoundResult.capped_spread(
                        result.score_for, result.score_against, rnd.spread_cap)
                RoundResult.objects.bulk_update(results, ['spread'])
                recompute = recompute or bool(results)

        for rnd in existing.values():
            if RoundResult.objects.filter(game=rnd).exists():
                raise serializers.ValidationError(
                    {'rounds': 'Round {0} has been paired and cannot be removed'.format(rnd.round_no)})
            rnd.delete()

        if recompute:
            tournament.recompute_standings()
        # the prefetched rounds are stale by now
        getattr(tournament, '_prefetched_objects_cache', {}).pop('rounds', None)


class FileUploadSerializer(serializers.Serializer):
    '''
    Serializer for importing from TSH.

    Two different files will be uploaded - the first being the config.tsh and the
    second being the a.t file
    '''
    config = serializers.FileField()
    data = serializers.FileField()

    def validate_config(self, value):
        if value.size > 100 * 1024:
            raise serializers.ValidationError('Max size is 100k')
        return value

    def validate_data(self, value):
        if value.size > 500 * 1024:
            raise serializers.ValidationError('Max size is 500k')
        return value
