"""Top-level dataroom permission keys and default group maps."""

SCOPE_OFF = 'off'
SCOPE_OWN = 'own'
SCOPE_ANY = 'any'
SCOPE_CHOICES = (SCOPE_OFF, SCOPE_OWN, SCOPE_ANY)

BOOL_PERMISSION_KEYS = (
    'documents_tab',
    'links_tab',
    'qna_tab',
    'settings_tab',
    'create_folder',
    'add_content',
    'upload',
    'print',
    'download',
    'star',
    'reorder',
    'request_signature',
    'create_link',
    'edit_link',
    'delete_link',
    'manage_link_permissions',
    'copy_preview_link',
    'view_link_analytics',
    'start_thread',
    'reply_qna',
    'close_reopen_thread',
    'view_collaborators',
    'leave_dataroom',
    'branding',
    'storage',
    'display_settings',
)

SCOPED_PERMISSION_KEYS = (
    'rename',
    'move',
    'remove',
)

ALL_PERMISSION_KEYS = BOOL_PERMISSION_KEYS + SCOPED_PERMISSION_KEYS

PERMISSION_GROUPS_UI = (
    {
        'id': 'tabs',
        'label': 'Tabs',
        'keys': ('documents_tab', 'links_tab', 'qna_tab', 'settings_tab'),
    },
    {
        'id': 'documents',
        'label': 'Documents',
        'keys': (
            'create_folder',
            'add_content',
            'upload',
            'print',
            'download',
            'rename',
            'move',
            'remove',
            'star',
            'reorder',
            'request_signature',
        ),
    },
    {
        'id': 'links',
        'label': 'Links',
        'keys': (
            'create_link',
            'edit_link',
            'delete_link',
            'manage_link_permissions',
            'copy_preview_link',
            'view_link_analytics',
        ),
    },
    {
        'id': 'qna',
        'label': 'Q&A',
        'keys': ('start_thread', 'reply_qna', 'close_reopen_thread'),
    },
    {
        'id': 'collaborators',
        'label': 'Collaborators',
        'keys': ('view_collaborators', 'leave_dataroom'),
    },
    {
        'id': 'settings',
        'label': 'Settings',
        'keys': ('branding', 'storage', 'display_settings'),
    },
)

PERMISSION_LABELS = {
    'documents_tab': 'Documents tab',
    'links_tab': 'Links tab',
    'qna_tab': 'Q&A tab',
    'settings_tab': 'Settings tab',
    'create_folder': 'Create folder',
    'add_content': 'Add content',
    'upload': 'Upload',
    'print': 'Print',
    'download': 'Download',
    'rename': 'Rename',
    'move': 'Move',
    'remove': 'Remove',
    'star': 'Star',
    'reorder': 'Reorder',
    'request_signature': 'Request signature',
    'create_link': 'Create link',
    'edit_link': 'Edit link',
    'delete_link': 'Delete link',
    'manage_link_permissions': 'Manage link permissions',
    'copy_preview_link': 'Copy and preview link',
    'view_link_analytics': 'View link analytics',
    'start_thread': 'Start thread',
    'reply_qna': 'Reply',
    'close_reopen_thread': 'Close or reopen thread',
    'view_collaborators': 'View collaborators',
    'leave_dataroom': 'Leave dataroom',
    'branding': 'Branding',
    'storage': 'Storage',
    'display_settings': 'Display settings',
}


def _bool_map(**enabled):
    values = {key: False for key in BOOL_PERMISSION_KEYS}
    values.update(enabled)
    return values


VIEWER_PERMISSIONS = {
    **_bool_map(
        documents_tab=True,
        links_tab=True,
        qna_tab=True,
        copy_preview_link=True,
        view_link_analytics=True,
        view_collaborators=True,
        leave_dataroom=True,
    ),
    'rename': SCOPE_OFF,
    'move': SCOPE_OFF,
    'remove': SCOPE_OFF,
}

EDITOR_PERMISSIONS = {
    **VIEWER_PERMISSIONS,
    'create_folder': True,
    'add_content': True,
    'upload': True,
    'print': True,
    'download': True,
    'star': True,
    'reorder': True,
    'request_signature': True,
    'rename': SCOPE_OWN,
    'move': SCOPE_OWN,
    'remove': SCOPE_OWN,
}

MANAGER_PERMISSIONS = {
    **EDITOR_PERMISSIONS,
    'settings_tab': True,
    'branding': True,
    'storage': True,
    'display_settings': True,
    'start_thread': True,
    'reply_qna': True,
    'close_reopen_thread': True,
    'create_link': True,
    'edit_link': True,
    'delete_link': True,
    'manage_link_permissions': True,
    'rename': SCOPE_ANY,
    'move': SCOPE_ANY,
    'remove': SCOPE_ANY,
}

DEFAULT_GROUPS = (
    {
        'slug': 'viewer',
        'name': 'Viewer',
        'description': 'Can open and view the dataroom. Cannot change content.',
        'permissions': VIEWER_PERMISSIONS,
    },
    {
        'slug': 'editor',
        'name': 'Editor',
        'description': 'Can add content and change items they added.',
        'permissions': EDITOR_PERMISSIONS,
    },
    {
        'slug': 'manager',
        'name': 'Manager',
        'description': 'Can manage content, links, Q&A, and selected settings.',
        'permissions': MANAGER_PERMISSIONS,
    },
)


def full_access_permissions():
    values = {key: True for key in BOOL_PERMISSION_KEYS}
    values.update({key: SCOPE_ANY for key in SCOPED_PERMISSION_KEYS})
    return values


def empty_permissions():
    values = {key: False for key in BOOL_PERMISSION_KEYS}
    values.update({key: SCOPE_OFF for key in SCOPED_PERMISSION_KEYS})
    return values


def normalize_permission_map(raw):
    values = empty_permissions()
    if not isinstance(raw, dict):
        return values
    for key in BOOL_PERMISSION_KEYS:
        if key in raw:
            values[key] = bool(raw[key])
    for key in SCOPED_PERMISSION_KEYS:
        scope = raw.get(key, SCOPE_OFF)
        if scope is True:
            scope = SCOPE_ANY
        if scope is False or scope is None:
            scope = SCOPE_OFF
        if scope not in SCOPE_CHOICES:
            scope = SCOPE_OFF
        values[key] = scope
    return values
