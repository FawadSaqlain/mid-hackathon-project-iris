from django.urls import path, include
from django.http import HttpResponseNotFound
urlpatterns = [
    path("auth/", include("iris.authentication.urls")),
    path("", include("iris.urls")),
    path("admin/", lambda request: HttpResponseNotFound("Not found")),
]
