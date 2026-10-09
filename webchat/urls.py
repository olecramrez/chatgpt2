from django.urls import path

from .views import chat_submit_json_view, conversation_view, download_view


app_name = "webchat"


urlpatterns = [
    path("", conversation_view, name="home"),
    path("conversations/<str:conversation_id>/", conversation_view, name="conversation"),
    path("api/conversations/<str:conversation_id>/chat-submit/", chat_submit_json_view, name="chat_submit_json"),
    path("downloads/<str:kind>/<str:conversation_id>/<str:payload>/", download_view, name="download"),
]