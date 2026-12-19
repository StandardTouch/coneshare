from rest_framework import status, viewsets
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from drf_spectacular.utils import extend_schema

from core.permissions import APIKeyTierPermission, IsAdmin

from .models import DataroomCollaborator, DataroomPermissionGroup
from .permission_groups import ensure_default_permission_groups
from .permission_serializers import DataroomPermissionGroupSerializer


@extend_schema(tags=['datarooms'])
class DataroomPermissionGroupViewSet(viewsets.ModelViewSet):
    serializer_class = DataroomPermissionGroupSerializer
    permission_classes = [IsAuthenticated, APIKeyTierPermission]
    pagination_class = None

    def get_permissions(self):
        if self.action in ('create', 'update', 'partial_update', 'destroy'):
            return [IsAuthenticated(), IsAdmin(), APIKeyTierPermission()]
        return super().get_permissions()

    def get_queryset(self):
        user = self.request.user
        ensure_default_permission_groups(user.organization)
        return DataroomPermissionGroup.objects.filter(
            organization=user.organization
        ).prefetch_related('items')

    def destroy(self, request, *args, **kwargs):
        group = self.get_object()
        if group.is_system:
            raise PermissionDenied('Default permission groups cannot be deleted.')
        if DataroomCollaborator.objects.filter(permission_group=group).exists():
            raise ValidationError('This permission group is assigned to collaborators and cannot be deleted.')
        group.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
