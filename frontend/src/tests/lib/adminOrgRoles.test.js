import { describe, expect, it } from 'vitest';
import {
  buildRolePayload,
  displayRoleName,
  orgRoleIdsFromUser,
  roleSelectionFromUser,
} from '../../lib/adminOrgRoles';

describe('adminOrgRoles', () => {
  const t = (key) => key;

  it('maps organization role ids from legacy and multi-role fields', () => {
    expect(roleSelectionFromUser({ role: 'admin' })).toBe('');
    expect(orgRoleIdsFromUser({ role: 'admin' })).toEqual([]);
    expect(roleSelectionFromUser({ role: 'member', organization_role: { id: 'r1' } })).toBe('r1');
    expect(orgRoleIdsFromUser({ organization_roles: [{ id: 'r1' }, { id: 'r2' }] })).toEqual([
      'r1',
      'r2',
    ]);
  });

  it('builds organization role payload', () => {
    expect(buildRolePayload(['r1', 'r2'])).toEqual({
      role: 'member',
      organization_role_ids: ['r1', 'r2'],
      organization_role_id: 'r1',
      role_label_id: null,
    });
    expect(buildRolePayload('r1')).toEqual({
      role: 'member',
      organization_role_ids: ['r1'],
      organization_role_id: 'r1',
      role_label_id: null,
    });
    expect(buildRolePayload([])).toEqual({
      role: 'member',
      organization_role_ids: [],
      organization_role_id: null,
      role_label_id: null,
    });
  });

  it('displays organization role names', () => {
    expect(displayRoleName({ role: 'member', organization_role: { name: 'Viewer' } }, t)).toBe(
      'Viewer'
    );
    expect(
      displayRoleName({ organization_roles: [{ name: 'Admin' }, { name: 'Manager' }] }, t)
    ).toBe('Admin, Manager');
    expect(displayRoleName({ role: 'admin' }, t)).toBe('admin.roleMember');
  });
});