from django.db.models import Q

from datarooms.access import (
    get_user_dataroom_permissions,
    user_can_see_folder,
)
from datarooms.models import (
    Dataroom,
    DataroomCollaborator,
    DataroomDocument,
    DataroomFolder,
)
from datarooms.permission_catalog import (
    PERMISSION_GROUPS_UI,
    PERMISSION_LABELS,
    SCOPED_PERMISSION_KEYS,
    full_access_permissions,
)
from datarooms.utils import is_dataroom_owner


def permission_groups_ui():
    return [
        {
            'id': group['id'],
            'label': group['label'],
            'items': [
                {
                    'key': key,
                    'label': PERMISSION_LABELS.get(key, key),
                    'scoped': key in SCOPED_PERMISSION_KEYS,
                }
                for key in group['keys']
            ],
        }
        for group in PERMISSION_GROUPS_UI
    ]


def _upload_totals(user, dataroom):
    documents = {}
    queryset = (
        DataroomDocument.objects.filter(
            dataroom=dataroom,
            document__created_by=user,
            document__deleted_at__isnull=True,
        )
        .select_related('document')
    )
    for item in queryset:
        documents[item.document_id] = item.document.file_size or 0
    return len(documents), sum(documents.values())


def _folder_access_summary(user, dataroom):
    restricted = list(
        DataroomFolder.objects.filter(dataroom=dataroom, access_restricted=True)
    )
    if not restricted or is_dataroom_owner(user, dataroom) or getattr(user, 'role', '') == 'admin':
        return {
            'mode': 'all',
            'restricted_folder_count': len(restricted),
            'allowed_restricted_folder_count': len(restricted),
        }
    allowed = sum(1 for folder in restricted if user_can_see_folder(user, folder))
    return {
        'mode': 'restricted',
        'restricted_folder_count': len(restricted),
        'allowed_restricted_folder_count': allowed,
    }


def _permission_group_payload(user, dataroom, membership):
    if is_dataroom_owner(user, dataroom):
        return {'id': None, 'name': 'Owner', 'slug': 'owner'}
    if getattr(user, 'role', '') == 'admin':
        return {'id': None, 'name': 'Admin', 'slug': 'admin'}
    group = membership.permission_group if membership else None
    if not group:
        return {'id': None, 'name': 'Viewer', 'slug': 'viewer'}
    return {'id': str(group.id), 'name': group.name, 'slug': group.slug}


def build_user_dataroom_access_report(user):
    memberships = {
        item.dataroom_id: item
        for item in DataroomCollaborator.objects.filter(user=user).select_related('permission_group')
    }
    rooms = (
        Dataroom.objects.filter(
            Q(created_by=user) | Q(id__in=memberships.keys()),
            organization=user.organization,
        )
        .distinct()
        .order_by('name', 'id')
    )

    results = []
    uploaded_file_count = 0
    uploaded_bytes = 0
    owned_count = 0
    joined_count = 0

    for room in rooms:
        membership = memberships.get(room.id)
        is_owner = is_dataroom_owner(user, room)
        access_role = 'owner' if is_owner else 'collaborator'
        if is_owner:
            owned_count += 1
        else:
            joined_count += 1

        file_count, file_bytes = _upload_totals(user, room)
        uploaded_file_count += file_count
        uploaded_bytes += file_bytes
        permissions = get_user_dataroom_permissions(user, room)
        if is_owner or getattr(user, 'role', '') == 'admin':
            permissions = full_access_permissions()

        joined_at = room.created_at if is_owner else (membership.created_at if membership else room.created_at)
        results.append({
            'id': str(room.id),
            'name': room.name,
            'access_role': access_role,
            'permission_group': _permission_group_payload(user, room, membership),
            'permissions': permissions,
            'permission_groups': permission_groups_ui(),
            'uploaded_file_count': file_count,
            'uploaded_bytes': file_bytes,
            'folder_access': _folder_access_summary(user, room),
            'joined_at': joined_at.isoformat() if joined_at else None,
            'created_at': room.created_at.isoformat() if room.created_at else None,
        })

    return {
        'count': len(results),
        'owned_count': owned_count,
        'joined_count': joined_count,
        'uploaded_file_count': uploaded_file_count,
        'uploaded_bytes': uploaded_bytes,
        'results': results,
    }
