import { useState } from 'react';
import type { FormEvent } from 'react';

import Button from '../../../components/ui/Button';
import Input from '../../../components/ui/Input';
import { userService } from '../services/userService';
import { ROLES } from '../types/user.types';
import type { ManagedUser, Role } from '../types/user.types';
import { getErrorMessage, getFieldErrors } from '../utils/users.utils';
import { Modal } from './Modal';

interface UserFormProps {
  mode: 'invite' | 'edit';
  user?: ManagedUser;
  onClose: () => void;
  onSaved: (user: ManagedUser, message: string) => void;
}

type FieldErrors = Partial<Record<'name' | 'email' | 'role', string>>;

const EMAIL_REGEX = /^\S+@[^\s@]+\.[^\s@]+$/;

function UserForm({ mode, user, onClose, onSaved }: UserFormProps) {
  const isInvite = mode === 'invite';
  const [name, setName] = useState(user?.name ?? '');
  const [email, setEmail] = useState(user?.email ?? '');
  const [role, setRole] = useState<Role | ''>(user?.role ?? '');
  const [fieldErrors, setFieldErrors] = useState<FieldErrors>({});
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  const roleLocked = !isInvite && !!user?.is_protected;

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    setError('');

    // Validation côté client (le backend revalide de toute façon)
    const errors: FieldErrors = {};
    if (!name.trim()) errors.name = 'Full name is required.';
    if (!EMAIL_REGEX.test(email.trim())) errors.email = 'Enter a valid email address.';
    if (isInvite && !role) errors.role = 'Select a role.';
    setFieldErrors(errors);
    if (Object.keys(errors).length > 0) return;

    setBusy(true);
    try {
      const payload = { name: name.trim(), email: email.trim(), ...(role ? { role } : {}) };
      const result = isInvite
        ? await userService.create(payload)
        : await userService.update(user!.id, payload);
      onSaved(result.user, result.message);
    } catch (err) {
      // 422 Laravel : { errors: { email: ["..."] } } => affiché sous le champ concerné
      const serverErrors = getFieldErrors(err);
      setFieldErrors(serverErrors);
      if (!serverErrors.name && !serverErrors.email && !serverErrors.role)
        setError(getErrorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Modal
      title={isInvite ? 'Invite a new user' : 'Edit user'}
      onClose={onClose}
      footer={
        <>
          <Button variant="ghost" onClick={onClose} disabled={busy}>
            Cancel
          </Button>
          <Button type="submit" form="user-form" isLoading={busy}>
            {isInvite ? 'Send invitation' : 'Save changes'}
          </Button>
        </>
      }
    >
      <form id="user-form" className="users-form" onSubmit={handleSubmit} noValidate>
        <p className="users-muted">
          {isInvite
            ? 'An invitation email will be sent to the user.'
            : 'Update account information.'}
        </p>

        <Input
          label="Full name"
          value={name}
          onChange={(e) => setName(e.target.value)}
          error={fieldErrors.name}
          disabled={busy}
        />
        <Input
          label="Email address"
          type="email"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          error={fieldErrors.email}
          disabled={busy}
        />

        {/* Pas de composant Select dans components/ui : on réutilise les classes de Input.css */}
        <div className="ui-input-group">
          <label htmlFor="user-role" className="ui-input-label">
            Role
          </label>
          <div className={`ui-input-wrapper ${fieldErrors.role ? 'has-error' : ''}`}>
            <select
              id="user-role"
              className="ui-input"
              value={role}
              disabled={roleLocked || busy}
              onChange={(e) => setRole(e.target.value as Role | '')}
            >
              <option value="">{isInvite ? 'Select a role' : 'No role'}</option>
              {ROLES.map((r) => (
                <option key={r} value={r}>
                  {r}
                </option>
              ))}
            </select>
          </div>
          {fieldErrors.role && (
            <span className="ui-input-error" role="alert">
              {fieldErrors.role}
            </span>
          )}
          <span className="users-muted">
            {roleLocked
              ? 'Protected administrator: role cannot be changed.'
              : 'Role changes update permissions immediately.'}
          </span>
        </div>

        {error && <p className="users-error">{error}</p>}
      </form>
    </Modal>
  );
}

export default UserForm;
