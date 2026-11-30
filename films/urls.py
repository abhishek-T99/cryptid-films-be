"""Namespaced, like every app in this project — see README "Layout"."""

from django.urls import path
from rest_framework.routers import DefaultRouter

from films import views

app_name = "films"

router = DefaultRouter()
router.register("movies", views.MovieViewSet, basename="movie")

urlpatterns = [
    path("home/", views.HomeView.as_view(), name="home"),
    *router.urls,
]
