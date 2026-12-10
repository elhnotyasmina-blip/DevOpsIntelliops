import { defineConfig, mergeConfig } from 'vitest/config';

import viteConfig from './vite.config';

// Fichier SÉPARÉ de vite.config.ts : on ne modifie pas la configuration de l'équipe.
export default mergeConfig(
  viteConfig,
  defineConfig({
    test: {
      environment: 'jsdom',
      setupFiles: ['./tests/setup/vitest.setup.ts'],
      // Les tests Playwright (e2e) utilisent *.spec.ts : pas de mélange avec les tests unitaires
      include: ['tests/**/*.test.{ts,tsx}'],
      css: false,
      mockReset: true, // chaque test repart de mocks vierges
      unstubGlobals: true,
      // Toujours tester le VRAI service, même si le .env local contient VITE_USE_MOCK_USERS=true
      env: { VITE_USE_MOCK_USERS: 'false' },
      coverage: {
        provider: 'v8',
        include: [
          'src/modules/users/**',
          'src/modules/auth/components/ActivateAccountForm.tsx',
          'src/modules/auth/services/activationService.ts',
          'src/router/AdminRoute.tsx',
        ],
        exclude: ['src/modules/users/services/userService.mock.ts'],
      },
    },
  }),
);
