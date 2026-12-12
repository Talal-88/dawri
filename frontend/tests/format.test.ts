import { describe, expect, it } from 'vitest';

import { formatPeople, formatWait } from '../src/lib/format';

describe('formatWait', () => {
  it.each([
    [null, '-'],
    [0, 'No wait'],
    [7, 'About 7 min'],
    [60, 'About 1 h'],
    [95, 'About 1 h 35 min'],
  ])('%s minutes -> %s', (minutes, text) => {
    expect(formatWait(minutes)).toBe(text);
  });
});

describe('formatPeople', () => {
  it('uses the singular for one person', () => {
    expect(formatPeople(1)).toBe('1 person');
    expect(formatPeople(3)).toBe('3 people');
  });
});
