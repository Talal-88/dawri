import { Link } from 'react-router';
import { BackendStatus } from '../components/BackendStatus';

const areas = [
  { to: '/b/demo', title: 'Customer', text: 'Take a ticket and follow your turn.' },
  { to: '/staff', title: 'Staff', text: 'Call and serve customers at a counter.' },
  { to: '/display/demo', title: 'Display', text: 'Show called tickets on the hall screen.' },
  { to: '/admin', title: 'Admin', text: 'Set up branches and see analytics.' },
];

export function HomePage() {
  return (
    <div className="space-y-6">
      <section>
        <h1 className="text-3xl font-bold tracking-tight">Wait anywhere, not in line.</h1>
        <p className="mt-2 max-w-prose text-slate-600">
          Dawri gives every customer a live ticket on their phone with their position and estimated
          waiting time.
        </p>
        <div className="mt-3">
          <BackendStatus />
        </div>
      </section>
      <nav aria-label="Areas" className="grid gap-4 sm:grid-cols-2">
        {areas.map((area) => (
          <Link
            key={area.to}
            to={area.to}
            className="block min-h-11 rounded-2xl bg-white p-5 shadow-sm ring-1 ring-slate-200 hover:ring-brand-500"
          >
            <span className="text-lg font-semibold">{area.title}</span>
            <span className="mt-1 block text-slate-600">{area.text}</span>
          </Link>
        ))}
      </nav>
    </div>
  );
}
