
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, useNavigate } from 'react-router-dom';
import axios from 'axios';

import LoginForm from '../LoginForm';
import { useAuth } from '../../../../hooks/useAuth';

vi.mock('../../../../hooks/useAuth', () => ({
  useAuth: vi.fn(),
}));

vi.mock('react-router-dom', async (importOriginal) => {
  const actual = await importOriginal<typeof import('react-router-dom')>();

  return {
    ...actual,
    useNavigate: vi.fn(),
  };
});

vi.mock('axios', async (importOriginal) => {
  const actual = await importOriginal<typeof import('axios')>();

  return {
    ...actual,
    default: {
      ...actual.default,
      isAxiosError: vi.fn(),
    },
  };
});

const mockedLogin = vi.fn();
const mockedNavigate = vi.fn();

describe('LoginForm', () => {
  beforeEach(() => {
    vi.clearAllMocks();

    vi.mocked(useAuth).mockReturnValue({
        user: null,
        isAuthenticated: false,
        login: mockedLogin,
        logout: vi.fn(),
    });

    vi.mocked(useNavigate).mockReturnValue(mockedNavigate);
    vi.mocked(axios.isAxiosError).mockReturnValue(false);
  });

  const renderLogin = () =>
    render(
      <MemoryRouter>
        <LoginForm />
      </MemoryRouter>,
    );

  // Test 1: Affichage du formulaire
  it('should display the login form fields', () => {
    renderLogin();

    expect(screen.getByLabelText(/email address/i)).toBeInTheDocument();
    expect(screen.getByLabelText(/password/i)).toBeInTheDocument();
    expect(
      screen.getByRole('button', { name: /sign in/i }),
    ).toBeInTheDocument();
  });

  // Test 2: Champs obligatoires
  it('should require email and password', () => {
    renderLogin();

    expect(screen.getByLabelText(/email address/i)).toBeRequired();
    expect(screen.getByLabelText(/password/i)).toBeRequired();
  });

  // Test 3: Connexion réussie
  it('should login successfully and redirect to dashboard', async () => {
    const user = userEvent.setup();
    mockedLogin.mockResolvedValueOnce(undefined);

    renderLogin();

    await user.type(
      screen.getByLabelText(/email address/i),
      'test@example.com',
    );

    await user.type(
      screen.getByLabelText(/password/i),
      'Password123!',
    );

    await user.click(
      screen.getByRole('button', { name: /sign in/i }),
    );

    await waitFor(() => {
      expect(mockedLogin).toHaveBeenCalledWith({
        email: 'test@example.com',
        password: 'Password123!',
      });

      expect(mockedNavigate).toHaveBeenCalledWith(
        '/app/dashboard',
        { replace: true },
      );
    });
  });

  // Test 4: Identifiants incorrects (401)
  it('should display an error when credentials are invalid', async () => {
    const user = userEvent.setup();

    mockedLogin.mockRejectedValueOnce({
      response: { status: 401 },
    });

    vi.mocked(axios.isAxiosError).mockReturnValue(true);

    renderLogin();

    await user.type(
      screen.getByLabelText(/email address/i),
      'wrong@example.com',
    );

    await user.type(
      screen.getByLabelText(/password/i),
      'wrongpassword',
    );

    await user.click(
      screen.getByRole('button', { name: /sign in/i }),
    );

    expect(
      await screen.findByText('Invalid email or password.'),
    ).toBeInTheDocument();

    expect(mockedNavigate).not.toHaveBeenCalled();
  });

  // Test 5: Données invalides (422)
  it('should display a validation error for status 422', async () => {
    const user = userEvent.setup();

    mockedLogin.mockRejectedValueOnce({
      response: { status: 422 },
    });

    vi.mocked(axios.isAxiosError).mockReturnValue(true);

    renderLogin();

    await user.type(
      screen.getByLabelText(/email address/i),
      'test@example.com',
    );

    await user.type(
      screen.getByLabelText(/password/i),
      'password',
    );

    await user.click(
      screen.getByRole('button', { name: /sign in/i }),
    );

    expect(
      await screen.findByText(
        'Please check your email and password.',
      ),
    ).toBeInTheDocument();
  });

  // Test 6: Erreur de session (403)
  it('should display a session error for status 403', async () => {
    const user = userEvent.setup();

    mockedLogin.mockRejectedValueOnce({
      response: { status: 403 },
    });

    vi.mocked(axios.isAxiosError).mockReturnValue(true);

    renderLogin();

    await user.type(
      screen.getByLabelText(/email address/i),
      'test@example.com',
    );

    await user.type(
      screen.getByLabelText(/password/i),
      'password',
    );

    await user.click(
      screen.getByRole('button', { name: /sign in/i }),
    );

    expect(
      await screen.findByText(
        'Session initialization failed. Please try again.',
      ),
    ).toBeInTheDocument();
  });

  // Test 7: Erreur de session (419)
  it('should display a session error for status 419', async () => {
    const user = userEvent.setup();

    mockedLogin.mockRejectedValueOnce({
      response: { status: 419 },
    });

    vi.mocked(axios.isAxiosError).mockReturnValue(true);

    renderLogin();

    await user.type(
      screen.getByLabelText(/email address/i),
      'test@example.com',
    );

    await user.type(
      screen.getByLabelText(/password/i),
      'password',
    );

    await user.click(
      screen.getByRole('button', { name: /sign in/i }),
    );

    expect(
      await screen.findByText(
        'Session initialization failed. Please try again.',
      ),
    ).toBeInTheDocument();
  });

  // Test 8: Trop de tentatives (429)
  it('should display a rate limit error for status 429', async () => {
    const user = userEvent.setup();

    mockedLogin.mockRejectedValueOnce({
      response: { status: 429 },
    });

    vi.mocked(axios.isAxiosError).mockReturnValue(true);

    renderLogin();

    await user.type(
      screen.getByLabelText(/email address/i),
      'test@example.com',
    );

    await user.type(
      screen.getByLabelText(/password/i),
      'password',
    );

    await user.click(
      screen.getByRole('button', { name: /sign in/i }),
    );

    expect(
      await screen.findByText(
        'Too many attempts. Please try again later.',
      ),
    ).toBeInTheDocument();
  });

  // Test 9: Erreur serveur
  it('should display a generic error for other HTTP statuses', async () => {
    const user = userEvent.setup();

    mockedLogin.mockRejectedValueOnce({
      response: { status: 500 },
    });

    vi.mocked(axios.isAxiosError).mockReturnValue(true);

    renderLogin();

    await user.type(
      screen.getByLabelText(/email address/i),
      'test@example.com',
    );

    await user.type(
      screen.getByLabelText(/password/i),
      'password',
    );

    await user.click(
      screen.getByRole('button', { name: /sign in/i }),
    );

    expect(
      await screen.findByText(
        'Unable to sign in. Please try again.',
      ),
    ).toBeInTheDocument();
  });

  // Test 10: Erreur inattendue
  it('should display an unexpected error for non-Axios errors', async () => {
    const user = userEvent.setup();

    mockedLogin.mockRejectedValueOnce(new Error('Unexpected error'));

    vi.mocked(axios.isAxiosError).mockReturnValue(false);

    renderLogin();

    await user.type(
      screen.getByLabelText(/email address/i),
      'test@example.com',
    );

    await user.type(
      screen.getByLabelText(/password/i),
      'password',
    );

    await user.click(
      screen.getByRole('button', { name: /sign in/i }),
    );

    expect(
      await screen.findByText(
        'An unexpected error occurred.',
      ),
    ).toBeInTheDocument();
  });

  // Test 11: Affichage et masquage du mot de passe
  it('should toggle password visibility', async () => {
    const user = userEvent.setup();

    renderLogin();

    const passwordInput = screen.getByLabelText(/password/i);

    expect(passwordInput).toHaveAttribute('type', 'password');

    await user.click(
      screen.getByRole('button', {
        name: /afficher le mot de passe/i,
      }),
    );

    expect(passwordInput).toHaveAttribute('type', 'text');

    await user.click(
      screen.getByRole('button', {
        name: /masquer le mot de passe/i,
      }),
    );

    expect(passwordInput).toHaveAttribute('type', 'password');
  });

  // Test 12: Lien mot de passe oublié
  it('should display the forgot password link', () => {
    renderLogin();

    expect(
      screen.getByRole('link', { name: /forgot password/i }),
    ).toHaveAttribute('href', '/forgot-password');
  });
});
