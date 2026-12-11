import { Link } from 'react-router';

export function NotFoundPage() {
  return (
    <section className="py-16 text-center">
      <h1 className="text-3xl font-bold">Page not found</h1>
      <p className="mt-2 text-slate-600">The page you are looking for does not exist.</p>
      <Link
        to="/"
        className="mt-6 inline-block rounded-xl bg-brand-700 px-5 py-3 font-medium text-white hover:bg-brand-800"
      >
        Go home
      </Link>
    </section>
  );
}
