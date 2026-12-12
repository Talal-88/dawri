import { describe, expect, it } from 'vitest';

import type { StaffTicket } from '../src/api/staff';
import { allowedActions } from '../src/pages/staff/actions';

const base = { id: 1, code: 'A-001', service_id: 1 } as StaffTicket;

describe('allowedActions', () => {
  it('matches the backend status rules', () => {
    expect(allowedActions(null)).toEqual([]);
    expect(allowedActions({ ...base, status: 'called' })).toEqual(['serve', 'recall', 'no-show']);
    expect(allowedActions({ ...base, status: 'serving' })).toEqual(['complete']);
    expect(allowedActions({ ...base, status: 'waiting' })).toEqual([]);
  });
});
