import {
  AtSign,
  BellRing,
  Filter,
  Cpu,
  Sparkles,
  CheckCircle2,
  AlertTriangle,
} from 'lucide-react';
import { APPROACH_META } from '../data/reportData';
import type { ApproachKey, ApproachReport } from '../types';

interface StoryAndComparisonProps {
  approaches: ApproachReport[];
  selectedApproach: ApproachKey;
  onSelectApproach: (key: ApproachKey) => void;
}

const APPROACH_ICONS: Record<ApproachKey, typeof Sparkles> = {
  'mentions-only': AtSign,
  'broadcast-all': BellRing,
  'keyword-filter': Filter,
  'jev-classifier': Cpu,
  'osp-gen1-batch': Sparkles,
};

export function StoryAndComparison({
  approaches,
  selectedApproach,
  onSelectApproach,
}: StoryAndComparisonProps) {
  return (
    <section className="space-y-4">
      {/* What this demo is testing */}
      <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
        <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
          <div className="max-w-3xl space-y-1.5">
            <h2 className="text-sm font-bold uppercase tracking-wider text-emerald-700">
              What this demo is testing
            </h2>
            <p className="text-sm leading-relaxed text-slate-700">
              When dozens of coding agents share one message board, pull-only{' '}
              <span className="font-semibold text-slate-900">@mentions</span> miss critical
              cross-team changes, while broadcasting every post floods every worker&rsquo;s context
              window and breaks KV-cache reuse. Here we compare five ways to build a personalized
              &ldquo;For You&rdquo; feed across a noisy 48-post board&mdash;putting{' '}
              <span className="font-semibold text-indigo-700">
                Jev (<code className="font-mono text-xs">typesafe/jev-1.14</code>, 48 per-message calls)
              </span>{' '}
              and{' '}
              <span className="font-semibold text-emerald-700">
                <code className="font-mono text-xs">osp-gen1</code> (1 shared-board batch call)
              </span>{' '}
              head-to-head on accuracy, quiet-worker restraint, injected text, tokens, cost, and latency.
            </p>
          </div>
          <div className="flex shrink-0 flex-wrap gap-2 text-xs">
            <span className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-1.5 font-medium text-slate-700">
              48 board posts
            </span>
            <span className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-1.5 font-medium text-slate-700">
              11 relevant updates
            </span>
            <span className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-1.5 font-medium text-slate-700">
              22 buzzword decoys
            </span>
            <span className="rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-1.5 font-medium text-emerald-800">
              2 quiet workers
            </span>
          </div>
        </div>
      </div>

      {/* What we're comparing — 5 plain-English approach cards */}
      <div>
        <div className="mb-2.5 flex items-baseline justify-between">
          <h2 className="text-sm font-bold text-slate-900">
            What we&rsquo;re comparing (5 approaches)
          </h2>
          <p className="text-xs text-slate-500">
            Click any card to inspect its per-worker feed below
          </p>
        </div>

        <div className="grid grid-cols-1 gap-3 md:grid-cols-2 lg:grid-cols-3 xl:grid-cols-5">
          {approaches.map((app) => {
            const meta = APPROACH_META[app.approach_id];
            const Icon = APPROACH_ICONS[app.approach_id];
            const isSelected = selectedApproach === app.approach_id;
            const isOsp = app.approach_id === 'osp-gen1-batch';
            const isJev = app.approach_id === 'jev-classifier';
            const s = app.summary;
            const quoteChars = s.avg_quote_chars_per_agent ?? s.avg_chars_per_agent;

            return (
              <button
                key={app.approach_id}
                type="button"
                onClick={() => onSelectApproach(app.approach_id)}
                className={`group flex flex-col justify-between rounded-2xl border p-4 text-left transition ${
                  isSelected
                    ? isOsp
                      ? 'border-emerald-500 bg-emerald-50/40 ring-2 ring-emerald-500/20'
                      : isJev
                        ? 'border-indigo-500 bg-indigo-50/35 ring-2 ring-indigo-500/20'
                        : 'border-slate-900 bg-white ring-2 ring-slate-900/10'
                    : isOsp
                      ? 'border-emerald-200 bg-white hover:border-emerald-400'
                      : isJev
                        ? 'border-indigo-200 bg-white hover:border-indigo-400'
                        : 'border-slate-200 bg-white hover:border-slate-300'
                }`}
              >
                <div>
                  <div className="flex items-start justify-between gap-2">
                    <div className="flex min-w-0 items-center gap-2">
                      <span
                        className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-lg ${
                          isOsp
                            ? 'bg-emerald-600 text-white'
                            : isJev
                              ? 'bg-indigo-600 text-white'
                              : 'bg-slate-100 text-slate-700 group-hover:bg-slate-200'
                        }`}
                      >
                        <Icon className="h-4 w-4" />
                      </span>
                      <div className="min-w-0">
                        <h3 className="text-sm font-bold leading-snug text-slate-900">
                          {meta.name}
                        </h3>
                        <div className="text-[11px] font-medium text-slate-500">
                          {meta.subtitle}
                        </div>
                      </div>
                    </div>
                  </div>

                  <p className="mt-2.5 text-xs leading-relaxed text-slate-600">
                    {meta.whatItSends}
                  </p>
                </div>

                <div className="mt-3.5 space-y-2 border-t border-slate-100 pt-3">
                  <div className="grid grid-cols-2 gap-2">
                    <div>
                      <div className="text-[11px] font-medium text-slate-500">Signal caught</div>
                      <div className="text-sm font-bold text-slate-900">
                        {s.signal_caught}/{s.signal_total}{' '}
                        <span className="text-[11px] font-semibold text-slate-500">
                          ({s.signal_caught_pct.toFixed(0)}%)
                        </span>
                      </div>
                    </div>
                    <div>
                      <div className="text-[11px] font-medium text-slate-500">Noise dropped</div>
                      <div
                        className={`text-sm font-bold ${
                          s.noise_dropped_pct >= 99.5
                            ? 'text-emerald-700'
                            : s.noise_dropped_pct === 0
                              ? 'text-rose-700'
                              : 'text-amber-700'
                        }`}
                      >
                        {s.noise_dropped_pct.toFixed(1)}%
                      </div>
                    </div>
                  </div>

                  <div className="flex items-center justify-between text-xs text-slate-600">
                    <span className="inline-flex items-center gap-1">
                      {s.quiet_agents_undisturbed === s.quiet_agents_total ? (
                        <CheckCircle2 className="h-3.5 w-3.5 shrink-0 text-emerald-600" />
                      ) : (
                        <AlertTriangle className="h-3.5 w-3.5 shrink-0 text-amber-600" />
                      )}
                      Quiet workers:{' '}
                      <strong className="text-slate-900">
                        {s.quiet_agents_undisturbed}/{s.quiet_agents_total}
                      </strong>
                    </span>
                    <span className="text-[11px] text-slate-500">
                      Decoys: <strong className="text-slate-800">{s.decoy_traps_hit}</strong>
                    </span>
                  </div>

                  <div className="flex items-center justify-between text-xs text-slate-500">
                    <span>Avg text / worker</span>
                    <span className="font-mono font-semibold text-slate-800">
                      {isOsp && quoteChars < s.avg_chars_per_agent
                        ? `${Math.round(quoteChars)}q / ${Math.round(s.avg_chars_per_agent)}`
                        : `${Math.round(s.avg_chars_per_agent).toLocaleString()} chars`}
                    </span>
                  </div>
                </div>
              </button>
            );
          })}
        </div>
      </div>
    </section>
  );
}
