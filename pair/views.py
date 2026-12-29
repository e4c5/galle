from django.shortcuts import render
from django.views.decorators.csrf import ensure_csrf_cookie


@ensure_csrf_cookie
def home(request):
    '''
    The single page app. It takes care of its own routing and talks to the API.
    '''
    return render(request, "index.html")
