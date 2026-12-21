from rest_framework.exceptions import PermissionDenied

from .models import (
    DataroomCollaborator,
    DataroomDocument,
    DataroomFolder,
    DataroomFolderAccess,
)
from .permission_catalog import (
    SCOPE_ANY,
    SCOPE_OFF,
    SCOPE_OWN,
    empty_permissions,
    full_access_permissions,
)
from .permission_groups import ensure_missing_permission_keys, get_viewer_group
from .utils import is_dataroom_owner, is_dataroom_owner_or_admin


DENIED_DETAIL = 'You do not have permission to perform this action in this dataroom.'


def _is_admin_for_dataroom(user, dataroom) -> bool:
    return (
        getattr(user, 'role', '') == 'admin'
        and getattr(dataroom, 'organization_id', None) == getattr(user, 'organization_id', None)
    )


def get_collaborator_membership(user, dataroom):
    if not user or not getattr(user, 'is_authenticated', False):
        return None
    return (
        DataroomCollaborator.objects.filter(dataroom=dataroom, user=user)
        .select_related('permission_group')
        .first()
    )


def get_user_dataroom_permissions(user, dataroom):
    if not user or not getattr(user, 'is_authenticated', False) or dataroom is None:
        return empty_permissions()
    if is_dataroom_owner(user, dataroom) or _is_admin_for_dataroom(user, dataroom):
        return full_access_permissions()
    membership = get_collaborator_membership(user, dataroom)
    if not membership:
        return empty_permissions()
    group = membership.permission_group or get_viewer_group(dataroom.organization)
    if not group:
        return empty_permissions()
    ensure_missing_permission_keys(group)
    return group.permission_map()


def has_dataroom_permission(user, dataroom, permission_key) -> bool:
    permissions = get_user_dataroom_permissions(user, dataroom)
    value = permissions.get(permission_key)
    if permission_key in ('rename', 'move', 'remove'):
        return value in (SCOPE_OWN, SCOPE_ANY)
    return bool(value)


def get_item_owner_id(item):
    if isinstance(item, DataroomFolder):
        return item.created_by_id
    if isinstance(item, DataroomDocument):
        document = getattr(item, 'document', None)
        return getattr(document, 'created_by_id', None)
    return getattr(item, 'created_by_id', None)


def can_act_on_item(user, dataroom, permission_key, item) -> bool:
    if is_dataroom_owner(user, dataroom) or _is_admin_for_dataroom(user, dataroom):
        return True
    permissions = get_user_dataroom_permissions(user, dataroom)
    scope = permissions.get(permission_key, SCOPE_OFF)
    if scope == SCOPE_ANY:
        return True
    if scope == SCOPE_OWN:
        return get_item_owner_id(item) == getattr(user, 'id', None)
    return False


def assert_dataroom_permission(user, dataroom, permission_key, detail=None):
    if not has_dataroom_permission(user, dataroom, permission_key):
        raise PermissionDenied(detail or DENIED_DETAIL)


def assert_item_permission(user, dataroom, permission_key, item, detail=None):
    if not can_act_on_item(user, dataroom, permission_key, item):
        raise PermissionDenied(detail or DENIED_DETAIL)


def assert_owner_or_permission(user, dataroom, permission_key, detail=None):
    if is_dataroom_owner_or_admin(user, dataroom):
        return
    assert_dataroom_permission(user, dataroom, permission_key, detail=detail)


def _folder_access_maps(dataroom):
    folders = list(DataroomFolder.objects.filter(dataroom=dataroom).only(
        'id', 'parent_id', 'access_restricted', 'dataroom_id'
    ))
    folder_by_id = {folder.id: folder for folder in folders}
    allowed_users = {}
    for folder_id, user_id in DataroomFolderAccess.objects.filter(
        folder__dataroom=dataroom
    ).values_list('folder_id', 'user_id'):
        allowed_users.setdefault(folder_id, set()).add(user_id)
    return folder_by_id, allowed_users


def user_can_see_folder(user, folder) -> bool:
    if folder is None:
        return True
    dataroom = folder.dataroom
    if is_dataroom_owner(user, dataroom) or _is_admin_for_dataroom(user, dataroom):
        return True
    if not get_collaborator_membership(user, dataroom):
        return False

    folder_by_id, allowed_users = _folder_access_maps(dataroom)
    current = folder_by_id.get(folder.id, folder)
    visited = set()
    user_id = getattr(user, 'id', None)
    while current and current.id not in visited:
        visited.add(current.id)
        if current.access_restricted and user_id not in allowed_users.get(current.id, set()):
            return False
        parent_id = current.parent_id
        current = folder_by_id.get(parent_id) if parent_id else None
    return True


