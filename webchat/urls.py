from django.urls import path

from .views import conversation_view, download_view


app_name = "webchat"


urlpatterns = [
    path("", conversation_view, name="home"),
    path("conversations/<str:conversation_id>/", conversation_view, name="conversation"),
    path("downloads/<str:kind>/<str:conversation_id>/<str:payload>/", download_view, name="download"),
]