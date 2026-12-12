import { beforeEach, describe, expect, it, vi } from 'vitest';

import { findByBranch, findByTicket, forgetTicket, saveTicket } from '../src/lib/ticketStore';

const DAY = 24 * 60 * 60 * 1000;

beforeEach(() => {
  localStorage.clear();
});

describe('ticketStore', () => {
  it('finds a saved ticket by id and by branch', () => {
    saveTicket('demo', 7, 'tok-7', 1000);

    expect(findByTicket(7, 2000)).toEqual({
      ticketId: 7,
      token: 'tok-7',
      branchSlug: 'demo',
      savedAt: 1000,
    });
    expect(findByBranch('demo', 2000)?.ticketId).toBe(7);
    expect(findByTicket(8, 2000)).toBeNull();
  });

  it('keeps one ticket per branch', () => {
    saveTicket('demo', 1, 'a', 1000);
    saveTicket('other', 2, 'b', 1000);
    saveTicket('demo', 3, 'c', 2000);

    expect(findByTicket(1, 3000)).toBeNull();
    expect(findByBranch('demo', 3000)?.ticketId).toBe(3);
    expect(findByBranch('other', 3000)?.ticketId).toBe(2);
  });

  it('drops tickets older than a day', () => {
    saveTicket('demo', 1, 'a', 0);

    expect(findByTicket(1, DAY - 1)).not.toBeNull();
    expect(findByTicket(1, DAY)).toBeNull();
  });

  it('forgets a ticket', () => {
    saveTicket('demo', 1, 'a', 0);
    forgetTicket(1, 10);

    expect(findByBranch('demo', 10)).toBeNull();
  });

  it('ignores corrupted storage', () => {
    localStorage.setItem('dawri.tickets', '{not json');
    expect(findByTicket(1)).toBeNull();

    localStorage.setItem('dawri.tickets', JSON.stringify([{ ticketId: 'x' }, 5]));
    expect(findByTicket(1)).toBeNull();
  });

  it('survives storage that throws', () => {
    vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => {
      throw new DOMException('full', 'QuotaExceededError');
    });

    expect(() => saveTicket('demo', 1, 'a')).not.toThrow();
  });
});
