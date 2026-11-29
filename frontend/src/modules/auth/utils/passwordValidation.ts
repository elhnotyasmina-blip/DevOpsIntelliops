export interface PasswordRequirement {
  id: string;
  label: string;
  met: boolean;
}

export function getPasswordRequirements(password: string): PasswordRequirement[] {
  const length = Array.from(password).length;

  return [
    {
      id: 'length',
      label: '8–72 characters',
      met: length >= 8 && length <= 72,
    },
    {
      id: 'uppercase',
      label: 'At least one uppercase letter',
      met: /\p{Lu}/u.test(password),
    },
    {
      id: 'lowercase',
      label: 'At least one lowercase letter',
      met: /\p{Ll}/u.test(password),
    },
    {
      id: 'number',
      label: 'At least one number',
      met: /\p{N}/u.test(password),
    },
    {
      id: 'symbol',
      label: 'At least one symbol',
      met: /[\p{Z}\p{S}\p{P}]/u.test(password),
    },
  ];
}

export function isPasswordValid(password: string): boolean {
  return getPasswordRequirements(password).every((requirement) => requirement.met);
}
