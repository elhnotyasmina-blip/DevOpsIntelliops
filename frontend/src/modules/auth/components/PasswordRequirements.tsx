import { useId, useState } from 'react';
import { CheckCircle2, ChevronDown, Circle } from 'lucide-react';

import { getPasswordRequirements } from '../utils/passwordValidation';

import './PasswordRequirements.css';

interface PasswordRequirementsProps {
  password: string;
  forceExpanded?: boolean;
}

function PasswordRequirements({ password, forceExpanded = false }: PasswordRequirementsProps) {
  const [expanded, setExpanded] = useState(false);
  const requirementsId = useId();

  const requirements = getPasswordRequirements(password);

  const metCount = requirements.filter((requirement) => requirement.met).length;

  const allMet = metCount === requirements.length;
  const isExpanded = expanded || forceExpanded;

  return (
    <div className={`password-requirements${allMet ? ' is-complete' : ''}`}>
      <div className="password-requirements-progress" aria-hidden="true">
        {requirements.map((requirement, index) => (
          <span
            key={requirement.id}
            className={`password-requirements-segment${index < metCount ? ' is-filled' : ''}`}
          />
        ))}
      </div>

      <button
        type="button"
        className="password-requirements-toggle"
        aria-expanded={isExpanded}
        aria-controls={requirementsId}
        disabled={forceExpanded}
        onClick={() => setExpanded((previous) => !previous)}
      >
        <span>Password requirements</span>

        <span className="password-requirements-summary">
          <span>
            {metCount}/{requirements.length} met
          </span>

          <ChevronDown
            size={14}
            className={`password-requirements-chevron${isExpanded ? ' is-expanded' : ''}`}
            aria-hidden="true"
          />
        </span>
      </button>

      <ul id={requirementsId} className="password-requirements-list" hidden={!isExpanded}>
        {requirements.map((requirement) => (
          <li
            key={requirement.id}
            className={`password-requirements-item${requirement.met ? ' is-met' : ''}`}
          >
            {requirement.met ? (
              <CheckCircle2 size={14} aria-hidden="true" />
            ) : (
              <Circle size={14} aria-hidden="true" />
            )}

            <span>{requirement.label}</span>

            <span className="password-requirements-sr-only">
              {requirement.met ? ' — Met' : ' — Not met'}
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
}

export default PasswordRequirements;
