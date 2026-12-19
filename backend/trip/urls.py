from django.urls import path

from . import views

urlpatterns = [
    path("trip/", views.trip, name="trip"),
    path("health/", views.health, name="health"),
]
