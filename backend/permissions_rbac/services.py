"""
Permission evaluation for system, dataroom, and site actions.
"""
from __future__ import annotations

from typing import Any, Dict, Optional, Set, Tuple

from django.core.cache import cache
from django.db.models import Q

from datarooms.models import Dataroom, DataroomCollaborator, DataroomDocument, DataroomFolder
from permissions_rbac.catalogue import (
    ALL_ROLE_GRANT_PERMISSIONS,
    ALL_SYSTEM_PERMISSIONS,
    MODIFY_PERMISSIONS,
    PERM_CREATE_DATAROOM,
    PERM_CREATE_FOLDER,
    PERM_DATAROOM_CREATE,
    PERM_DATAROOM_DELETE,
    PERM_DATAROOM_EDIT,
    PERM_DATAROOM_QNA_TAB,
    PERM_DATAROOM_SETTINGS_TAB,
    PERM_DATAROOM_SHARE,
    PERM_DELETE,
    PERM_DELETE_DATAROOM,
    PERM_DOWNLOAD,
    PERM_EDIT_DATAROOM_SETTINGS,
    PERM_FILE_CREATE_SHARE_LINK,
    PERM_FILE_DOWNLOAD,
    PERM_FILE_PRINT,
    PERM_FILE_DELETE,
    PERM_FILE_RENAME,
    PERM_FILE_VIEW,
    PERM_FOLDER_CREATE,
    PERM_FOLDER_DELETE,
    PERM_FOLDER_RENAME,
    PERM_MANAGE_SHARE_SETTINGS,
    PERM_MOVE,
    PERM_RENAME,
    PERM_REORDER,
    PERM_UPLOAD,
    PERM_UPLOAD_ADD_FROM_CONTENT,
    PERM_UPLOAD_FILES,
    PERM_UPLOAD_FOLDER,
    PERM_UPLOAD_FROM_DRIVE,
    PERM_VIEW,
    ROLE_SLUG_ADMIN,
    ROLE_SLUG_SUPER_ADMIN,
    SCOPE_ANY,
    SCOPE_OWN,
)
from permissions_rbac.models import (
    DataroomRole,
    DataroomRolePermission,
    SiteRolePermission,
    UserRoleAssignment,
)
from permissions_rbac.request_context import rbac_request_state
from permissions_rbac.safety import user_has_full_access

CACHE_TIMEOUT = 3600


def _role_cache_key(organization_id: str, role_id: str) -> str:
    return f'rbac:role_grants:{organization_id}:{role_id}'


def _site_cache_key(organization_id: str, site_role: str) -> str:
    return f'rbac:site_grants:{organization_id}:{site_role}'


def _user_assignments_cache_key(user_id: str) -> str:
    return f'rbac:user_assignments:{user_id}'


def invalidate_user_role_assignments_cache(user_id) -> None:
    if user_id:
        cache.delete(_user_assignments_cache_key(str(user_id)))


def invalidate_organization_rbac_cache(organization_id: str) -> None:
    if not organization_id:
        return
    role_ids = DataroomRole.objects.filter(organization_id=organization_id).values_list('id', flat=True)
    keys = [_site_cache_key(organization_id, 'admin'), _site_cache_key(organization_id, 'member')]
    keys.extend(_role_cache_key(organization_id, str(rid)) for rid in role_ids)
    user_ids = UserRoleAssignment.objects.filter(
        role__organization_id=organization_id
    ).values_list('user_id', flat=True).distinct()
    keys.extend(_user_assignments_cache_key(str(uid)) for uid in user_ids)
    cache.delete_many(keys)


def invalidate_role_cache(role: DataroomRole) -> None:
    cache.delete(_role_cache_key(str(role.organization_id), str(role.id)))


def invalidate_folder_rule_cache(role: DataroomRole) -> None:
    """No-op after folder rule removal; kept for model compatibility."""
    return None


def _load_role_grants(role: DataroomRole) -> Dict[str, str]:
    cache_key = _role_cache_key(str(role.organization_id), str(role.id))
    cached = cache.get(cache_key)
    if cached is not None:
        return cached
    grants = {
        row.permission: (row.scope or SCOPE_ANY)
        for row in DataroomRolePermission.objects.filter(role=role)
    }
    cache.set(cache_key, grants, CACHE_TIMEOUT)
    return grants


