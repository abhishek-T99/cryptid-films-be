from rest_framework.routers import DefaultRouter

from people import views

app_name = "people"

router = DefaultRouter()
router.register("people", views.PersonViewSet, basename="person")

urlpatterns = router.urls
