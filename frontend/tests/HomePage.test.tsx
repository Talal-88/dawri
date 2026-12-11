import { render, screen } from '@testing-library/react';
import { createMemoryRouter, RouterProvider } from 'react-router';
import { describe, expect, it, vi } from 'vitest';
import { routes } from '../src/router';

function renderAt(path: string) {
  const router = createMemoryRouter(routes, { initialEntries: [path] });
  return render(<RouterProvider router={router} />);
}

describe('routing', () => {
  it('shows the four areas and an online backend', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(
      new Response(JSON.stringify({ status: 'ok', version: '0.1.0' }), { status: 200 }),
    );

    renderAt('/');

    expect(screen.getByRole('heading', { name: /wait anywhere/i })).toBeInTheDocument();
    for (const area of ['Customer', 'Staff', 'Display', 'Admin']) {
      expect(screen.getByRole('link', { name: new RegExp(area) })).toBeInTheDocument();
    }
    expect(await screen.findByText('Server online (v0.1.0)')).toBeInTheDocument();
  });

  it('shows the backend as offline when the request fails', async () => {
    vi.spyOn(globalThis, 'fetch').mockRejectedValue(new TypeError('Failed to fetch'));

    renderAt('/');

    expect(await screen.findByText('Server offline')).toBeInTheDocument();
  });

  it('renders the not found page for unknown paths', () => {
    renderAt('/nope');

    expect(screen.getByRole('heading', { name: 'Page not found' })).toBeInTheDocument();
  });

  it.each([
    ['/b/muscat', 'Take a ticket'],
    ['/t/12', 'Your ticket'],
    ['/staff', 'Staff dashboard'],
    ['/admin', 'Admin panel'],
    ['/display/muscat', 'Display board'],
  ])('renders %s', (path, heading) => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response('{}', { status: 200 }));

    renderAt(path);

    expect(screen.getByRole('heading', { name: heading })).toBeInTheDocument();
  });
});
