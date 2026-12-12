import type { CounterOption } from '../../api/staff';
import { Button, Card, Notice } from '../../components/ui';

interface CounterPickerProps {
  branchName: string;
  counters: CounterOption[];
  busy: boolean;
  onPick: (counterId: number) => void;
}

export function CounterPicker({ branchName, counters, busy, onPick }: CounterPickerProps) {
  return (
    <div className="flex flex-col gap-4">
      <header>
        <p className="text-sm text-slate-500">{branchName}</p>
        <h1 className="text-2xl font-bold">Choose your counter</h1>
      </header>
      {counters.length === 0 && <Notice>No counters are set up in this branch yet.</Notice>}
      <ul className="grid gap-3 sm:grid-cols-2" aria-label="Counters">
        {counters.map((counter) => {
          const takenByOther = counter.busy && !counter.mine;
          return (
            <li key={counter.id}>
              <Card className="flex h-full flex-col gap-3">
                <div>
                  <h2 className="text-lg font-semibold">{counter.name}</h2>
                  <p className="text-sm text-slate-600">
                    {counter.services.map((s) => `${s.prefix} ${s.name_en}`).join(' · ') ||
                      'No services'}
                  </p>
                  {takenByOther && (
                    <p className="mt-1 text-sm text-amber-700">In use by {counter.occupied_by}</p>
                  )}
                </div>
                <Button
                  className="mt-auto"
                  disabled={busy || takenByOther}
                  onClick={() => onPick(counter.id)}
                  aria-label={`Work at ${counter.name}`}
                >
                  {counter.mine ? 'Continue here' : 'Work here'}
                </Button>
              </Card>
            </li>
          );
        })}
      </ul>
    </div>
  );
}