def _load_site_grants(organization_id: str, site_role: str) -> Set[str]:
    cache_key = _site_cache_key(organization_id, site_role)
    cached = cache.get(cache_key)
    if cached is not None:
        return set(cached)
    perms = set(
        SiteRolePermission.objects.filter(
            organization_id=organization_id,
            site_role=site_role,
        ).values_list('permission', flat=True)
    )
    cache.set(cache_key, list(perms), CACHE_TIMEOUT)
    return perms


def _load_user_assignment_index(user) -> Dict[str, Any]:
    if user is None or not getattr(user, 'is_authenticated', False):
        return {'org_wide_role_ids': [], 'dataroom_roles': {}, 'org_slugs': set()}
    cache_key = _user_assignments_cache_key(str(user.id))
    cached = cache.get(cache_key)
    if cached is not None:
        return cached
    org_wide_role_ids: list = []
    dataroom_roles: Dict[str, list] = {}
    org_slugs: Set[str] = set()
    for role_id, dataroom_id, slug in UserRoleAssignment.objects.filter(user=user).values_list(
        'role_id', 'dataroom_id', 'role__slug'
    ):
        if dataroom_id is None:
            org_wide_role_ids.append(str(role_id))
            org_slugs.add(slug)
        else:
            dataroom_roles.setdefault(str(dataroom_id), []).append(str(role_id))
    payload = {
        'org_wide_role_ids': org_wide_role_ids,
        'dataroom_roles': dataroom_roles,
        'org_slugs': org_slugs,
    }
    cache.set(cache_key, payload, CACHE_TIMEOUT)
    return payload


def merge_role_grants_dicts(grant_dicts: Tuple[Dict[str, str], ...]) -> Dict[str, str]:
    merged: Dict[str, str] = {}
    for grants in grant_dicts:
        for perm, scope in grants.items():
            effective = scope or SCOPE_ANY
            if perm not in merged:
                merged[perm] = effective
            elif merged[perm] != SCOPE_ANY and effective == SCOPE_ANY:
                merged[perm] = SCOPE_ANY
    return merged


def _all_grants_any_dict() -> Dict[str, str]:
    return {perm: SCOPE_ANY for perm in ALL_ROLE_GRANT_PERMISSIONS}


def super_admin_user_ids_for_organization(organization_id):
    return UserRoleAssignment.objects.filter(
        user__organization_id=organization_id,
        dataroom__isnull=True,
        role__slug=ROLE_SLUG_SUPER_ADMIN,
    ).values_list('user_id', flat=True)


def user_is_super_admin(user) -> bool:
    if user is None or not getattr(user, 'is_authenticated', False):
        return False
    idx = _load_user_assignment_index(user)
    return ROLE_SLUG_SUPER_ADMIN in idx.get('org_slugs', set())


def resolve_organization_role(user) -> Optional[DataroomRole]:
    """Primary org-wide role for display (first assignment, else legacy FK)."""
    if user is None or not getattr(user, 'is_authenticated', False):
        return None
    idx = _load_user_assignment_index(user)
    if idx['org_wide_role_ids']:
        return (
            DataroomRole.objects.filter(id=idx['org_wide_role_ids'][0])
            .only('id', 'organization_id', 'slug', 'name', 'is_system')
            .first()
        )
    org_role = getattr(user, 'organization_role', None)
    if org_role is None and getattr(user, 'organization_role_id', None):
        org_role = (
            DataroomRole.objects.filter(id=user.organization_role_id)
            .only('id', 'organization_id', 'slug', 'name', 'is_system')
            .first()
        )
    return org_role


def _role_ids_to_grants(role_ids: list) -> Dict[str, str]:
    if not role_ids:
        return {}
    roles = DataroomRole.objects.filter(id__in=role_ids)
    return merge_role_grants_dicts(tuple(_load_role_grants(role) for role in roles))


def get_merged_org_wide_grants(user) -> Dict[str, str]:
    if user_is_super_admin(user):
        return _all_grants_any_dict()
    idx = _load_user_assignment_index(user)
    grants = _role_ids_to_grants(idx['org_wide_role_ids'])
    if grants:
        return grants
    legacy = resolve_organization_role(user)
    if legacy:
        return _load_role_grants(legacy)
    return {}


