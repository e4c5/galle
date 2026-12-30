from rest_framework.routers import SimpleRouter
from django.urls import path
from api import views

# These come before the router so that they are not mistaken for the slug of a tournament
urlpatterns = [
    path('me/', views.MeView.as_view(), name='me'),
    path('upload/', views.FileUploadView.as_view(), name='upload'),
    path('<int:tournament>/pair/', views.PairView.as_view(), name='pair'),
]

router = SimpleRouter()
router.register(r'(?P<tournament>\d+)/results', views.ResultViewSet, basename='result')
router.register(r'(?P<tournament>\d+)/participant', views.ParticipantViewSet, basename='participant')
router.register(r'player', views.PlayerViewSet, basename='player')
router.register(r'', views.TournamentViewSet, basename='tournament')

urlpatterns += router.urls
