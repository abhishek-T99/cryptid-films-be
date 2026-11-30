from rest_framework.routers import DefaultRouter

from services import views

app_name = "services"

router = DefaultRouter()
router.register("services", views.ServiceOfferingViewSet, basename="service")

urlpatterns = router.urls
