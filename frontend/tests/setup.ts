import '@testing-library/jest-dom/vitest';
import { cleanup } from '@testing-library/react';
import { afterEach, vi } from 'vitest';

import { i18n } from '../src/i18n';

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  // Every test starts in English, whatever an earlier test switched to.
  void i18n.changeLanguage('en');
  localStorage.removeItem('dawri.lang');
});
