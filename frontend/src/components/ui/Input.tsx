
import { useState } from 'react';
import type { InputHTMLAttributes } from 'react';
import './Input.css';

type InputProps = Omit<InputHTMLAttributes<HTMLInputElement>, 'type'> & {
  label: string;
  type?: 'text' | 'email' | 'password';
  error?: string;
};

function Input({
  label,
  type = 'text',
  error,
  id,
  disabled = false,
  ...props
}: InputProps) {
  const [showPassword, setShowPassword] = useState(false);

  const inputId = id ?? `input-${label.toLowerCase().replace(/\s+/g, '-')}`;
  const errorId = `${inputId}-error`;

  const inputType =
    type === 'password' && showPassword ? 'text' : type;

  return (
    <div className="ui-input-group">
      <label htmlFor={inputId} className="ui-input-label">
        {label}
      </label>

      <div className={`ui-input-wrapper ${error ? 'has-error' : ''}`}>
        <input
          id={inputId}
          type={inputType}
          className="ui-input"
          disabled={disabled}
          aria-invalid={Boolean(error)}
          aria-describedby={error ? errorId : undefined}
          {...props}
        />

        {type === 'password' && (
          <button
            type="button"
            className="ui-input-toggle"
            onClick={() => setShowPassword((previous) => !previous)}
            aria-label={showPassword ? 'Masquer le mot de passe' : 'Afficher le mot de passe'}
            disabled={disabled}
          >
            {showPassword ? 'Hide' : 'Show'}
          </button>
        )}
      </div>

      {error && (
        <span id={errorId} className="ui-input-error" role="alert">
          {error}
        </span>
      )}
    </div>
  );
}

export default Input;
