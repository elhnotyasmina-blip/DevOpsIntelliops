import {
  LayoutGrid,
  TriangleAlert,
  ShieldCheck,
  Workflow,
  BookOpen,
  Bell,
  Network,
  FileCheck,
  Users,
  Settings,
} from 'lucide-react';

import type { LucideIcon } from 'lucide-react';
import type { User } from '../../../modules/auth/types/auth.types';

export type Role = NonNullable<User['role']>;

export type SidebarItem = {
  label: string;
  path: string;
  icon: LucideIcon;
  roles: Role[];
};

export type SidebarSection = {
  title: string;
  items: SidebarItem[];
};

const ALL: Role[] = ['ADMIN', 'BACKEND', 'FRONTEND', 'DEVOPS', 'SECURITY', 'SYSADMIN', 'AI'];

const ADMIN_ONLY: Role[] = ['ADMIN'];

/**
 * Configuration centralisée des accès aux menus.
 * Les autorisations sont alignées sur les Policies Laravel.
 */
export const sidebarConfig: SidebarSection[] = [
  {
    title: 'Overview',
    items: [
      {
        label: 'Dashboard',
        path: '/app/dashboard',
        icon: LayoutGrid,
        roles: ALL,
      },
    ],
  },
  {
    title: 'Operations',
    items: [
      {
        label: 'Incidents',
        path: '/app/incidents',
        icon: TriangleAlert,
        roles: ALL,
      },
      {
        label: 'Approvals',
        path: '/app/approvals',
        icon: ShieldCheck,
        roles: ALL,
      },
      {
        label: 'Workflow',
        path: '/app/workflow',
        icon: Workflow,
        roles: ALL,
      },
      {
        label: 'Runbooks',
        path: '/app/runbooks',
        icon: BookOpen,
        roles: ALL,
      },
    ],
  },
  {
    title: 'Management',
    items: [
      {
        label: 'Notifications',
        path: '/app/notifications',
        icon: Bell,
        roles: ALL,
      },
      {
        label: 'Integrations',
        path: '/app/integrations',
        icon: Network,
        roles: ALL,
      },
      {
        label: 'Audit log',
        path: '/app/audit',
        icon: FileCheck,
        roles: ADMIN_ONLY,
      },
      {
        label: 'Users',
        path: '/app/users',
        icon: Users,
        roles: ADMIN_ONLY,
      },
      {
        label: 'Settings',
        path: '/app/settings',
        icon: Settings,
        roles: ALL,
      },
    ],
  },
];

export function getSidebarForRole(role: Role | null | undefined): SidebarSection[] {
  if (!role) {
    return [];
  }

  return sidebarConfig
    .map((section) => ({
      ...section,
      items: section.items.filter((item) => item.roles.includes(role)),
    }))
    .filter((section) => section.items.length > 0);
}

/** Retrouve le titre de la page à partir de l'URL. */
export function getPageTitle(pathname: string): string {
  for (const section of sidebarConfig) {
    const match = section.items.find((item) => pathname.startsWith(item.path));

    if (match) return match.label;
  }

  return 'IntelliOps';
}
