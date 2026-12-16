"""Admin user serializer helpers for scoped RBAC role assignments."""
import logging

from django.contrib.auth import get_user_model
from rest_framework import serializers

from core.db_schema import user_has_organization_role_column
from permissions_rbac.catalogue import ROLE_SLUG_SUPER_ADMIN
from permissions_rbac.models import DataroomRole, UserRoleAssignment
from permissions_rbac.services import (
    invalidate_organization_rbac_cache,
    invalidate_user_role_assignments_cache,
    set_org_wide_role_assignments,
)

logger = logging.getLogger(__name__)

User = get_user_model()


class OrganizationRoleNestedSerializer(serializers.Serializer):
    id = serializers.CharField()
    name = serializers.CharField()
    slug = serializers.CharField()
    is_system = serializers.BooleanField()


class OrganizationRoleAdminUserMixin:
    """Org-wide multi-role assignments on admin user endpoints."""

    @staticmethod
    def extract_organization_role_side_effects(validated_data):
        role_ids = validated_data.pop('_organization_role_ids', serializers.empty)
        return role_ids

    @staticmethod
    def apply_organization_role_side_effects(user, organization_role_ids):
        if organization_role_ids is serializers.empty:
            return user
        ids = [str(r) for r in (organization_role_ids or []) if r]
        roles = list(
            DataroomRole.objects.filter(id__in=ids, organization_id=user.organization_id)
        )
        if len(roles) != len(ids):
            raise serializers.ValidationError(
                {'organization_role_ids': 'One or more roles are invalid for this organization.'}
            )
        super_roles = [r for r in roles if r.slug == ROLE_SLUG_SUPER_ADMIN]
        if super_roles and len(ids) != 1:
            raise serializers.ValidationError(
                {
                    'organization_role_ids': (
                        'Super Admin cannot be combined with other roles in one assignment.'
                    )
                }
            )
        set_org_wide_role_assignments(user, ids)
        user.role = 'member'
        user.save(update_fields=['role', 'updated_at'])
        invalidate_organization_rbac_cache(str(user.organization_id))
        invalidate_user_role_assignments_cache(user.id)
        return user

    def get_fields(self):
        fields = super().get_fields()
        if user_has_organization_role_column():
            fields['organization_role'] = OrganizationRoleNestedSerializer(read_only=True, required=False)
            fields['organization_roles'] = serializers.SerializerMethodField(read_only=True)
            fields['organization_role_id'] = serializers.CharField(
                write_only=True,
                required=False,
                allow_null=True,
                allow_blank=True,
            )
            fields['organization_role_ids'] = serializers.ListField(
                child=serializers.CharField(),
                write_only=True,
                required=False,
            )
        fields['role_label'] = serializers.SerializerMethodField(read_only=True)
        fields['role_label_id'] = serializers.CharField(
            write_only=True,
            required=False,
            allow_null=True,
            allow_blank=True,
        )
        return fields

    def get_organization_roles(self, instance):
        rows = (
            UserRoleAssignment.objects.filter(user=instance, dataroom__isnull=True)
            .select_related('role')
            .order_by('role__name')
        )
        return [
            {
                'id': str(row.role.id),
                'name': row.role.name,
                'slug': row.role.slug,
                'is_system': row.role.is_system,
            }
            for row in rows
        ]

    @staticmethod
    def _legacy_role_label(instance):
        try:
            assignment = getattr(instance, 'role_label_assignment', None)
            if assignment is None and hasattr(instance, 'role_label_assignment_id'):
                return None
            label = getattr(assignment, 'role_label', None)
            if label is not None:
                return {'id': str(label.id), 'name': label.name}
        except Exception:
            logger.debug('Failed to resolve legacy role label for user %s', getattr(instance, 'pk', None), exc_info=True)
        return None

    def get_role_label(self, instance):
        roles = self.get_organization_roles(instance)
        if roles:
            return {'id': roles[0]['id'], 'name': roles[0]['name']}
        legacy = self._legacy_role_label(instance)
        if legacy:
            return legacy
        return None

    def to_representation(self, instance):
        data = super().to_representation(instance)
        if user_has_organization_role_column():
            roles = self.get_organization_roles(instance)
            data['organization_roles'] = roles
            data['organization_role'] = roles[0] if roles else None
        else:
            data.pop('organization_role', None)
            data.pop('organization_roles', None)
        return data

    def validate(self, attrs):
        attrs = super().validate(attrs)
        organization = self.context['request'].user.organization

        if not user_has_organization_role_column():
            attrs.pop('organization_role_id', None)
            attrs.pop('organization_role_ids', None)
            attrs.pop('role_label_id', None)
            return attrs

        organization_role_ids = attrs.pop('organization_role_ids', serializers.empty)
        organization_role_id = attrs.pop('organization_role_id', serializers.empty)
        legacy_label_id = attrs.pop('role_label_id', serializers.empty)

        if organization_role_ids is serializers.empty:
            if organization_role_id is not serializers.empty:
                if organization_role_id in (None, ''):
                    organization_role_ids = []
                else:
                    organization_role_ids = [organization_role_id]
            elif legacy_label_id is not serializers.empty:
                organization_role_ids = (
                    [legacy_label_id] if legacy_label_id not in (None, '') else []
                )

        attrs.pop('role', None)

        if organization_role_ids is not serializers.empty:
            ids = [str(r) for r in organization_role_ids if r]
            if ids:
                if not DataroomRole.objects.filter(id__in=ids, organization=organization).count() == len(ids):
                    raise serializers.ValidationError(
                        {'organization_role_ids': 'Invalid organization role for this organization.'}
                    )
            super_role = DataroomRole.objects.filter(
                organization=organization, slug=ROLE_SLUG_SUPER_ADMIN
            ).first()
            if self.instance and super_role:
                was_super = UserRoleAssignment.objects.filter(
                    user=self.instance,
                    role=super_role,
                    dataroom__isnull=True,
                ).exists()
                will_be_super = super_role and str(super_role.id) in ids
                new_active = attrs.get('is_active', self.instance.is_active)
                if was_super and (not will_be_super or new_active is False):
                    remaining = (
                        UserRoleAssignment.objects.filter(
                            role=super_role,
                            dataroom__isnull=True,
                            user__is_active=True,
                        )
                        .exclude(user=self.instance)
                        .values('user_id')
                        .distinct()
                        .count()
                    )
                    if remaining == 0:
                        raise serializers.ValidationError(
                            {
                                'detail': (
                                    'Cannot remove or deactivate the last active Super Admin '
                                    'of the organization.'
                                )
                            }
                        )
                    if self.instance == self.context['request'].user:
                        raise serializers.ValidationError(
                            {'detail': 'Super Admins cannot demote or deactivate their own account.'}
                        )
            attrs['_organization_role_ids'] = ids

        return attrs