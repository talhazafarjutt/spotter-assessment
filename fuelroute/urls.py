from django.urls import path

from router import views

urlpatterns = [
    path("", views.home),
    path("api/route", views.RouteView.as_view()),
]
