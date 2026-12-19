export interface User {
  id: number;
  name: string;
  email: string;
  email_verified_at: string | null;
  created_at: string | null;
  updated_at: string | null;
  role?: 'ADMIN' | 'BACKEND' | 'FRONTEND' | 'DEVOPS' | 'SECURITY' | 'SYSADMIN' | 'AI' | null;
}

export interface LoginRequest {
  email: string;
  password: string;
}

export interface ForgotPasswordRequest {
  email: string;
}

export interface ResetPasswordRequest {
  email: string;
  token: string;
  password: string;
  password_confirmation: string;
}

export interface MessageResponse {
  message: string;
}

export interface LoginResponse extends MessageResponse {
  user: User;
}

export interface MeResponse {
  user: User;
}

export interface ApiErrorResponse {
  message: string;
  errors?: Record<string, string[]>;
}
