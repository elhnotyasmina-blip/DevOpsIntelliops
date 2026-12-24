import { describe, expect, it } from 'vitest';
import { getPasswordRequirements, isPasswordValid } from './passwordValidation';

describe('password validation', () => {
  it.each([
    'abcdefghijk1',
    'ABCDEFGHIJK1',
    'abcdefghij1!',
    'a'.repeat(71) + '1',
    'é'.repeat(11) + '1',
    'a'.repeat(11) + '١',
    'a'.repeat(11) + '²',
  ])('accepts a password satisfying the Laravel composition rules: %s', (password) => {
    expect(isPasswordValid(password)).toBe(true);
  });

  it.each([
    '',
    'Abcdef1!',
    'abcdefghij1',
    'a'.repeat(72) + '1',
    'abcdefghijkl',
    '123456789012',
    '!'.repeat(11) + '1',
  ])('rejects a password violating the policy: %s', (password) => {
    expect(isPasswordValid(password)).toBe(false);
  });

  it('exposes the three requirements and their individual states', () => {
    expect(getPasswordRequirements('abcdefghijkl')).toEqual([
      { id: 'length', label: '12–72 characters', met: true },
      { id: 'letter', label: 'At least one letter', met: true },
      { id: 'number', label: 'At least one number', met: false },
    ]);
  });
});
