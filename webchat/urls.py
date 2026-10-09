from django.urls import path

from .views import chat_submit_json_view, conversation_action_json_view, conversation_bootstrap_json_view, conversation_view, document_action_json_view, download_view, sidebar_update_json_view


app_name = "webchat"


urlpatterns = [
    path("", conversation_view, name="home"),
    path("conversations/<str:conversation_id>/", conversation_view, name="conversation"),
    path("api/conversations/<str:conversation_id>/bootstrap/", conversation_bootstrap_json_view, name="conversation_bootstrap_json"),
    path("api/conversations/<str:conversation_id>/chat-submit/", chat_submit_json_view, name="chat_submit_json"),
    path("api/conversations/<str:conversation_id>/sidebar-update/", sidebar_update_json_view, name="sidebar_update_json"),
    path("api/conversations/<str:conversation_id>/document-action/", document_action_json_view, name="document_action_json"),
    path("api/conversations/<str:conversation_id>/conversation-action/", conversation_action_json_view, name="conversation_action_json"),
    path("downloads/<str:kind>/<str:conversation_id>/<str:payload>/", download_view, name="download"),
]