from django.urls import path

from notes import views

urlpatterns = [
    path("", views.index, name="notes-index"),
    path("state/", views.state, name="notes-state"),
    path("action/", views.action, name="notes-action"),
    path("vision/", views.vision, name="notes-vision"),
    path("analysis/", views.analysis, name="notes-analysis"),
    path("export/", views.export, name="notes-export"),
]
