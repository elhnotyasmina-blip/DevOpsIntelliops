import { render, screen } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { beforeEach, describe, expect, it } from 'vitest';

import type { User } from '../../src/modules/auth/types/auth.types';
import AdminRoute from '../../src/router/AdminRoute';
import { useAuthStore } from '../../src/stores/auth.store';
import { makeAuthUser } from '../fixtures/users';

// Objectif : seuls les administrateurs atteignent /app/users (première couche de contrôle d'accès).
function renderAdminArea() {
  render(
    <MemoryRouter initialEntries={['/app/users']}>
      <Routes>
        <Route element={<AdminRoute />}>
          <Route path="/app/users" element={<p>Users admin page</p>} />
        </Route>
        <Route path="/app/dashboard" element={<p>Dashboard page</p>} />
      </Routes>
    </MemoryRouter>,
  );
}

describe('AdminRoute', () => {
  beforeEach(() => {
    useAuthStore.setState({ user: null, status: 'unauthenticated' });
  });

  it('lets an administrator reach the admin page', () => {
    useAuthStore.setState({ user: makeAuthUser({ role: 'ADMIN' }), status: 'authenticated' });

    renderAdminArea();

    expect(screen.getByText('Users admin page')).toBeInTheDocument();
  });

  it.each<[string, User['role']]>([
    ['a technical role', 'DEVOPS'],
    ['a user without role', null],
    ['a user whose role is missing', undefined],
  ])('redirects %s to the dashboard', (_label, role) => {
    useAuthStore.setState({ user: makeAuthUser({ role }), status: 'authenticated' });

    renderAdminArea();

    expect(screen.getByText('Dashboard page')).toBeInTheDocument();
    expect(screen.queryByText('Users admin page')).not.toBeInTheDocument();
  });

  it('redirects when nobody is signed in', () => {
    renderAdminArea();

    expect(screen.getByText('Dashboard page')).toBeInTheDocument();
  });
});
