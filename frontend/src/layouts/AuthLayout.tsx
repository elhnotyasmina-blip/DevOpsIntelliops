
import type { ReactNode } from 'react';
import logo from '../assets/logos/intelliops-logo.svg';
import '../assets/styles/login.css';

type AuthLayoutProps = {
  children: ReactNode;
};

function AuthLayout({ children }: AuthLayoutProps) {
  return (
    <main className="auth-layout">
      {/* Left branding section */}
      <section className="auth-branding">
        <div className="auth-branding-content">
          <div className="brand-lockup">
            <img
              src={logo}
              alt="IntelliOps symbol"
              className="auth-branding-logo"
            />

            <span className="brand-name">
              intelli<span className="brand-ops">Ops</span>
            </span>
          </div>

          <h1>
            Operations,
            <br />
            with <span>intelligence</span>
          </h1>

          <p>
            Every signal, connected. Every decision, yours.
          </p>
        </div>
      </section>

      {/* Right login section */}
      <section className="auth-content">
        <div className="auth-form-container">
          <div className="brand-lockup">
            <img
              src={logo}
              alt="IntelliOps symbol"
              className="auth-form-logo"
            />

            <span className="brand-name">
              intelli<span className="brand-ops">Ops</span>
            </span>
          </div>

          {children}
        </div>
      </section>
    </main>
  );
}

export default AuthLayout;
