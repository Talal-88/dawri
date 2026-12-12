import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { createMemoryRouter, RouterProvider } from 'react-router';
import { describe, expect, it, vi } from 'vitest';

import { ar } from '../src/i18n/ar';
import { en } from '../src/i18n/en';
import { detectLanguage, i18n, setLanguage } from '../src/i18n';
import { formatPeople, formatWait } from '../src/lib/format';
import { routes } from '../src/router';

type Tree = { [key: string]: string | Tree };

function keys(tree: Tree, prefix = ''): string[] {
  return Object.entries(tree).flatMap(([key, value]) =>
    typeof value === 'string' ? [`${prefix}${key}`] : keys(value, `${prefix}${key}.`),
  );
}

const PLURAL = /_(zero|one|two|few|many|other)$/;

function mockApi() {
  vi.spyOn(globalThis, 'fetch').mockImplementation((input) => {
    const url = String(input);
    const body = url.endsWith('/branches/demo')
      ? { id: 1, name: 'Demo Branch', slug: 'demo', status: 'open', timezone: 'Asia/Muscat' }
      : url.endsWith('/branches/demo/services')
        ? [
            {
              id: 1,
              name_en: 'General',
              name_ar: 'خدمات عامة',
              prefix: 'A',
              is_open: true,
              waiting_count: 2,
              estimated_wait_min: 8,
            },
          ]
        : { status: 'ok', version: '0.8.0' };
    return Promise.resolve(new Response(JSON.stringify(body), { status: 200 }));
  });
}

function renderAt(path: string) {
  const router = createMemoryRouter(routes, { initialEntries: [path] });
  render(<RouterProvider router={router} />);
  return router;
}

describe('texts', () => {
  it('has every English text in Arabic', () => {
    const singular = (list: string[]) => new Set(list.map((key) => key.replace(PLURAL, '')));
    expect(singular(keys(ar as unknown as Tree))).toEqual(singular(keys(en as unknown as Tree)));
  });

  it('uses Arabic plural forms', () => {
    setLanguage('ar');
    expect(formatPeople(1)).toBe('شخص واحد');
    expect(formatPeople(2)).toBe('شخصان');
    expect(formatPeople(5)).toBe('5 أشخاص');
    expect(formatPeople(11)).toBe('11 شخصًا');
    expect(formatWait(8)).toBe('حوالي 8 دقائق');
    expect(formatWait(25)).toBe('حوالي 25 دقيقة');
    expect(formatWait(2)).toBe('حوالي دقيقتين');
    expect(formatWait(120)).toBe('حوالي ساعتين');
  });

  it('picks Arabic from the browser and remembers a choice', () => {
    localStorage.removeItem('dawri.lang');
    vi.spyOn(navigator, 'languages', 'get').mockReturnValue(['ar-OM', 'en']);
    expect(detectLanguage()).toBe('ar');
    localStorage.setItem('dawri.lang', 'en');
    expect(detectLanguage()).toBe('en');
  });
});

describe('language switch', () => {
  it('switches the customer pages to Arabic and right to left', async () => {
    mockApi();
    renderAt('/b/demo');
    expect(await screen.findByRole('heading', { name: 'General' })).toBeInTheDocument();

    await userEvent.click(screen.getByRole('button', { name: 'Switch to Arabic' }));

    expect(await screen.findByRole('heading', { name: 'خدمات عامة' })).toBeInTheDocument();
    expect(screen.getByText('شخصان في الانتظار · حوالي 8 دقائق')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'خذ تذكرة لخدمة خدمات عامة' })).toBeEnabled();
    expect(document.documentElement).toHaveAttribute('dir', 'rtl');
    expect(document.documentElement).toHaveAttribute('lang', 'ar');
    expect(localStorage.getItem('dawri.lang')).toBe('ar');

    await userEvent.click(screen.getByRole('button', { name: 'التبديل إلى الإنجليزية' }));
    expect(await screen.findByRole('heading', { name: 'General' })).toBeInTheDocument();
    expect(document.documentElement).toHaveAttribute('dir', 'ltr');
  });

  it('keeps the staff tools in English, left to right', async () => {
    mockApi();
    await i18n.changeLanguage('ar');
    renderAt('/login');

    expect((await screen.findByRole('main')).closest('[dir]')).toHaveAttribute('dir', 'ltr');
    expect(screen.getByRole('banner').closest('[dir]')).toHaveAttribute('dir', 'ltr');
    expect(screen.queryByRole('button', { name: 'التبديل إلى الإنجليزية' })).toBeNull();
  });
});