def get_effective_grants_for_dataroom(user, dataroom: Dataroom) -> Dict[str, str]:
    if user is None or not getattr(user, 'is_authenticated', False):
        return {}
    if user_is_super_admin(user):
        return _all_grants_any_dict()
    if getattr(dataroom, 'created_by_id', None) == user.id:
        return _all_grants_any_dict()
    if not DataroomCollaborator.objects.filter(dataroom=dataroom, user=user).exists():
        return {}
    idx = _load_user_assignment_index(user)
    role_ids = list(idx['org_wide_role_ids']) + list(
        idx['dataroom_roles'].get(str(dataroom.id), [])
    )
    if not role_ids:
        collab = (
            DataroomCollaborator.objects.filter(dataroom=dataroom, user=user)
            .only('dataroom_role_id')
            .first()
        )
        if collab and collab.dataroom_role_id:
            role_ids = [str(collab.dataroom_role_id)]
    grants = _role_ids_to_grants(role_ids)
    if not grants:
        legacy = resolve_organization_role(user)
        if legacy:
            grants = _load_role_grants(legacy)
    return grants


def get_collaborator_dataroom_role(user, dataroom: Dataroom) -> Optional[DataroomRole]:
    """Deprecated single-role helper; returns first effective role if any."""
    if user is None or not user.is_authenticated:
        return None
    if dataroom.created_by_id == user.id:
        return None
    if not DataroomCollaborator.objects.filter(dataroom=dataroom, user=user).exists():
        return None
    idx = _load_user_assignment_index(user)
    role_ids = list(idx['org_wide_role_ids']) + list(
        idx['dataroom_roles'].get(str(dataroom.id), [])
    )
    if not role_ids:
        return resolve_organization_role(user)
    return DataroomRole.objects.filter(id=role_ids[0]).first()


def set_org_wide_role_assignments(user, role_ids: list) -> None:
    """Replace organization-wide role assignments for a user."""
    role_ids = [str(r) for r in role_ids if r]
    UserRoleAssignment.objects.filter(user=user, dataroom__isnull=True).delete()
    if role_ids:
        rows = [
            UserRoleAssignment(user=user, role_id=rid, dataroom=None)
            for rid in role_ids
        ]
        UserRoleAssignment.objects.bulk_create(rows)
    user.organization_role_id = role_ids[0] if role_ids else None
    user.save(update_fields=['organization_role_id', 'updated_at'])
    invalidate_user_role_assignments_cache(user.id)
    invalidate_organization_rbac_cache(str(user.organization_id))


def set_dataroom_role_assignments(user, dataroom: Dataroom, role_ids: list) -> None:
    role_ids = [str(r) for r in role_ids if r]
    UserRoleAssignment.objects.filter(user=user, dataroom=dataroom).delete()
    if role_ids:
        UserRoleAssignment.objects.bulk_create(
            [UserRoleAssignment(user=user, role_id=rid, dataroom=dataroom) for rid in role_ids]
        )
    invalidate_user_role_assignments_cache(user.id)
    invalidate_organization_rbac_cache(str(user.organization_id))


def _item_created_by_user(user, dataroom: Dataroom, item_type: str, item) -> bool:
    if item_type == 'folder':
        folder = item
        if folder.created_by_id != user.id:
            return False
        all_folder_ids = _expand_dataroom_folder_ids(dataroom, [folder.id])
        if (
            DataroomFolder.objects.filter(id__in=all_folder_ids, dataroom=dataroom)
            .exclude(created_by_id=user.id)
            .exists()
        ):
            return False
        foreign_doc = DataroomDocument.objects.filter(
            dataroom=dataroom,
            folder_id__in=all_folder_ids,
        ).exclude(document__created_by_id=user.id).exists()
        return not foreign_doc
    if item_type == 'document':
        ddoc = item
        doc = getattr(ddoc, 'document', None)
        return doc is not None and doc.created_by_id == user.id
    return False


