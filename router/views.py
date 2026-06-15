import requests
from django.conf import settings
from django.shortcuts import render
from django.views.decorators.http import require_GET
from rest_framework import serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView

from router.services import build_trip

CONTENT_SECURITY_POLICY = (
    "default-src 'self'; "
    "script-src 'self' https://unpkg.com 'unsafe-inline'; "
    "style-src 'self' https://unpkg.com 'unsafe-inline'; "
    "img-src 'self' data: https://unpkg.com https://tile.openstreetmap.org; "
    "connect-src 'self'"
)


@require_GET
def home(request):
    response = render(request, "map.html")
    response["Content-Security-Policy"] = CONTENT_SECURITY_POLICY
    return response


class RouteRequestSerializer(serializers.Serializer):
    start = serializers.CharField(max_length=settings.MAX_LOCATION_LENGTH)
    finish = serializers.CharField(max_length=settings.MAX_LOCATION_LENGTH)


class RouteView(APIView):
    def get(self, request):
        form = RouteRequestSerializer(data=request.query_params)
        if not form.is_valid():
            return Response(
                {"error": "Both 'start' and 'finish' are required, up to 200 characters each"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        start = form.validated_data["start"].strip()
        finish = form.validated_data["finish"].strip()
        if not start or not finish:
            return Response(
                {"error": "Both 'start' and 'finish' are required"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            result, code = build_trip(start, finish)
        except requests.RequestException:
            return Response(
                {"error": "A mapping service is unavailable, please try again"},
                status=status.HTTP_502_BAD_GATEWAY,
            )

        return Response(result, status=code)
