from django.contrib import admin
from pair.models import (Tournament, TournamentRound, Participant, RoundResult, Player,
                         NameCorrection)


class RoundInline(admin.TabularInline):
    model = TournamentRound
    extra = 0


@admin.register(Tournament)
class TournamentAdmin(admin.ModelAdmin):
    list_display = ['name', 'start_date', 'rated']
    inlines = [RoundInline]


@admin.register(Participant)
class ParticipantAdmin(admin.ModelAdmin):
    list_display = ['player', 'tournament', 'old_rating', 'new_rating', 'wins', 'spread', 'position']
    list_filter = ['tournament']


@admin.register(RoundResult)
class ResultAdmin(admin.ModelAdmin):
    list_display = ['participant', 'opponent', 'game', 'score_for', 'score_against', 'spread']
    list_filter = ['tournament']


@admin.register(Player)
class PlayerAdmin(admin.ModelAdmin):
    list_display = ['full_name', 'country', 'national_rating', 'wespa_rating']
    search_fields = ['full_name']


admin.site.register(NameCorrection)
