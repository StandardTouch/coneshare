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
    ALL_PERMISSION_KEYS,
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


def format_permission_export_value(value):
    if value == 'own':
        return 'Own'
    if value == 'any':
        return 'Any'
    if value is True:
        return 'On'
    return 'Off'


def folder_access_export_label(folder_access):
    folder_access = folder_access or {}
    if folder_access.get('mode') == 'restricted':
        allowed = folder_access.get('allowed_restricted_folder_count') or 0
        total = folder_access.get('restricted_folder_count') or 0
        return f'{allowed} of {total} restricted folders'
    return 'All folders'


def dataroom_access_csv_headers():
    return [
        'User name',
        'User email',
        'Account role',
        'Dataroom name',
        'Access',
        'Permission group',
        'Files uploaded',
        'Upload size',
        'Upload size (bytes)',
        'Folder access',
        'Joined on (UTC)',
        *[PERMISSION_LABELS.get(key, key) for key in ALL_PERMISSION_KEYS],
    ]


def dataroom_access_csv_rows(user, report, format_bytes):
    rows = []
    account_role = user.role.capitalize() if user.role else ''
    for room in report.get('results') or []:
        permissions = room.get('permissions') or {}
        joined_at = room.get('joined_at') or ''
        if joined_at:
            joined_at = joined_at.replace('T', ' ').replace('+00:00', ' UTC')
            if joined_at.endswith('Z'):
                joined_at = joined_at[:-1] + ' UTC'
        access_role = 'Owner' if room.get('access_role') == 'owner' else 'Collaborator'
        uploaded_bytes = room.get('uploaded_bytes') or 0
        rows.append([
            user.name or '',
            user.email or '',
            account_role,
            room.get('name') or '',
            access_role,
            (room.get('permission_group') or {}).get('name') or '',
            room.get('uploaded_file_count') or 0,
            format_bytes(uploaded_bytes),
            uploaded_bytes,
            folder_access_export_label(room.get('folder_access')),
            joined_at,
            *[format_permission_export_value(permissions.get(key)) for key in ALL_PERMISSION_KEYS],
        ])
    return rows
