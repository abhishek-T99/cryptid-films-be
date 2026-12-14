"""Namespaced, like every app in this project — see README "Layout"."""

from django.urls import path

from chrome import views

app_name = "chrome"

urlpatterns = [
    path("navigation/", views.NavigationView.as_view(), name="navigation"),
    path("footer/", views.FooterView.as_view(), name="footer"),
    path("studio/", views.StudioView.as_view(), name="studio"),
]
