import { type FormEvent, useCallback, useEffect, useState } from 'react';
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';

import type { AnalyticsSummary, DateRange, Heatmap, StaffStats } from '../../api/admin';
import { Button, Card, Notice, TextField } from '../../components/ui';
import { describeError } from '../../lib/errors';
import { useAdminApi } from './useAdminApi';

const WEEKDAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
const BAR_COLOR = '#0d9488'; // brand-600: one series, one color
// One hue, light to dark, for the busy-hours heatmap (brand-50 ... brand-800).
const HEAT_STEPS = ['#f0fdfa', '#ccfbf1', '#5eead4', '#14b8a6', '#0f766e', '#115e59'];

function minutes(value: number | null): string {
  return value === null ? '-' : `${value} min`;
}

function Tile({ label, value, hint }: { label: string; value: string; hint?: string }) {
  return (
    <div className="rounded-xl bg-white p-4 ring-1 ring-slate-200">
      <p className="text-sm text-slate-500">{label}</p>
      <p className="mt-1 text-2xl font-semibold tabular-nums">{value}</p>
      {hint && <p className="text-xs text-slate-500">{hint}</p>}
    </div>
  );
}

function heatStep(count: number, max: number): number {
  if (count === 0 || max === 0) return 0;
  return Math.min(HEAT_STEPS.length - 1, Math.ceil((count / max) * (HEAT_STEPS.length - 1)));
}