def _expand_dataroom_folder_ids(dataroom: Dataroom, dataroom_folder_ids: list) -> set:
    all_folder_ids = set(dataroom_folder_ids or [])
    if not all_folder_ids:
        return all_folder_ids
    folders_to_check = list(
        DataroomFolder.objects.filter(id__in=all_folder_ids, dataroom=dataroom)
    )
    stack = list(folders_to_check)
    while stack:
        folder = stack.pop()
        for child in folder.children.all():
            if child.id not in all_folder_ids:
                all_folder_ids.add(child.id)
                stack.append(child)
    return all_folder_ids


def _effective_scope(stored_scope: str, permission: str) -> str:
    return stored_scope or SCOPE_ANY


def _resolve_action_codename(action: str, item_type: Optional[str] = None) -> str:
    legacy_actions = {
        'view': PERM_FILE_VIEW,
        'download': PERM_FILE_DOWNLOAD,
        'upload': PERM_UPLOAD_FILES,
        'create_folder': PERM_FOLDER_CREATE,
        'delete': PERM_FOLDER_DELETE,
        'rename': PERM_RENAME,
        'move': PERM_MOVE,
        'reorder': PERM_REORDER,
        'create_dataroom': PERM_DATAROOM_CREATE,
        'delete_dataroom': PERM_DATAROOM_DELETE,
        'edit_dataroom_settings': PERM_EDIT_DATAROOM_SETTINGS,
        'manage_share_settings': PERM_MANAGE_SHARE_SETTINGS,
    }
    if action in legacy_actions and action not in (
        PERM_RENAME,
        PERM_MOVE,
        PERM_REORDER,
        PERM_DELETE,
    ):
        return legacy_actions[action]
    if action == PERM_VIEW:
        return PERM_FILE_VIEW
    if action == PERM_DOWNLOAD:
        return PERM_FILE_DOWNLOAD
    if action == PERM_UPLOAD:
        return PERM_UPLOAD_FILES
    if action == PERM_CREATE_FOLDER:
        return PERM_FOLDER_CREATE
    if action == PERM_DELETE_DATAROOM:
        return PERM_DATAROOM_DELETE
    if action == PERM_CREATE_DATAROOM:
        return PERM_DATAROOM_CREATE
    if action == PERM_EDIT_DATAROOM_SETTINGS:
        return PERM_DATAROOM_SETTINGS_TAB
    if action == PERM_MANAGE_SHARE_SETTINGS:
        return PERM_FILE_CREATE_SHARE_LINK
    if action in (PERM_RENAME, PERM_MOVE, PERM_REORDER):
        if item_type == 'folder':
            return PERM_FOLDER_RENAME
        if item_type == 'document':
            return PERM_FILE_RENAME
        return PERM_FOLDER_RENAME
    if action in (PERM_DELETE, 'delete'):
        if item_type == 'document':
            return PERM_FILE_DELETE
        return PERM_FOLDER_DELETE
    return action


def has_system_perm(user, permission: str) -> bool:
    if user is None or not getattr(user, 'is_authenticated', False):
        return False
    if user_has_full_access(user):
        return True
    if permission not in ALL_SYSTEM_PERMISSIONS:
        return False
    grants = get_merged_org_wide_grants(user)
    return permission in grants


def has_site_perm(user, permission: str) -> bool:
    if user is None or not getattr(user, 'is_authenticated', False):
        return False
    if user_has_full_access(user):
        return True
    if permission == PERM_CREATE_DATAROOM or permission == PERM_DATAROOM_CREATE:
        grants = get_merged_org_wide_grants(user)
        return PERM_DATAROOM_CREATE in grants
    site_role = getattr(user, 'role', '') or 'member'
    grants = _load_site_grants(str(user.organization_id), site_role)
    return permission in grants


