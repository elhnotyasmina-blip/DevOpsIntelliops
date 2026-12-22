import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';

import UserForm from '../../../src/modules/users/components/UserForm';
import { userService } from '../../../src/modules/users/services/userService';
import { makeUser } from '../../fixtures/users';

vi.mock('../../../src/modules/users/services/userService', () => ({
  userService: {
    create: vi.fn(),
    update: vi.fn(),
  },
}));

function renderInviteForm() {
  const onClose = vi.fn();
  const onSaved = vi.fn();

  render(<UserForm mode="invite" onClose={onClose} onSaved={onSaved} />);

  return { onClose, onSaved };
}

describe('UserForm', () => {
  it('renders the invitation form', () => {
    renderInviteForm();

    expect(screen.getByRole('dialog', { name: 'Invite a new user' })).toBeInTheDocument();

    expect(screen.getByLabelText('Full name')).toBeInTheDocument();
    expect(screen.getByLabelText('Email address')).toBeInTheDocument();
    expect(screen.getByLabelText('Role')).toBeInTheDocument();

    expect(screen.getByRole('button', { name: 'Send invitation' })).toBeInTheDocument();
  });

  it('rejects an empty invitation form without calling the API', async () => {
    const user = userEvent.setup();
    renderInviteForm();

    await user.click(screen.getByRole('button', { name: 'Send invitation' }));

    expect(screen.getByText('Full name is required.')).toBeInTheDocument();
    expect(screen.getByText('Enter a valid email address.')).toBeInTheDocument();
    expect(screen.getByText('Select a role.')).toBeInTheDocument();

    expect(userService.create).not.toHaveBeenCalled();
    expect(userService.update).not.toHaveBeenCalled();
  });

  it.each(['userexample.com', 'user@@example.com', 'user@example', 'user@.com', 'user@example.'])(
    'rejects invalid email: %s',
    async (email) => {
      const user = userEvent.setup();
      renderInviteForm();

      await user.type(screen.getByLabelText('Full name'), 'Test User');
      await user.type(screen.getByLabelText('Email address'), email);
      await user.selectOptions(screen.getByLabelText('Role'), 'DEVOPS');

      await user.click(screen.getByRole('button', { name: 'Send invitation' }));

      expect(screen.getByText('Enter a valid email address.')).toBeInTheDocument();

      expect(screen.getByLabelText('Email address')).toHaveAttribute('aria-invalid', 'true');

      expect(userService.create).not.toHaveBeenCalled();
    },
  );

  it('submits valid invitation data and calls onSaved', async () => {
    const user = userEvent.setup();
    const { onSaved } = renderInviteForm();

    const createdUser = makeUser({
      name: 'Test User',
      email: 'test@example.com',
      role: 'DEVOPS',
    });

    vi.mocked(userService.create).mockResolvedValueOnce({
      user: createdUser,
      message: 'Invitation sent.',
    });

    await user.type(screen.getByLabelText('Full name'), '  Test User  ');
    await user.type(screen.getByLabelText('Email address'), 'test@example.com');
    await user.selectOptions(screen.getByLabelText('Role'), 'DEVOPS');

    await user.click(screen.getByRole('button', { name: 'Send invitation' }));

    await waitFor(() => {
      expect(userService.create).toHaveBeenCalledTimes(1);

      expect(userService.create).toHaveBeenCalledWith({
        name: 'Test User',
        email: 'test@example.com',
        role: 'DEVOPS',
      });

      expect(onSaved).toHaveBeenCalledWith(createdUser, 'Invitation sent.');
    });

    expect(userService.update).not.toHaveBeenCalled();
  });

  it('pre-fills the existing user in edit mode', () => {
    const existingUser = makeUser();

    render(<UserForm mode="edit" user={existingUser} onClose={vi.fn()} onSaved={vi.fn()} />);

    expect(screen.getByRole('dialog', { name: 'Edit user' })).toBeInTheDocument();

    expect(screen.getByLabelText('Full name')).toHaveValue(existingUser.name);
    expect(screen.getByLabelText('Email address')).toHaveValue(existingUser.email);
    expect(screen.getByLabelText('Role')).toHaveValue(existingUser.role);

    expect(screen.getByRole('button', { name: 'Save changes' })).toBeInTheDocument();
  });

  it('updates an existing user with valid data', async () => {
    const user = userEvent.setup();
    const existingUser = makeUser();
    const onSaved = vi.fn();

    const updatedUser = {
      ...existingUser,
      name: 'Updated User',
    };

    vi.mocked(userService.update).mockResolvedValueOnce({
      user: updatedUser,
      message: 'User updated.',
    });

    render(<UserForm mode="edit" user={existingUser} onClose={vi.fn()} onSaved={onSaved} />);

    await user.clear(screen.getByLabelText('Full name'));
    await user.type(screen.getByLabelText('Full name'), 'Updated User');

    await user.click(screen.getByRole('button', { name: 'Save changes' }));

    await waitFor(() => {
      expect(userService.update).toHaveBeenCalledTimes(1);

      expect(userService.update).toHaveBeenCalledWith(existingUser.id, {
        name: 'Updated User',
        email: existingUser.email,
        role: existingUser.role,
      });

      expect(onSaved).toHaveBeenCalledWith(updatedUser, 'User updated.');
    });

    expect(userService.create).not.toHaveBeenCalled();
  });

  it('disables role changes for a protected administrator', () => {
    render(
      <UserForm
        mode="edit"
        user={makeUser({ role: 'ADMIN', is_protected: true })}
        onClose={vi.fn()}
        onSaved={vi.fn()}
      />,
    );

    expect(screen.getByLabelText('Role')).toBeDisabled();

    expect(
      screen.getByText('Protected administrator: role cannot be changed.'),
    ).toBeInTheDocument();
  });

  it('closes the form without submitting when Cancel is clicked', async () => {
    const user = userEvent.setup();
    const { onClose } = renderInviteForm();

    await user.click(screen.getByRole('button', { name: 'Cancel' }));

    expect(onClose).toHaveBeenCalledTimes(1);
    expect(userService.create).not.toHaveBeenCalled();
    expect(userService.update).not.toHaveBeenCalled();
  });
});
