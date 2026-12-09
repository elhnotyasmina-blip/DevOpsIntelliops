import type { UserStatus } from '../types/user.types';
import { STATUS_LABEL, initials } from '../utils/users.utils';

export function Avatar({ name }: { name: string }) {
  return <div className="users-avatar">{initials(name)}</div>;
}

export function StatusPill({ status }: { status: UserStatus }) {
  return (
    <span className={`users-pill users-pill--${status.toLowerCase()}`}>{STATUS_LABEL[status]}</span>
  );
}
