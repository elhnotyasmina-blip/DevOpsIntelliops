import axios from 'axios';

import type { ApiErrorResponse } from '../../auth/types/auth.types';
import type { UserStatus } from '../types/user.types';

export const STATUS_LABEL: Record<UserStatus, string> = {
  ACTIVE: 'Active',
  PENDING: 'Pending',
  INACTIVE: 'Inactive',
};

/** Transforme une erreur axios (422 Laravel, 403, réseau...) en message lisible */
export function getErrorMessage(error: unknown): string {
  if (axios.isAxiosError<ApiErrorResponse>(error)) {
    const errors = error.response?.data?.errors;
    const first = errors ? Object.values(errors)[0]?.[0] : undefined;
    if (first) return first;
    if (error.response?.status === 403) return 'You are not allowed to perform this action.';
    return error.response?.data?.message ?? 'Network error. Please try again.';
  }
  return 'Something went wrong. Please try again.';
}

export function formatDate(iso: string | null | undefined, withTime = false): string {
  if (!iso) return 'Never';
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return '—';
  return withTime ? date.toLocaleString() : date.toLocaleDateString();
}

export function initials(name: string): string {
  return name
    .split(' ')
    .slice(0, 2)
    .map((part) => part[0] ?? '')
    .join('')
    .toUpperCase();
}

export function isInvitationExpired(iso: string | null | undefined): boolean {
  return !!iso && Date.parse(iso) <= Date.now();
}

/** Erreurs de validation Laravel (422) par champ : { email: "Email already in use." } */
export function getFieldErrors(error: unknown): Record<string, string> {
  if (axios.isAxiosError<ApiErrorResponse>(error)) {
    const errors = error.response?.data?.errors;
    if (errors)
      return Object.fromEntries(
        Object.entries(errors).map(([field, messages]) => [field, messages[0]]),
      );
  }
  return {};
}

/**
 * Validation syntaxique simple d'une adresse email,
 * sans expression régulière à backtracking coûteux.
 */
export function isValidEmail(email: string): boolean {
  const value = email.trim();

  if (/\s/.test(value)) return false;

  const atIndex = value.indexOf('@');

  if (atIndex <= 0 || atIndex !== value.lastIndexOf('@')) {
    return false;
  }

  const domain = value.slice(atIndex + 1);
  const dotIndex = domain.lastIndexOf('.');

  return dotIndex > 0 && dotIndex < domain.length - 1;
}