def has_perm(
    user,
    action: str,
    dataroom: Optional[Dataroom] = None,
    item=None,
    item_type: Optional[str] = None,
) -> bool:
    if user is None or not getattr(user, 'is_authenticated', False):
        return False

    if user_has_full_access(user):
        if action in (PERM_CREATE_DATAROOM, PERM_DATAROOM_CREATE):
            return True
        if dataroom is not None:
            return True
        return has_system_perm(user, action) or action in ALL_SYSTEM_PERMISSIONS

    if action in (PERM_CREATE_DATAROOM, PERM_DATAROOM_CREATE, 'create_dataroom'):
        return has_site_perm(user, PERM_DATAROOM_CREATE)

    if action in ALL_SYSTEM_PERMISSIONS:
        return has_system_perm(user, action)

    if dataroom is None:
        return False

    if getattr(dataroom, 'created_by_id', None) == user.id:
        return True

    if not DataroomCollaborator.objects.filter(dataroom=dataroom, user=user).exists():
        return False

    grants = get_effective_grants_for_dataroom(user, dataroom)
    if not grants:
        return False

    resolved_type = item_type
    if resolved_type is None and item is not None:
        if isinstance(item, DataroomFolder):
            resolved_type = 'folder'
        elif isinstance(item, DataroomDocument):
            resolved_type = 'document'

    codename = _resolve_action_codename(action, resolved_type)
    if codename not in grants:
        return False

    stored_scope = grants[codename]
    scope = _effective_scope(stored_scope, codename)

    if scope == SCOPE_ANY:
        return True
    if scope == SCOPE_OWN:
        if item is None:
            return False
        return _item_created_by_user(user, dataroom, resolved_type or '', item)
    return False


def resolved_folder_for_item(item, item_type: Optional[str] = None):
    if item_type == 'folder' or isinstance(item, DataroomFolder):
        return item
    if item_type == 'document' or isinstance(item, DataroomDocument):
        return getattr(item, 'folder', None)
    return None


def hidden_folder_ids_for_user(user, dataroom: Dataroom) -> Set[str]:
    return set()


def is_folder_hidden_for_role(folder: DataroomFolder, role: DataroomRole) -> bool:
    return False


def is_folder_view_only_for_role(folder: DataroomFolder, role: DataroomRole) -> bool:
    return False


def filter_dataroom_documents_for_user(qs, user, dataroom: Dataroom):
    from datarooms.utils import is_dataroom_owner_or_admin

    if is_dataroom_owner_or_admin(user, dataroom):
        return qs
    if not DataroomCollaborator.objects.filter(dataroom=dataroom, user=user).exists():
        return qs.none()
    grants = get_effective_grants_for_dataroom(user, dataroom)
    if not grants:
        return qs.none()
    if PERM_FILE_VIEW not in grants:
        return qs.none()
    scope = _effective_scope(grants[PERM_FILE_VIEW], PERM_FILE_VIEW)
    hidden = hidden_folder_ids_for_user(user, dataroom)
    if hidden:
        qs = qs.exclude(folder_id__in=hidden)
    if scope == SCOPE_OWN:
        qs = qs.filter(document__created_by=user)
    return qs


def filter_dataroom_folders_for_user(qs, user, dataroom: Dataroom):
    return qs


def assert_dataroom_perm(user, action: str, dataroom: Dataroom, item=None, item_type: Optional[str] = None) -> None:
    from rest_framework.exceptions import PermissionDenied

    from datarooms.collaborator_delete_permissions import COLLABORATOR_MODIFY_DENIED_DETAIL

    if has_perm(user, action, dataroom, item=item, item_type=item_type):
        return
    if action in MODIFY_PERMISSIONS or action in (PERM_DELETE, PERM_RENAME, PERM_MOVE, PERM_REORDER):
        raise PermissionDenied(COLLABORATOR_MODIFY_DENIED_DETAIL)
    raise PermissionDenied('You do not have permission to perform this action.')


