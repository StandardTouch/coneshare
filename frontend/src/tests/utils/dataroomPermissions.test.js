import { describe, expect, it } from 'vitest';
import {
  canActOnDataroomItem,
  getDataroomPermissions,
  hasDataroomPermission,
} from '../../utils/dataroomPermissions';

describe('dataroomPermissions', () => {
  const owner = { id: 'u1', role: 'member' };
  const collaborator = { id: 'u2', role: 'member' };

  it('gives owners full access', () => {
    const permissions = getDataroomPermissions({ created_by: 'u1' }, owner);
    expect(hasDataroomPermission(permissions, 'upload')).toBe(true);
    expect(hasDataroomPermission(permissions, 'print')).toBe(true);
    expect(hasDataroomPermission(permissions, 'download')).toBe(true);
    expect(permissions.rename).toBe('any');
  });

  it('uses collaborator group permissions', () => {
    const permissions = getDataroomPermissions({
      created_by: 'u1',
      current_user_role: 'collaborator',
      current_user_permissions: { upload: false, rename: 'own' },
    }, collaborator);
    expect(hasDataroomPermission(permissions, 'upload')).toBe(false);
    expect(hasDataroomPermission(permissions, 'print')).toBe(false);
    expect(hasDataroomPermission(permissions, 'download')).toBe(false);
    expect(hasDataroomPermission(permissions, 'rename')).toBe(true);
    expect(canActOnDataroomItem(permissions, 'rename', { created_by: { id: 'u2' } }, collaborator)).toBe(true);
    expect(canActOnDataroomItem(permissions, 'rename', { created_by: { id: 'u1' } }, collaborator)).toBe(false);
  });
});
