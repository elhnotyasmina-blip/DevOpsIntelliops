export interface PasswordRequirement {
  id: string;
  label: string;
  met: boolean;
}

export function getPasswordRequirements(password: string): PasswordRequirement[] {
  const length = Array.from(password).length;

  return [
    { id: 'length', label: '12–72 characters', met: length >= 12 && length <= 72 },
    { id: 'letter', label: 'At least one letter', met: /\p{L}/u.test(password) },
    { id: 'number', label: 'At least one number', met: /\p{N}/u.test(password) },
  ];
}

export function isPasswordValid(password: string): boolean {
  return getPasswordRequirements(password).every((requirement) => requirement.met);
}
