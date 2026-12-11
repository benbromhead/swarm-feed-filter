import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { APPROACH_META } from '../data/reportData';
import type { ApproachReport, BatchSavings, HeadToHeadSummary } from '../types';

interface ChartsSectionProps {
  approaches: ApproachReport[];
  savings: BatchSavings | null;
  headToHead: HeadToHeadSummary | null;
}

export function ChartsSection({ approaches, savings, headToHead }: ChartsSectionProps) {
  const qualityShortLabels: Record<string, string> = {
    'mentions-only': 'Mentions',
    'broadcast-all': 'Broadcast',
    'keyword-filter': 'Keywords',
    'jev-classifier': 'Jev',
    'osp-gen1-batch': 'osp-gen1',
  };

  const qualityData = approaches.map((app) => ({
    name: qualityShortLabels[app.approach_id] ?? APPROACH_META[app.approach_id].shortName,
    'Signal caught (%)': app.summary.signal_caught_pct,
    'Noise dropped (%)': app.summary.noise_dropped_pct,
  }));

  const charsData = approaches.map((app) => {
    const isOsp = app.approach_id === 'osp-gen1-batch';
    const injectedChars = isOsp
      ? Math.round(app.summary.avg_quote_chars_per_agent ?? app.summary.avg_chars_per_agent)
      : Math.round(app.summary.avg_chars_per_agent);
    return {
      name: isOsp ? 'osp-gen1 (quotes)' : APPROACH_META[app.approach_id].shortName,
      chars: injectedChars,
      fullMsgChars: Math.round(app.summary.avg_chars_per_agent),
      isOsp,
      color: APPROACH_META[app.approach_id].chartColor,
    };
  });

  const jevApp = approaches.find((a) => a.approach_id === 'jev-classifier');
  const ospApp = approaches.find((a) => a.approach_id === 'osp-gen1-batch');

  const efficiencyData = [
    ...(ospApp?.telemetry.input_tokens
      ? [
          {
            name: 'osp-gen1 (1 call)',
            tokens: ospApp.telemetry.input_tokens,
            costUsd: ospApp.telemetry.cost_usd ?? 0,
            calls: ospApp.telemetry.api_calls,
            color: '#059669',
          },
        ]
      : []),
    ...(savings?.sequential_input_tokens
      ? [
          {
            name: 'osp-gen1 (8 calls)',
            tokens: savings.sequential_input_tokens,
            costUsd: savings.sequential_cost_usd ?? 0,
            calls: savings.sequential_api_calls,
            color: '#94a3b8',
          },
        ]
      : []),
    ...(jevApp?.telemetry.input_tokens
      ? [
          {
            name: 'Jev (48 calls)',
            tokens: jevApp.telemetry.input_tokens,
            costUsd: jevApp.telemetry.cost_usd ?? 0,
            calls: jevApp.telemetry.api_calls,
            color: '#4f46e5',
          },
        ]
      : []),
  ];

  return (
    <section className="grid grid-cols-1 gap-4 lg:grid-cols-3">
      {/* Chart 1: Signal Caught vs. Noise Dropped (%) */}
      <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
        <div className="mb-3">
          <h3 className="text-sm font-bold text-slate-900">
            Signal Caught vs. Noise Dropped (%)
          </h3>
          <p className="text-xs text-slate-500">
            Higher is better on both bars: catch cross-team updates while dropping irrelevant chatter.
          </p>
        </div>
        <div className="h-[240px] w-full">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={qualityData} margin={{ top: 8, right: 8, left: -16, bottom: 8 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" vertical={false} />
              <XAxis
                dataKey="name"
                tick={{ fontSize: 10, fill: '#475569' }}
                axisLine={{ stroke: '#cbd5e1' }}
                tickLine={false}
                interval={0}
              />
              <YAxis
                domain={[0, 100]}
                tick={{ fontSize: 11, fill: '#64748b' }}
                axisLine={false}
                tickLine={false}
                unit="%"
              />
              <Tooltip
                formatter={(value: number) => [`${value.toFixed(1)}%`]}
                contentStyle={{
                  borderRadius: '0.75rem',
                  borderColor: '#e2e8f0',
                  fontSize: '12px',
                }}
              />
              <Legend wrapperStyle={{ fontSize: '11px', paddingTop: '6px' }} />
              <Bar
                dataKey="Signal caught (%)"
                fill="#4f46e5"
                radius={[4, 4, 0, 0]}
                maxBarSize={22}
                isAnimationActive={false}
              />
              <Bar
                dataKey="Noise dropped (%)"
                fill="#059669"
                radius={[4, 4, 0, 0]}
                maxBarSize={22}
                isAnimationActive={false}
              />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>

      {/* Chart 2: Board Text Injected per Worker (chars) */}
      <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
        <div className="mb-3">
          <h3 className="text-sm font-bold text-slate-900">
            Board Text Injected per Worker (chars)
          </h3>
          <p className="text-xs text-slate-500">
            Whole-message routing vs. <code className="font-mono text-[11px]">osp-gen1</code>{' '}
            exact-quote extraction (full board = 7,435 chars).
          </p>
        </div>
        <div className="h-[240px] w-full">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart
              data={charsData}
              layout="vertical"
              margin={{ top: 8, right: 20, left: 6, bottom: 4 }}
            >
              <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" horizontal={false} />
              <XAxis
                type="number"
                tick={{ fontSize: 11, fill: '#64748b' }}
                axisLine={{ stroke: '#cbd5e1' }}
                tickLine={false}
              />
              <YAxis
                type="category"
                dataKey="name"
                width={106}
                tick={{ fontSize: 11, fill: '#334155' }}
                axisLine={false}
                tickLine={false}
              />
              <Tooltip
                formatter={(value: number, _name: string, item: { payload?: { isOsp?: boolean; fullMsgChars?: number } }) => {
                  if (item.payload?.isOsp && item.payload.fullMsgChars) {
                    return [
                      `${value.toLocaleString()} quote chars (${item.payload.fullMsgChars.toLocaleString()} full-msg)`,
                      'Avg injected',
                    ];
                  }
                  return [`${value.toLocaleString()} whole-msg chars`, 'Avg injected'];
                }}
                contentStyle={{
                  borderRadius: '0.75rem',
                  borderColor: '#e2e8f0',
                  fontSize: '12px',
                }}
              />
              <Bar dataKey="chars" radius={[0, 6, 6, 0]} maxBarSize={24} isAnimationActive={false}>
                {charsData.map((entry) => (
                  <Cell key={entry.name} fill={entry.color} />
                ))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>

      {/* Chart 3: API Input Tokens & Cost — osp-gen1 vs. Jev */}
      <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
        <div className="mb-3">
          <h3 className="text-sm font-bold text-slate-900">
            Input Tokens &amp; Cost: osp-gen1 vs. Jev
          </h3>
          <p className="text-xs text-slate-500">
            Shared-board batching (1 call) vs. 8 per-worker calls vs. Jev&rsquo;s 48 per-message calls.
          </p>
        </div>
        {efficiencyData.length > 0 ? (
          <>
            <div className="h-[185px] w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart
                  data={efficiencyData}
                  margin={{ top: 8, right: 12, left: 0, bottom: 4 }}
                >
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" vertical={false} />
                  <XAxis
                    dataKey="name"
                    tick={{ fontSize: 10, fill: '#475569' }}
                    axisLine={{ stroke: '#cbd5e1' }}
                    tickLine={false}
                    interval={0}
                  />
                  <YAxis
                    tick={{ fontSize: 11, fill: '#64748b' }}
                    axisLine={false}
                    tickLine={false}
                    tickFormatter={(v: number) => `${(v / 1000).toFixed(0)}k`}
                  />
                  <Tooltip
                    formatter={(
                      value: number,
                      _name: string,
                      item: { payload?: { costUsd?: number; calls?: number } },
                    ) => [
                      `${value.toLocaleString()} tokens ($${(item.payload?.costUsd ?? 0).toFixed(6)}, ${item.payload?.calls ?? 0} calls)`,
                      'Input volume',
                    ]}
                    contentStyle={{
                      borderRadius: '0.75rem',
                      borderColor: '#e2e8f0',
                      fontSize: '12px',
                    }}
                  />
                  <Bar
                    dataKey="tokens"
                    radius={[6, 6, 0, 0]}
                    maxBarSize={48}
                    isAnimationActive={false}
                  >
                    {efficiencyData.map((entry) => (
                      <Cell key={entry.name} fill={entry.color} />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
            {headToHead && (
              <div className="mt-2 flex flex-wrap items-center justify-between gap-2 rounded-lg bg-emerald-50 px-3 py-2 text-xs text-emerald-900">
                <span className="font-semibold">
                  {headToHead.tokens_multiplier_jev_vs_osp?.toFixed(1)}&times; fewer tokens &amp;{' '}
                  {headToHead.cost_multiplier_jev_vs_osp?.toFixed(1)}&times; lower cost than Jev
                </span>
                <span className="font-mono text-[11px] font-semibold text-emerald-800">
                  1 vs. 48 calls
                </span>
              </div>
            )}
          </>
        ) : (
          <div className="flex h-[220px] items-center justify-center text-xs text-slate-400">
            Token telemetry unavailable for this run.
          </div>
        )}
      </div>
    </section>
  );
}
