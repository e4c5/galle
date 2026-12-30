from django.db import IntegrityError, transaction
from django.db.models import Max
from django.shortcuts import get_object_or_404
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import ensure_csrf_cookie

from rest_framework import mixins, status, viewsets, generics
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from api import serializers
from pair import pairing
from pair.models import BYE_SLUG, RoundResult, Participant, Tournament, Player
from tools import tsh_to_json


@method_decorator(ensure_csrf_cookie, name='dispatch')
class MeView(APIView):
    '''
    Who is logged in. Also hands out the CSRF cookie that is needed for writing.
    '''
    permission_classes = [AllowAny]

    def get(self, request):
        user = request.user
        if user.is_authenticated:
            return Response({'username': user.get_username(), 'is_authenticated': True})
        return Response({'username': None, 'is_authenticated': False})


class TournamentViewSet(viewsets.ModelViewSet):
    '''
    Handles the tournaments
    '''
    lookup_field = 'slug'

    def get_serializer_class(self):
        if self.action == 'list':
            return serializers.TournamentListSerializer

        return serializers.TournamentDetailSerializer

    def get_queryset(self):
        return Tournament.objects.prefetch_related('rounds').order_by('-start_date', '-id')


class TournamentChildMixin:
    ''' For the things that live under /api/<tournament id>/ '''

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        self.tournament = get_object_or_404(Tournament, pk=self.kwargs['tournament'])


def int_param(request, name):
    ''' An optional integer from the query string '''
    value = request.query_params.get(name)
    if value in (None, ''):
        return None
    try:
        return int(value)
    except ValueError:
        raise ValidationError({name: 'A valid integer is required.'})


class ResultViewSet(TournamentChildMixin, mixins.ListModelMixin, mixins.RetrieveModelMixin,
                    mixins.UpdateModelMixin, viewsets.GenericViewSet):
    '''
    Handles displaying and updating results of a tournament.

    Filter with ?round=N or ?participant=<id>
    '''
    serializer_class = serializers.ResultSerializer

    def get_queryset(self):
        qs = RoundResult.objects.exclude(participant__player__slug=BYE_SLUG
                ).filter(tournament_id=self.kwargs['tournament']
                ).select_related('participant__player', 'opponent__player', 'game'
                ).order_by('game__round_no', 'id')

        if self.action == 'list':
            rnd = int_param(self.request, 'round')
            if rnd is not None:
                qs = qs.filter(game__round_no=rnd)

            participant = int_param(self.request, 'participant')
            if participant is not None:
                qs = qs.filter(participant_id=participant)
        return qs

    def perform_update(self, serializer):
        serializer.save()
        # the standings have changed, the row has not been told
        serializer.instance.refresh_from_db()


class PlayerViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.CreateModelMixin,
                    mixins.UpdateModelMixin, viewsets.GenericViewSet):
    serializer_class = serializers.PlayerSerializer

    def get_queryset(self):
        return Player.objects.exclude(slug=BYE_SLUG).order_by('full_name', 'id')

    @action(detail=False, methods=['get'])
    def search(self, request):
        '''
        Players whose name contains ?q=
        '''
        q = request.query_params.get('q', '').strip()
        if not q:
            return Response([])
        query = self.get_queryset().filter(full_name__icontains=q)[:50]
        return Response(self.get_serializer(query, many=True).data)


class ParticipantViewSet(TournamentChildMixin, viewsets.ModelViewSet):
    '''
    Handles the standings of a given tournament
    '''
    serializer_class = serializers.ParticipantSerializer

    def get_queryset(self):
        return Participant.objects.select_related('player').filter(
            tournament_id=self.kwargs['tournament']).exclude(
            player__slug=BYE_SLUG).order_by('position', 'id')

    @transaction.atomic
    def create(self, request, *args, **kwargs):
        '''
        Create a new participant from the post data.

        A player record should already exists.
        '''
        serializer = serializers.ParticipantCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        tournament = self.tournament
        player = Player.objects.exclude(slug=BYE_SLUG).filter(
            pk=serializer.validated_data['player_id']).first()
        if player is None:
            raise ValidationError({'player_id': "Player does not exist"})
        if Participant.objects.filter(tournament=tournament, player=player).exists():
            raise ValidationError({'player_id': "The player is already registered"})

        try:
            with transaction.atomic():
                participant = Participant.objects.create(
                    player=player, tournament=tournament, old_rating=player.national_rating,
                    games=0, wins=0, offed=0, spread=0, position=0,
                    # after the highest one: a count would hand out a seed again
                    # once somebody has been removed
                    seed=(tournament.participants.aggregate(Max('seed'))['seed__max'] or 0) + 1)
        except IntegrityError:
            raise ValidationError({'player_id': "The player is already registered"})

        tournament.recompute_standings()
        participant.refresh_from_db()
        return Response(self.get_serializer(participant).data, status=status.HTTP_201_CREATED)

    @transaction.atomic
    def perform_destroy(self, instance):
        if instance.has_results():
            raise ValidationError({'detail': 'This player has been paired; withdraw them instead'})
        instance.delete()
        self.tournament.recompute_standings()


class PairView(TournamentChildMixin, APIView):
    '''
    POST pairs a round (the next one by default), DELETE takes the pairings of
    the latest round back as long as it has no scores.
    '''

    def post(self, request, *args, **kwargs):
        serializer = serializers.PairSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            results = pairing.pair_round(self.tournament, serializer.validated_data.get('round_no'))
        except pairing.PairingError as e:
            return Response({'detail': str(e)}, status=status.HTTP_400_BAD_REQUEST)

        data = serializers.ResultSerializer(results, many=True).data
        return Response(data, status=status.HTTP_201_CREATED)

    def delete(self, request, *args, **kwargs):
        try:
            pairing.unpair_round(self.tournament, int_param(request, 'round_no'))
        except pairing.PairingError as e:
            return Response({'detail': str(e)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(status=status.HTTP_204_NO_CONTENT)


class FileUploadView(generics.GenericAPIView):
    '''
    Imports a tournament from TSH: the config.tsh file and the data (a.t) file
    '''
    parser_classes = [FormParser, MultiPartParser]
    serializer_class = serializers.FileUploadSerializer

    def post(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        if not serializer.is_valid():
            message = '; '.join('{0}: {1}'.format(field, ' '.join(str(e) for e in errors))
                                for field, errors in serializer.errors.items())
            return Response({'error': message}, status=status.HTTP_400_BAD_REQUEST)

        try:
            config = serializer.validated_data['config'].read().decode('utf-8')
            data = serializer.validated_data['data'].read().decode('utf-8')
        except UnicodeDecodeError:
            return Response({'error': 'The files should be plain text'},
                            status=status.HTTP_400_BAD_REQUEST)

        try:
            with transaction.atomic():
                tourney, created = tsh_to_json.process_config_tsh(config)
                if not created:
                    raise tsh_to_json.TSHImportError('A tournament by that name exists')
                players = tsh_to_json.tsh_to_json_data(data.splitlines())
                tsh_to_json.import_tournament(players, tourney)
        except tsh_to_json.TSHImportError as e:
            return Response({'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)

        return Response({'status': 'ok', 'slug': tourney.slug})
