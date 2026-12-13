import { describe, expect, it } from 'vitest';

import { getSidebarForRole, type Role } from '../../src/layouts/components/Sidebar/sidebar.config';

function getPaths(role: Role | null | undefined) {
  return getSidebarForRole(role).flatMap((section) => section.items.map((item) => item.path));
}

const IT_ROLES: Role[] = ['BACKEND', 'FRONTEND', 'DEVOPS', 'SECURITY', 'SYSADMIN', 'AI'];

describe('Sidebar RBAC', () => {
  it('exposes administrative pages to ADMIN', () => {
    expect(getPaths('ADMIN')).toEqual([
      '/app/dashboard',
      '/app/incidents',
      '/app/approvals',
      '/app/workflow',
      '/app/runbooks',
      '/app/notifications',
      '/app/integrations',
      '/app/audit',
      '/app/users',
      '/app/settings',
    ]);
  });

  it.each(IT_ROLES)('exposes only authorized menus to %s', (role) => {
    expect(getPaths(role)).toEqual([
      '/app/dashboard',
      '/app/incidents',
      '/app/approvals',
      '/app/workflow',
      '/app/runbooks',
      '/app/notifications',
      '/app/integrations',
      '/app/settings',
    ]);
  });

  it.each([null, undefined])('exposes no menu when role is %s', (role) => {
    expect(getPaths(role)).toEqual([]);
  });

  it('rejects an unknown role', () => {
    expect(getPaths('unknown' as Role)).toEqual([]);
  });

  it('does not return empty sections', () => {
    expect(getSidebarForRole('DEVOPS').every((section) => section.items.length > 0)).toBe(true);
  });
});
