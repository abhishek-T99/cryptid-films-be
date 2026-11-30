"""Namespaced, like every app in this project — see README "Layout"."""

from django.urls import path

from pages import views

app_name = "pages"

urlpatterns = [
    path("pages/", views.PageDetailView.as_view(), name="detail"),
]
