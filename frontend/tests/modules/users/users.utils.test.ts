import { describe, expect, it } from 'vitest';

import {
  formatDate,
  getErrorMessage,
  getFieldErrors,
  isInvitationExpired,
  isValidEmail,
} from '../../../src/modules/users/utils/users.utils';
import { makeAxiosError } from '../../helpers/axios';

// Objectif : l'administrateur voit TOUJOURS un message juste, jamais « undefined » ni une erreur technique.
describe('getErrorMessage', () => {
  it('shows the first validation message sent by the backend (422)', () => {
    const error = makeAxiosError(422, {
      message: 'The given data was invalid.',
      errors: { email: ['Email already in use.', 'Another message'] },
    });

    expect(getErrorMessage(error)).toBe('Email already in use.');
  });

  it('explains that the admin is not allowed to do this (403)', () => {
    expect(getErrorMessage(makeAxiosError(403, { message: 'Forbidden' }))).toBe(
      'You are not allowed to perform this action.',
    );
  });

  it('falls back to the backend message for other errors', () => {
    expect(getErrorMessage(makeAxiosError(500, { message: 'Server exploded' }))).toBe(
      'Server exploded',
    );
  });

  it('gives a generic message for anything that is not an HTTP error', () => {
    expect(getErrorMessage(new Error('boom'))).toBe('Something went wrong. Please try again.');
  });
});

describe('getFieldErrors', () => {
  it('keeps one message per field so it can be shown under the right input', () => {
    const error = makeAxiosError(422, {
      errors: { email: ['Taken'], name: ['Required', 'Too short'] },
    });

    expect(getFieldErrors(error)).toEqual({ email: 'Taken', name: 'Required' });
  });

  it('returns nothing when the error has no field details', () => {
    expect(getFieldErrors(makeAxiosError(500, { message: 'x' }))).toEqual({});
    expect(getFieldErrors(new Error('x'))).toEqual({});
  });
});

describe('isInvitationExpired', () => {
  const hour = 60 * 60 * 1000;

  it('is true once the expiry date has passed', () => {
    expect(isInvitationExpired(new Date(Date.now() - hour).toISOString())).toBe(true);
  });

  it('is false while the invitation is still valid', () => {
    expect(isInvitationExpired(new Date(Date.now() + hour).toISOString())).toBe(false);
  });

  it('is false when the backend sends no expiry date', () => {
    expect(isInvitationExpired(null)).toBe(false);
    expect(isInvitationExpired(undefined)).toBe(false);
  });
});

describe('formatDate', () => {
  it('shows "Never" for a missing date (e.g. a user who never logged in)', () => {
    expect(formatDate(null)).toBe('Never');
    expect(formatDate(undefined)).toBe('Never');
  });

  it('shows a dash for an unreadable date instead of "Invalid Date"', () => {
    expect(formatDate('not a date')).toBe('—');
  });
});

describe('isValidEmail', () => {
  it.each([
    'admin@intelliops.local',
    'user@example.com',
    'user+test@example.com',
    'user@mail.example.com',
    'USER@EXAMPLE.COM',
    ' user@example.com ',
  ])('accepts valid email: %s', (email) => {
    expect(isValidEmail(email)).toBe(true);
  });

  it.each([
    '',
    '   ',
    'userexample.com',
    '@example.com',
    'user@',
    'user@example',
    'user@@example.com',
    'user@domain@example.com',
    'user@.com',
    'user@example.',
    'user name@example.com',
    'user@exam ple.com',
    'user\tname@example.com',
    'user\nname@example.com',
  ])('rejects invalid email: %j', (email) => {
    expect(isValidEmail(email)).toBe(false);
  });

  // Régression : entrées longues et malformées,
  // susceptibles de provoquer un backtracking coûteux.
  describe('long malformed inputs', () => {
    it('rejects a long input without an at sign', () => {
      expect(isValidEmail('a'.repeat(100_000))).toBe(false);
    });

    it('rejects a long domain without a dot', () => {
      expect(isValidEmail(`user@${'a'.repeat(100_000)}`)).toBe(false);
    });

    it('rejects a long input with multiple at signs', () => {
      expect(isValidEmail(`${'a@'.repeat(50_000)}example.com`)).toBe(false);
    });

    it('rejects a long domain ending with a dot', () => {
      expect(isValidEmail(`user@${'a'.repeat(100_000)}.`)).toBe(false);
    });
  });
});
