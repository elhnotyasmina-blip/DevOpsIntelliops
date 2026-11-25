import type { ReactNode } from 'react';
import logo from '../assets/logos/intelliops-logo.svg';
import '../assets/styles/login.css';
import '../assets/styles/recovery.css';

type AuthLayoutProps = {
  children: ReactNode;
  variant?: 'login' | 'recovery';
};

function AuthLayout({ children, variant = 'login' }: AuthLayoutProps) {
  return (
    <main className={`auth-layout auth-layout--${variant}`}>
      {/* Left branding section */}
      <section className="auth-branding">
        {variant === 'login' && (
          <div className="auth-branding-content">
            <div className="brand-lockup">
              <img src={logo} alt="IntelliOps symbol" className="auth-branding-logo" />

              <span className="brand-name">
                intelli<span className="brand-ops">Ops</span>
              </span>
            </div>

            <h1>
              Operations,
              <br />
              with <span>intelligence</span>
            </h1>

            <p>Every signal, connected. Every decision, yours.</p>
          </div>
        )}
      </section>

      {/* Right authentication section */}
      <section className="auth-content">
        <div className="auth-form-container">
          <div className="brand-lockup">
            <img src={logo} alt="IntelliOps symbol" className="auth-form-logo" />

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
