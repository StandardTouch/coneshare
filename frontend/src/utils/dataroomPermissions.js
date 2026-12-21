import { isDataroomOwner } from './formatters';

const SCOPED_KEYS = new Set(['rename', 'move', 'remove']);

export const FULL_DATAROOM_PERMISSIONS = {
  documents_tab: true,
  links_tab: true,
  qna_tab: true,
  settings_tab: true,
  create_folder: true,
  add_content: true,
  upload: true,
  print: true,
  download: true,
  star: true,
  reorder: true,
  request_signature: true,
  create_link: true,
  edit_link: true,
  delete_link: true,
  manage_link_permissions: true,
  copy_preview_link: true,
  view_link_analytics: true,
  start_thread: true,
  reply_qna: true,
  close_reopen_thread: true,
  view_collaborators: true,
  leave_dataroom: true,
  branding: true,
  storage: true,
  display_settings: true,
  rename: 'any',
  move: 'any',
  remove: 'any',
};

export const EMPTY_DATAROOM_PERMISSIONS = {
  documents_tab: false,
  links_tab: false,
  qna_tab: false,
  settings_tab: false,
  create_folder: false,
  add_content: false,
  upload: false,
  print: false,
  download: false,
  star: false,
  reorder: false,
  request_signature: false,
  create_link: false,
  edit_link: false,
  delete_link: false,
  manage_link_permissions: false,
  copy_preview_link: false,
  view_link_analytics: false,
  start_thread: false,
  reply_qna: false,
  close_reopen_thread: false,
  view_collaborators: false,
  leave_dataroom: false,
  branding: false,
  storage: false,
  display_settings: false,
  rename: 'off',
  move: 'off',
  remove: 'off',
};

export function getDataroomPermissions(dataroom, user) {
  if (!dataroom || !user) return { ...EMPTY_DATAROOM_PERMISSIONS };
  if (isDataroomOwner(dataroom, user) || user.role === 'admin') {
    return { ...FULL_DATAROOM_PERMISSIONS };
  }
  return {
    ...EMPTY_DATAROOM_PERMISSIONS,
    ...(dataroom.current_user_permissions || {}),
  };
}

export function hasDataroomPermission(permissions, key) {
  const value = permissions?.[key];
  if (SCOPED_KEYS.has(key)) {
    return value === 'own' || value === 'any';
  }
  return Boolean(value);
}

export function getItemOwnerId(item) {
  if (!item) return null;
  if (item.type === 'folder' || item.created_by) {
    return item.created_by?.id || item.created_by || null;
  }
  return item.created_by?.id || item.document?.created_by?.id || item.document?.created_by || null;
}

export function canActOnDataroomItem(permissions, key, item, user) {
  const scope = permissions?.[key] || 'off';
  if (scope === 'any') return true;
  if (scope === 'own') {
    const ownerId = getItemOwnerId(item);
    return Boolean(ownerId && user?.id && String(ownerId) === String(user.id));
  }
  return false;
}

export function formatPermissionValue(value) {
  if (value === 'own') return 'Own';
  if (value === 'any') return 'Any';
  if (value === 'off' || value === false) return 'Off';
  if (value === true) return 'On';
  return String(value ?? 'Off');
}