def item_permissions_for_user(user, dataroom: Dataroom, item_type: str, item) -> Dict[str, bool]:
    if getattr(dataroom, 'created_by_id', None) == user.id or user_has_full_access(user):
        return {
            'can_view': True,
            'can_download': True,
            'can_print': True,
            'can_modify': True,
            'can_delete': True,
            'can_rename': True,
            'can_move': True,
            'can_reorder': True,
            'can_manage_share_settings': True,
            'can_upload_files': True,
            'can_upload_folder': True,
            'can_upload_add_from_content': True,
            'can_upload_from_drive': True,
            'can_create_folder': True,
            'can_upload': True,
        }
    return {
        'can_view': has_perm(user, PERM_VIEW, dataroom, item, item_type),
        'can_download': has_perm(user, PERM_DOWNLOAD, dataroom, item, item_type),
        'can_print': has_perm(user, PERM_FILE_PRINT, dataroom, item, item_type),
        'can_modify': has_perm(user, PERM_RENAME, dataroom, item, item_type),
        'can_delete': has_perm(user, PERM_DELETE, dataroom, item, item_type),
        'can_rename': has_perm(user, PERM_RENAME, dataroom, item, item_type),
        'can_move': has_perm(user, PERM_MOVE, dataroom, item, item_type),
        'can_reorder': has_perm(user, PERM_REORDER, dataroom, item, item_type),
        'can_manage_share_settings': has_perm(
            user, PERM_MANAGE_SHARE_SETTINGS, dataroom, item, item_type
        ),
        'can_upload_files': has_perm(user, PERM_UPLOAD_FILES, dataroom, item, item_type),
        'can_upload_folder': has_perm(user, PERM_UPLOAD_FOLDER, dataroom, item, item_type),
        'can_upload_add_from_content': has_perm(
            user, PERM_UPLOAD_ADD_FROM_CONTENT, dataroom, item, item_type
        ),
        'can_upload_from_drive': has_perm(
            user, PERM_UPLOAD_FROM_DRIVE, dataroom, item, item_type
        ),
        'can_create_folder': has_perm(user, PERM_FOLDER_CREATE, dataroom, item, item_type),
        'can_upload': has_perm(user, PERM_UPLOAD_FILES, dataroom, item, item_type),
    }


MODIFY_ACTIONS = (
    PERM_RENAME,
    PERM_MOVE,
    PERM_REORDER,
    PERM_DELETE,
    PERM_MANAGE_SHARE_SETTINGS,
)


def assert_user_may_modify_dataroom_content(
    user,
    dataroom: Dataroom,
    dataroom_doc_ids=None,
    dataroom_folder_ids=None,
) -> None:
    dataroom_doc_ids = list(dataroom_doc_ids or [])
    dataroom_folder_ids = list(dataroom_folder_ids or [])
    all_folder_ids = _expand_dataroom_folder_ids(dataroom, dataroom_folder_ids)

    if all_folder_ids:
        for folder in DataroomFolder.objects.filter(id__in=all_folder_ids, dataroom=dataroom):
            assert_dataroom_perm(user, PERM_RENAME, dataroom, folder, 'folder')

    ddocs_qs = DataroomDocument.objects.filter(
        Q(id__in=dataroom_doc_ids)
        | Q(document_id__in=dataroom_doc_ids)
        | Q(folder_id__in=all_folder_ids),
        dataroom=dataroom,
    ).select_related('document')

    for ddoc in ddocs_qs:
        assert_dataroom_perm(user, PERM_RENAME, dataroom, ddoc, 'document')


def assert_user_may_remove_dataroom_content(
    user,
    dataroom: Dataroom,
    dataroom_doc_ids=None,
    dataroom_folder_ids=None,
) -> None:
    dataroom_doc_ids = list(dataroom_doc_ids or [])
    dataroom_folder_ids = list(dataroom_folder_ids or [])
    all_folder_ids = _expand_dataroom_folder_ids(dataroom, dataroom_folder_ids)

    if all_folder_ids:
        for folder in DataroomFolder.objects.filter(id__in=all_folder_ids, dataroom=dataroom):
            assert_dataroom_perm(user, PERM_DELETE, dataroom, folder, 'folder')

    if dataroom_doc_ids:
        ddocs_qs = DataroomDocument.objects.filter(
            Q(id__in=dataroom_doc_ids) | Q(document_id__in=dataroom_doc_ids),
            dataroom=dataroom,
        ).select_related('document')
        for ddoc in ddocs_qs:
            assert_dataroom_perm(user, PERM_DELETE, dataroom, ddoc, 'document')


def assert_user_may_modify_dataroom_document(user, dataroom_document: DataroomDocument) -> None:
    assert_dataroom_perm(user, PERM_RENAME, dataroom_document.dataroom, dataroom_document, 'document')


def assert_user_may_modify_dataroom_folder(user, dataroom_folder: DataroomFolder) -> None:
    assert_dataroom_perm(user, PERM_RENAME, dataroom_folder.dataroom, dataroom_folder, 'folder')


