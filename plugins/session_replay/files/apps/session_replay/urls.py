from django.urls import path

from . import views

app_name = "session_replay"

urlpatterns = [
    path("ingest/", views.ingest, name="ingest"),
]
