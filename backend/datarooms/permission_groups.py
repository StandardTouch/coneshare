from django.db import transaction

from core.models import Organization

from .models import (
    DataroomCollaborator,
    DataroomPermissionGroup,
    DataroomPermissionGroupItem,
)
from .permission_catalog import DEFAULT_GROUPS, normalize_permission_map


def _write_group_items(group, permissions):
    normalized = normalize_permission_map(permissions)
    existing = {item.permission_key: item for item in group.items.all()}
    for key, value in normalized.items():
        enabled = value is True or value in ('own', 'any')
        scope = value if key in ('rename', 'move', 'remove') else ''
        item = existing.get(key)
        if item:
            item.enabled = enabled
            item.scope = scope or ''
            item.save(update_fields=['enabled', 'scope', 'updated_at'])
        else:
            DataroomPermissionGroupItem.objects.create(
                group=group,
                permission_key=key,
                enabled=enabled,
                scope=scope or '',
            )


def ensure_default_permission_groups(organization):
    if organization is None:
        return {}
    groups = {}
    for spec in DEFAULT_GROUPS:
        group, created = DataroomPermissionGroup.objects.get_or_create(
            organization=organization,
            slug=spec['slug'],
            defaults={
                'name': spec['name'],
                'description': spec['description'],
                'is_system': True,
            },
        )
        if created or not group.items.exists():
            _write_group_items(group, spec['permissions'])
        groups[spec['slug']] = group
    return groups


def ensure_default_permission_groups_for_all_orgs():
    for organization in Organization.objects.all():
        ensure_default_permission_groups(organization)


def get_viewer_group(organization):
    groups = ensure_default_permission_groups(organization)
    return groups.get('viewer')


def assign_missing_collaborator_groups():
    for collaborator in DataroomCollaborator.objects.filter(permission_group__isnull=True).select_related('dataroom'):
        viewer = get_viewer_group(collaborator.dataroom.organization)
        if viewer:
            collaborator.permission_group = viewer
            collaborator.save(update_fields=['permission_group', 'updated_at'])


@transaction.atomic
def seed_permission_groups_and_assign_viewers():
    ensure_default_permission_groups_for_all_orgs()
    assign_missing_collaborator_groups()
