from drf_spectacular.views import SpectacularAPIView, SpectacularRedocView, SpectacularSwaggerView
from rest_framework.permissions import AllowAny


class _PublicSchemaMixin:
    """The docs page is public. Callers authorize inside Swagger with their own token."""

    authentication_classes = []
    permission_classes = [AllowAny]


class PublicSpectacularAPIView(_PublicSchemaMixin, SpectacularAPIView):
    pass


class PublicSpectacularSwaggerView(_PublicSchemaMixin, SpectacularSwaggerView):
    pass


class PublicSpectacularRedocView(_PublicSchemaMixin, SpectacularRedocView):
    pass