def assert_user_may_reorder_dataroom_items(user, dataroom: Dataroom, ordered_items) -> None:
    folder_ids = [item['id'] for item in ordered_items if item.get('type') == 'folder']
    doc_ids = [item['id'] for item in ordered_items if item.get('type') == 'document']
    assert_user_may_modify_dataroom_content(
        user,
        dataroom,
        dataroom_doc_ids=doc_ids,
        dataroom_folder_ids=folder_ids,
    )


def user_can_modify_dataroom_item(user, dataroom: Dataroom, item_type: str, item) -> bool:
    return has_perm(user, PERM_RENAME, dataroom, item, item_type)


def user_can_delete_dataroom_item(user, dataroom: Dataroom, item_type: str, item) -> bool:
    return has_perm(user, PERM_DELETE, dataroom, item, item_type)


SHARE_DATAROOM_DENIED_DETAIL = 'You do not have permission to share this dataroom.'
DATAROOM_RENAME_DENIED_DETAIL = 'You do not have permission to rename this dataroom.'
DATAROOM_DELETE_DENIED_DETAIL = 'You do not have permission to delete this dataroom.'


def user_may_rename_dataroom(user, dataroom) -> bool:
    """
    Owners may rename their dataroom.
    A collaborator may rename it only when their role grants dataroom_edit with scope any.
    """
    if user is None or not getattr(user, 'is_authenticated', False) or dataroom is None:
        return False
    if getattr(dataroom, 'organization_id', None) != getattr(user, 'organization_id', None):
        return False
    if getattr(dataroom, 'created_by_id', None) == user.id:
        return True
    role = get_collaborator_dataroom_role(user, dataroom)
    if role is None:
        return False
    grants = _load_role_grants(role)
    if PERM_DATAROOM_EDIT not in grants:
        return False
    return _effective_scope(grants[PERM_DATAROOM_EDIT], PERM_DATAROOM_EDIT) == SCOPE_ANY


def assert_user_may_rename_dataroom(user, dataroom) -> None:
    from rest_framework.exceptions import PermissionDenied

    if user_may_rename_dataroom(user, dataroom):
        return
    raise PermissionDenied(DATAROOM_RENAME_DENIED_DETAIL)


def user_may_delete_dataroom(user, dataroom) -> bool:
    """
    Owners may delete their dataroom.
    A collaborator may delete it only when their role grants dataroom_delete with scope any.
    """
    if user is None or not getattr(user, 'is_authenticated', False) or dataroom is None:
        return False
    if getattr(dataroom, 'organization_id', None) != getattr(user, 'organization_id', None):
        return False
    if getattr(dataroom, 'created_by_id', None) == user.id:
        return True
    role = get_collaborator_dataroom_role(user, dataroom)
    if role is None:
        return False
    grants = _load_role_grants(role)
    if PERM_DATAROOM_DELETE not in grants:
        return False
    return _effective_scope(grants[PERM_DATAROOM_DELETE], PERM_DATAROOM_DELETE) == SCOPE_ANY


def assert_user_may_delete_dataroom(user, dataroom) -> None:
    from rest_framework.exceptions import PermissionDenied

    if user_may_delete_dataroom(user, dataroom):
        return
    raise PermissionDenied(DATAROOM_DELETE_DENIED_DETAIL)


def user_has_dataroom_share_grant(user, dataroom: Optional[Dataroom] = None) -> bool:
    """Grant for sharing datarooms (effective in room when dataroom is provided)."""
    if user is None or not getattr(user, 'is_authenticated', False):
        return False
    if dataroom is not None:
        grants = get_effective_grants_for_dataroom(user, dataroom)
    else:
        grants = get_merged_org_wide_grants(user)
    return PERM_DATAROOM_SHARE in grants


def user_may_share_dataroom(user, dataroom) -> bool:
    """
    Dataroom owners and super admins may share their rooms.
    Collaborators need ``dataroom_share`` in effective grants for that room.
    """
    if user is None or not getattr(user, 'is_authenticated', False) or dataroom is None:
        return False
    if getattr(dataroom, 'organization_id', None) != getattr(user, 'organization_id', None):
        return False
    if getattr(dataroom, 'created_by_id', None) == user.id:
        return True
    if user_is_super_admin(user):
        return True
    org_grants = get_merged_org_wide_grants(user)
    if PERM_DATAROOM_SHARE in org_grants:
        return True
    if not user_has_dataroom_share_grant(user, dataroom):
        return False
    return DataroomCollaborator.objects.filter(dataroom=dataroom, user=user).exists()


