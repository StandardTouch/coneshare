from django.db import transaction

from core.models import Organization

from .models import (
    DataroomCollaborator,
    DataroomPermissionGroup,
    DataroomPermissionGroupItem,
)
from .permission_catalog import (
    ALL_PERMISSION_KEYS,
    DEFAULT_GROUPS,
    SCOPED_PERMISSION_KEYS,
    empty_permissions,
    normalize_permission_map,
)


def _item_fields(key, value):
    enabled = value is True or value in ('own', 'any')
    scope = value if key in SCOPED_PERMISSION_KEYS else ''
    return enabled, scope or ''


def ensure_missing_permission_keys(group):
    """Add catalog keys that older groups do not have yet. Existing values stay unchanged."""
    if group is None:
        return None
    existing_keys = set(group.items.values_list('permission_key', flat=True))
    missing = [key for key in ALL_PERMISSION_KEYS if key not in existing_keys]
    if not missing:
        return group

    if group.is_system:
        spec = next((item for item in DEFAULT_GROUPS if item['slug'] == group.slug), None)
        defaults = normalize_permission_map(spec['permissions'] if spec else {})
    else:
        defaults = empty_permissions()

    for key in missing:
        enabled, scope = _item_fields(key, defaults[key])
        DataroomPermissionGroupItem.objects.create(
            group=group,
            permission_key=key,
            enabled=enabled,
            scope=scope,
        )
    return group


def _write_group_items(group, permissions):
    normalized = normalize_permission_map(permissions)
    existing = {item.permission_key: item for item in group.items.all()}
    for key, value in normalized.items():
        enabled, scope = _item_fields(key, value)
        item = existing.get(key)
        if item:
            item.enabled = enabled
            item.scope = scope
            item.save(update_fields=['enabled', 'scope', 'updated_at'])
        else:
            DataroomPermissionGroupItem.objects.create(
                group=group,
                permission_key=key,
                enabled=enabled,
                scope=scope,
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
        else:
            ensure_missing_permission_keys(group)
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