function BusyHours({ heatmap }: { heatmap: Heatmap }) {
  if (heatmap.cells.length === 0) return <p className="text-slate-500">No tickets yet.</p>;
  const hours = heatmap.cells.map((c) => c.hour);
  const first = Math.min(...hours);
  const last = Math.max(...hours);
  const range = Array.from({ length: last - first + 1 }, (_, i) => first + i);
  const counts = new Map(heatmap.cells.map((c) => [`${c.weekday}-${c.hour}`, c.count]));
  const max = Math.max(...heatmap.cells.map((c) => c.count));

  return (
    <div className="overflow-x-auto">
      <table className="border-separate border-spacing-0.5 text-xs" aria-label="Tickets by hour">
        <thead>
          <tr>
            <th />
            {range.map((hour) => (
              <th key={hour} className="w-9 font-normal text-slate-500">
                {String(hour).padStart(2, '0')}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {WEEKDAYS.map((day, index) => (
            <tr key={day}>
              <th className="pr-2 text-left font-normal text-slate-500">{day}</th>
              {range.map((hour) => {
                const count = counts.get(`${index + 1}-${hour}`) ?? 0;
                const step = heatStep(count, max);
                return (
                  <td
                    key={hour}
                    title={`${day} ${String(hour).padStart(2, '0')}:00 - ${count} tickets`}
                    className="h-7 rounded text-center tabular-nums ring-1 ring-slate-100"
                    style={{
                      backgroundColor: step === 0 ? 'transparent' : HEAT_STEPS[step],
                      // White text only where the cell is dark enough to read it.
                      color: step >= HEAT_STEPS.length - 2 ? 'white' : undefined,
                    }}
                  >
                    {count || ''}
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
      <div className="mt-2 flex items-center gap-1 text-xs text-slate-500" aria-hidden="true">
        Fewer
        {HEAT_STEPS.slice(1).map((color) => (
          <span key={color} className="size-3 rounded-sm" style={{ backgroundColor: color }} />
        ))}
        More
      </div>
    </div>
  );
}

export function AnalyticsTab({ branchId }: { branchId: number }) {
  const api = useAdminApi();
  const [range, setRange] = useState<DateRange>({});
  const [draft, setDraft] = useState<DateRange>({});
  const [summary, setSummary] = useState<AnalyticsSummary | null>(null);
  const [heatmap, setHeatmap] = useState<Heatmap | null>(null);
  const [staff, setStaff] = useState<StaffStats[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [csvDay, setCsvDay] = useState('');
  const [downloading, setDownloading] = useState(false);

  const load = useCallback(
    () =>
      Promise.all([
        api.analytics(branchId, range),
        api.heatmap(branchId, range),
        api.staffStats(branchId, range),
      ]).then(
        ([summaryData, heatmapData, staffData]) => {
          setError(null);
          setSummary(summaryData);
          setHeatmap(heatmapData);
          setStaff(staffData);
          setDraft({ from: summaryData.date_from, to: summaryData.date_to });
          setCsvDay((day) => day || summaryData.date_to);
        },
        (err: unknown) => setError(describeError(err)),
      ),
    [api, branchId, range],
  );

  useEffect(() => {
    void load();
  }, [load]);

  function apply(event: FormEvent) {
    event.preventDefault();
    setRange({ ...draft });
  }

  async function downloadCsv() {
    setDownloading(true);
    try {
      const blob = await api.dailyCsv(branchId, csvDay);
      const url = URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;
      link.download = `dawri-report-${csvDay}.csv`;
      link.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(describeError(err));
    } finally {
      setDownloading(false);
    }
  }

  return (
    <div className="flex flex-col gap-4">
      <form className="flex flex-wrap items-end gap-3" onSubmit={apply} aria-label="Date range">
        <TextField
          label="From"
          type="date"
          value={draft.from ?? ''}
          onChange={(e) => setDraft({ ...draft, from: e.target.value })}
        />
        <TextField
          label="To"
          type="date"
          value={draft.to ?? ''}
          onChange={(e) => setDraft({ ...draft, to: e.target.value })}
        />
        <Button type="submit">Show</Button>
        <div className="flex items-end gap-2 sm:ms-auto">
          <TextField
            label="Daily report"
            type="date"
            value={csvDay}
            onChange={(e) => setCsvDay(e.target.value)}
          />
          <Button
            variant="secondary"
            disabled={!csvDay || downloading}
            onClick={() => void downloadCsv()}
          >
            Download CSV
          </Button>
        </div>
      </form>

      {error && <Notice tone="error">{error}</Notice>}

      {summary && (
        <>
          <div className="grid grid-cols-2 gap-3 lg:grid-cols-6">
            <Tile label="Tickets" value={String(summary.total)} />
            <Tile label="Served" value={String(summary.served)} />
            <Tile
              label="No-shows"
              value={String(summary.no_show)}
              hint={`${summary.left} left the queue`}
            />
            <Tile label="Average wait" value={minutes(summary.avg_wait_min)} />
            <Tile
              label="90% waited under"
              value={minutes(summary.p90_wait_min)}
              hint="90th percentile"
            />
            <Tile label="Average service" value={minutes(summary.avg_service_min)} />
          </div>

          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            <Card>
              <h2 className="mb-3 text-lg font-semibold">Tickets per day</h2>
              {summary.by_day.length === 0 ? (
                <p className="text-slate-500">No tickets in this range.</p>
              ) : (
                <div className="h-64" data-testid="tickets-per-day">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={summary.by_day} margin={{ top: 8, right: 8, left: -16 }}>
                      <CartesianGrid vertical={false} stroke="#e2e8f0" />
                      <XAxis
                        dataKey="day"
                        tickFormatter={(day: string) => day.slice(5)}
                        tick={{ fontSize: 12, fill: '#64748b' }}
                        axisLine={false}
                        tickLine={false}
                      />
                      <YAxis
                        allowDecimals={false}
                        tick={{ fontSize: 12, fill: '#64748b' }}
                        axisLine={false}
                        tickLine={false}
                      />
                      <Tooltip
                        cursor={{ fill: '#f1f5f9' }}
                        formatter={(value) => [value, 'Tickets']}
                        labelFormatter={(day) => String(day)}
                      />
                      <Bar
                        dataKey="total"
                        name="Tickets"
                        fill={BAR_COLOR}
                        radius={[4, 4, 0, 0]}
                        maxBarSize={28}
                      />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              )}
            </Card>
            <Card>
              <h2 className="mb-3 text-lg font-semibold">Busy hours</h2>
              {heatmap && <BusyHours heatmap={heatmap} />}
            </Card>
          </div>

          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            <Card>
              <h2 className="text-lg font-semibold">By service</h2>
              <div className="mt-3 overflow-x-auto">
                <table className="w-full min-w-[26rem] text-left text-sm [&_td]:pr-3 [&_th]:pr-3">
                  <thead className="text-slate-500">
                    <tr>
                      <th className="py-2">Service</th>
                      <th>Tickets</th>
                      <th>Served</th>
                      <th>Avg wait</th>
                      <th>Avg service</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 tabular-nums">
                    {summary.by_service.map((row) => (
                      <tr key={row.service_id}>
                        <td className="py-2">
                          <span className="font-mono font-bold">{row.prefix}</span> {row.name_en}
                        </td>
                        <td>{row.total}</td>
                        <td>{row.served}</td>
                        <td>{minutes(row.avg_wait_min)}</td>
                        <td>{minutes(row.avg_service_min)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Card>
            <Card>
              <h2 className="text-lg font-semibold">Staff</h2>
              {staff.length === 0 ? (
                <p className="mt-2 text-slate-500">Nobody called a ticket in this range.</p>
              ) : (
                <div className="mt-3 overflow-x-auto">
                  <table
                    className="w-full min-w-[26rem] text-left text-sm [&_td]:pr-3 [&_th]:pr-3"
                    aria-label="Staff performance"
                  >
                    <thead className="text-slate-500">
                      <tr>
                        <th className="py-2">Name</th>
                        <th>Called</th>
                        <th>Served</th>
                        <th>No-shows</th>
                        <th>Avg service</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100 tabular-nums">
                      {staff.map((row) => (
                        <tr key={row.user_id}>
                          <td className="py-2">{row.full_name}</td>
                          <td>{row.called}</td>
                          <td>{row.served}</td>
                          <td>{row.no_show}</td>
                          <td>{minutes(row.avg_service_min)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </Card>
          </div>
        </>
      )}
    </div>
  );
}
