import '@testing-library/jest-dom/vitest';
import { cleanup } from '@testing-library/react';
import { afterEach } from 'vitest';

// Démonte les composants entre deux tests (nécessaire car vitest n'expose pas afterEach globalement)
afterEach(() => {
  cleanup();
});