def _user_may_use_dataroom_document_action(user, document, permission_key, dataroom_id=None) -> bool:
    """Return True when the user may perform a dataroom document action on this access path."""
    if not user or not document:
        return False

    is_admin = (
        getattr(user, 'role', '') == 'admin'
        and document.organization_id == getattr(user, 'organization_id', None)
    )
    if is_admin or document.created_by_id == getattr(user, 'id', None):
        return True

    placements = list(
        DataroomDocument.objects.filter(document=document).select_related('dataroom', 'folder')
    )
    if dataroom_id:
        placements = [
            item for item in placements
            if str(item.dataroom_id) == str(dataroom_id)
        ]
        if not placements:
            return False

    if not placements:
        return True

    return any(
        user_can_see_document(user, item) and has_dataroom_permission(user, item.dataroom, permission_key)
        for item in placements
    )


def user_may_print_document(user, document, dataroom_id=None) -> bool:
    """Return True when the user may print this document from the current access path."""
    return _user_may_use_dataroom_document_action(user, document, 'print', dataroom_id=dataroom_id)


def user_may_download_document(user, document, dataroom_id=None) -> bool:
    """Return True when the user may download this document from the current access path."""
    return _user_may_use_dataroom_document_action(user, document, 'download', dataroom_id=dataroom_id)


def user_can_open_document(user, document) -> bool:
    """Return True when the user may open a library document through any allowed path."""
    if not user or not document:
        return False
    is_admin = (
        getattr(user, 'role', '') == 'admin'
        and document.organization_id == getattr(user, 'organization_id', None)
    )
    if is_admin:
        return True

    dataroom_docs = list(
        DataroomDocument.objects.filter(document=document).select_related('dataroom', 'folder')
    )
    if not dataroom_docs:
        return document.created_by_id == getattr(user, 'id', None)

    is_creator = document.created_by_id == getattr(user, 'id', None)
    if not is_creator and not any(
        has_dataroom_permission(user, item.dataroom, 'documents_tab') for item in dataroom_docs
    ):
        return False
    return any(
        is_dataroom_owner_or_admin(user, item.dataroom) or user_can_see_document(user, item)
        for item in dataroom_docs
    )


def user_can_see_document(user, dataroom_document) -> bool:
    if dataroom_document is None:
        return False
    dataroom = dataroom_document.dataroom
    if is_dataroom_owner(user, dataroom) or _is_admin_for_dataroom(user, dataroom):
        return True
    if not dataroom_document.folder_id:
        return bool(get_collaborator_membership(user, dataroom))
    folder = dataroom_document.folder
    if folder is None:
        folder = DataroomFolder.objects.filter(id=dataroom_document.folder_id).select_related('dataroom').first()
    return user_can_see_folder(user, folder)


def visible_folder_ids_for_user(user, dataroom):
    if is_dataroom_owner(user, dataroom) or _is_admin_for_dataroom(user, dataroom):
        return None
    folder_by_id, allowed_users = _folder_access_maps(dataroom)
    visible = set()
    user_id = getattr(user, 'id', None)
    for folder in folder_by_id.values():
        current = folder
        visited = set()
        allowed = True
        while current and current.id not in visited:
            visited.add(current.id)
            if current.access_restricted and user_id not in allowed_users.get(current.id, set()):
                allowed = False
                break
            current = folder_by_id.get(current.parent_id) if current.parent_id else None
        if allowed:
            visible.add(folder.id)
    return visible


def filter_visible_folders(user, dataroom, folders):
    visible_ids = visible_folder_ids_for_user(user, dataroom)
    if visible_ids is None:
        return list(folders)
    return [folder for folder in folders if folder.id in visible_ids]


def filter_visible_documents(user, dataroom, documents):
    visible_ids = visible_folder_ids_for_user(user, dataroom)
    if visible_ids is None:
        return list(documents)
    return [
        document for document in documents
        if not document.folder_id or document.folder_id in visible_ids
    ]


def assert_can_see_folder(user, folder, detail=None):
    if not user_can_see_folder(user, folder):
        raise PermissionDenied(detail or DENIED_DETAIL)


def clear_folder_access_for_user(dataroom, user_id):
    DataroomFolderAccess.objects.filter(folder__dataroom=dataroom, user_id=user_id).delete()