def user_may_mutate_dataroom_share_link(user, share_link) -> bool:
    """Update or delete a dataroom share link: owner, super admin, or the link's creator."""
    dataroom = getattr(share_link, 'dataroom', None)
    if dataroom is None or not user_may_share_dataroom(user, dataroom):
        return False
    if dataroom.created_by_id == user.id:
        return True
    if user_is_super_admin(user) and dataroom.organization_id == user.organization_id:
        return True
    return (
        share_link.created_by_id == user.id
        and DataroomCollaborator.objects.filter(dataroom=dataroom, user=user).exists()
    )


def assert_user_may_share_dataroom(user, dataroom) -> None:
    from rest_framework.exceptions import PermissionDenied

    if user_may_share_dataroom(user, dataroom):
        return
    raise PermissionDenied(SHARE_DATAROOM_DENIED_DETAIL)


def assert_user_may_create_dataroom(user) -> None:
    from rest_framework.exceptions import PermissionDenied

    from datarooms.dataroom_create_policy import DATAROOM_CREATE_DENIED_DETAIL

    if has_site_perm(user, PERM_DATAROOM_CREATE):
        return
    raise PermissionDenied(DATAROOM_CREATE_DENIED_DETAIL)


def collaborator_viewable_document_ids(user) -> Set[str]:
    """Document IDs a collaborator may open via dataroom file_view (incl. own/any scope)."""
    from datarooms.views import get_dataroom_queryset_for_user

    doc_ids: Set[str] = set()
    rooms = (
        get_dataroom_queryset_for_user(user)
        .filter(collaborators__user=user)
        .distinct()
    )
    for room in rooms:
        dd_qs = DataroomDocument.objects.filter(dataroom=room)
        dd_qs = filter_dataroom_documents_for_user(dd_qs, user, room)
        doc_ids.update(str(doc_id) for doc_id in dd_qs.values_list('document_id', flat=True))
    return doc_ids


def user_can_view_document_via_dataroom(user, document_id: str) -> bool:
    if user is None or not getattr(user, 'is_authenticated', False):
        return False
    viewable = collaborator_viewable_document_ids(user)
    if str(document_id) in viewable:
        return True
    return DataroomDocument.objects.filter(
        document_id=document_id,
        dataroom__created_by_id=user.id,
        dataroom__organization_id=user.organization_id,
    ).exists()


def user_dataroom_capabilities(user, dataroom: Dataroom) -> Dict[str, bool]:
    owner = getattr(dataroom, 'created_by_id', None) == getattr(user, 'id', None)
    full = owner or user_has_full_access(user)
    can_upload_files = full or has_perm(user, PERM_UPLOAD_FILES, dataroom)
    can_upload_folder = full or has_perm(user, PERM_UPLOAD_FOLDER, dataroom)
    return {
        'can_upload_files': can_upload_files,
        'can_upload_folder': can_upload_folder,
        'can_upload_add_from_content': full or has_perm(
            user, PERM_UPLOAD_ADD_FROM_CONTENT, dataroom
        ),
        'can_upload_from_drive': full or has_perm(user, PERM_UPLOAD_FROM_DRIVE, dataroom),
        'can_create_folder': full or has_perm(user, PERM_FOLDER_CREATE, dataroom),
        'can_upload': can_upload_files or can_upload_folder,
        'can_edit_dataroom_settings': full or has_perm(user, PERM_EDIT_DATAROOM_SETTINGS, dataroom),
        'can_delete_dataroom': full or has_perm(user, PERM_DELETE_DATAROOM, dataroom),
        'can_edit_dataroom': full or has_perm(user, PERM_DATAROOM_EDIT, dataroom),
        'can_see_qna_tab': full or has_perm(user, PERM_DATAROOM_QNA_TAB, dataroom),
        'can_see_settings_tab': full or has_perm(user, PERM_DATAROOM_SETTINGS_TAB, dataroom),
    }
