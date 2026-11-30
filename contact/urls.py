from django.urls import path

from contact import views

app_name = "contact"

urlpatterns = [
    path("contact/desks/", views.ContactDeskListView.as_view(), name="desks"),
    path("contact/enquiry/", views.EnquirySubmissionView.as_view(), name="enquiry"),
    path("contact/press/", views.PressSubmissionView.as_view(), name="press"),
]
