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

export type Role = 'viewer' | 'operator' | 'approver' | 'admin';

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

const ALL: Role[] = ['viewer', 'operator', 'approver', 'admin'];

/**
 * Configuration UNIQUE de la sidebar.
 * Pour ajouter une page : ajouter un item ici avec les rôles autorisés.
 * Aucun autre fichier à toucher.
 */
export const sidebarConfig: SidebarSection[] = [
  {
    title: 'Overview',
    items: [{ label: 'Dashboard', path: '/app/dashboard', icon: LayoutGrid, roles: ALL }],
  },
  {
    title: 'Operations',
    items: [
      { label: 'Incidents', path: '/app/incidents', icon: TriangleAlert, roles: ALL },
      {
        label: 'Approvals',
        path: '/app/approvals',
        icon: ShieldCheck,
        roles: ['approver', 'admin'],
      },
      {
        label: 'Workflow',
        path: '/app/workflow',
        icon: Workflow,
        roles: ['operator', 'approver', 'admin'],
      },
      {
        label: 'Runbooks',
        path: '/app/runbooks',
        icon: BookOpen,
        roles: ['operator', 'approver', 'admin'],
      },
    ],
  },
  {
    title: 'Management',
    items: [
      { label: 'Notifications', path: '/app/notifications', icon: Bell, roles: ALL },
      { label: 'Integrations', path: '/app/integrations', icon: Network, roles: ['admin'] },
      { label: 'Audit log', path: '/app/audit', icon: FileCheck, roles: ['approver', 'admin'] },
      { label: 'Users', path: '/app/users', icon: Users, roles: ['admin'] },
      { label: 'Settings', path: '/app/settings', icon: Settings, roles: ['admin'] },
    ],
  },
];

export function getSidebarForRole(role: Role | null): SidebarSection[] {
  // TODO: appliquer le RBAC réel lorsque le backend
  // fournira les rôles et permissions de l'utilisateur.
  if (role === null) {
    return sidebarConfig;
  }

  return sidebarConfig
    .map((section) => ({
      ...section,
      items: section.items.filter((item) => item.roles.includes(role)),
    }))
    .filter((section) => section.items.length > 0);
}

/** Retrouve le titre de la page à partir de l'URL (utilisé par la Topbar). */
export function getPageTitle(pathname: string): string {
  for (const section of sidebarConfig) {
    const match = section.items.find((item) => pathname.startsWith(item.path));
    if (match) return match.label;
  }
  return 'IntelliOps';
}
