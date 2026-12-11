import { Layers, DollarSign, Clock, ShieldCheck, Repeat } from 'lucide-react';
import type { ApproachReport, BatchSavings, HeadToHeadSummary } from '../types';

interface OspGen1PerformanceProps {
  isLive: boolean;
  ospBatch: ApproachReport;
  jevReport: ApproachReport | null;
  savings: BatchSavings | null;
  headToHead: HeadToHeadSummary | null;
}

function formatUsd(val: number | null | undefined): string {
  if (val === null || val === undefined) return 'n/a';
  return `$${val.toFixed(6)}`;
}

function formatMs(val: number | null | undefined): string {
  if (val === null || val === undefined) return 'n/a';
  if (val >= 1000) return `${(val / 1000).toFixed(2)} s`;
  return `${val.toFixed(0)} ms`;
}

export function OspGen1Performance({
  isLive,
  ospBatch,
  jevReport,
  savings,
  headToHead,
}: OspGen1PerformanceProps) {
  const ospTelem = ospBatch.telemetry;
  const ospSum = ospBatch.summary;
  const jevTelem = jevReport?.telemetry;
  const jevSum = jevReport?.summary;
  const jevLat = jevTelem?.per_call_latency_ms;

  const ospQuoteChars = Math.round(ospSum.avg_quote_chars_per_agent ?? ospSum.avg_chars_per_agent);
  const ospMsgChars = Math.round(ospSum.avg_chars_per_agent);
  const jevMsgChars = jevSum ? Math.round(jevSum.avg_chars_per_agent) : null;

  return (
    <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-sm font-bold text-slate-900">
            Head-to-Head: <code className="font-mono text-emerald-700">osp-gen1</code> vs. Jev (
            <code className="font-mono text-indigo-700">typesafe/jev-1.14</code>)
          </h2>
          <p className="text-xs text-slate-500">
            Exact same 48-message board, 8 specialist workers, and task questions &mdash; comparing shared-board batch extraction against per-message classification.
          </p>
        </div>
        <span className="rounded-full border border-slate-200 bg-slate-50 px-2.5 py-1 text-[11px] font-medium text-slate-600">
          {isLive
            ? 'Measured live: api.lanius.ai + openrouter.ai/api/alpha/decisions'
            : 'Offline synthetic replay figures'}
        </span>
      </div>

      {/* Side-by-side architecture explainer */}
      <div className="mt-4 grid grid-cols-1 gap-3 md:grid-cols-2">
        <div className="rounded-xl border border-emerald-200/80 bg-emerald-50/40 p-3.5">
          <div className="flex items-center justify-between gap-2">
            <span className="text-xs font-bold text-emerald-900">
              osp-gen1 Shared-Board Batch Feed
            </span>
            <code className="rounded bg-white/90 px-1.5 py-0.5 font-mono text-[10px] text-emerald-800 ring-1 ring-emerald-200">
              1 &times; POST /v1/extract_batch
            </code>
          </div>
          <p className="mt-1.5 text-xs leading-relaxed text-slate-700">
            Sends all 48 board posts <strong>once</strong> alongside all 8 workers&rsquo; questions.
            Returns exact verified quotes per worker (or clean empty abstention for quiet workers),
            injecting <strong>{ospQuoteChars} quote chars/worker</strong> on average (
            {ospMsgChars} full-message chars).
          </p>
        </div>

        <div className="rounded-xl border border-indigo-200/80 bg-indigo-50/40 p-3.5">
          <div className="flex items-center justify-between gap-2">
            <span className="text-xs font-bold text-indigo-900">
              Jev Per-Message &ldquo;For You&rdquo; Classifier
            </span>
            <code className="rounded bg-white/90 px-1.5 py-0.5 font-mono text-[10px] text-indigo-800 ring-1 ring-indigo-200">
              48 &times; POST /api/alpha/decisions
            </code>
          </div>
          <p className="mt-1.5 text-xs leading-relaxed text-slate-700">
            Scores each of the 48 board posts against all 8 workers in parallel (8{' '}
            <code className="font-mono text-[11px]">noul</code> relevance questions per post,
            routing whole messages at{' '}
            <code className="font-mono text-[11px]">
              &ge; {((jevTelem?.routing_threshold ?? 0.5) * 100).toFixed(0)}%
            </code>
            ), injecting <strong>{jevMsgChars ?? 'n/a'} whole-message chars/worker</strong>.
          </p>
        </div>
      </div>

      {/* 5-card head-to-head metrics strip */}
      <div className="mt-4 grid grid-cols-1 gap-3 border-t border-slate-100 pt-4 sm:grid-cols-2 lg:grid-cols-5">
        {/* 1. API Calls */}
        <div className="rounded-xl border border-slate-200 bg-slate-50/60 p-3.5">
          <div className="flex items-center gap-1.5 text-xs font-medium text-slate-600">
            <Repeat className="h-3.5 w-3.5 text-emerald-600" />
            API Calls
          </div>
          <div className="mt-1.5 flex items-baseline gap-1.5">
            <span className="text-lg font-bold text-emerald-700">{ospTelem.api_calls}</span>
            <span className="text-xs text-slate-500">vs. {jevTelem?.api_calls ?? 'n/a'}</span>
            {headToHead?.calls_multiplier_jev_vs_osp && (
              <span className="ml-auto rounded-full bg-emerald-100 px-2 py-0.5 text-[10px] font-bold text-emerald-800">
                {headToHead.calls_multiplier_jev_vs_osp.toFixed(0)}&times; fewer
              </span>
            )}
          </div>
          <div className="mt-1 text-[11px] text-slate-500">
            1 shared batch vs. 1 call per board post
          </div>
        </div>

        {/* 2. Input Tokens */}
        <div className="rounded-xl border border-slate-200 bg-slate-50/60 p-3.5">
          <div className="flex items-center gap-1.5 text-xs font-medium text-slate-600">
            <Layers className="h-3.5 w-3.5 text-emerald-600" />
            Input Tokens
          </div>
          <div className="mt-1.5 flex items-baseline gap-1.5">
            <span className="text-lg font-bold text-emerald-700">
              {ospTelem.input_tokens?.toLocaleString() ?? 'n/a'}
            </span>
            {headToHead?.tokens_multiplier_jev_vs_osp && (
              <span className="ml-auto rounded-full bg-emerald-100 px-2 py-0.5 text-[10px] font-bold text-emerald-800">
                {headToHead.tokens_multiplier_jev_vs_osp.toFixed(1)}&times; fewer
              </span>
            )}
          </div>
          <div className="mt-1 text-[11px] text-slate-500">
            vs. <strong className="text-indigo-700">{jevTelem?.input_tokens?.toLocaleString() ?? 'n/a'}</strong> for Jev
          </div>
        </div>

        {/* 3. Measured USD Cost */}
        <div className="rounded-xl border border-emerald-200 bg-emerald-50/40 p-3.5">
          <div className="flex items-center gap-1.5 text-xs font-medium text-emerald-900">
            <DollarSign className="h-3.5 w-3.5 text-emerald-600" />
            Measured Cost (USD)
          </div>
          <div className="mt-1.5 flex items-baseline gap-1.5">
            <span className="font-mono text-base font-bold text-emerald-800">
              {formatUsd(ospTelem.cost_usd)}
            </span>
            {headToHead?.cost_multiplier_jev_vs_osp && (
              <span className="ml-auto rounded-full bg-emerald-100 px-2 py-0.5 text-[10px] font-bold text-emerald-800">
                {headToHead.cost_multiplier_jev_vs_osp.toFixed(1)}&times; cheaper
              </span>
            )}
          </div>
          <div className="mt-1 text-[11px] text-slate-600">
            vs. <span className="font-mono font-semibold text-indigo-700">{formatUsd(jevTelem?.cost_usd)}</span>{' '}
            ({jevTelem?.cost_source === 'api_reported' ? 'API-reported' : jevTelem?.cost_source ?? 'replay'})
          </div>
        </div>

        {/* 4. Wall Time & Per-Call Latency */}
        <div className="rounded-xl border border-slate-200 bg-slate-50/60 p-3.5">
          <div className="flex items-center gap-1.5 text-xs font-medium text-slate-600">
            <Clock className="h-3.5 w-3.5 text-indigo-600" />
            End-to-End Latency
          </div>
          <div className="mt-1.5 flex items-baseline gap-1.5">
            <span className="text-lg font-bold text-slate-900">
              {formatMs(ospTelem.end_to_end_ms ?? ospTelem.provider_latency_ms)}
            </span>
            {headToHead?.wall_time_multiplier_jev_vs_osp && (
              <span className="ml-auto rounded-full bg-emerald-100 px-2 py-0.5 text-[10px] font-bold text-emerald-800">
                {headToHead.wall_time_multiplier_jev_vs_osp.toFixed(2)}&times; faster
              </span>
            )}
          </div>
          <div className="mt-1 text-[11px] text-slate-500">
            Jev: <strong>{formatMs(jevTelem?.end_to_end_ms)}</strong> ({jevTelem?.concurrency ?? 8} parallel;{' '}
            {formatMs(jevLat?.median)}/call med, {formatMs(jevLat?.sum)} sum)
          </div>
        </div>

        {/* 5. Quiet Workers & Quote Precision */}
        <div className="rounded-xl border border-slate-200 bg-slate-50/60 p-3.5">
          <div className="flex items-center gap-1.5 text-xs font-medium text-slate-600">
            <ShieldCheck className="h-3.5 w-3.5 text-emerald-600" />
            Accuracy &amp; Restraint
          </div>
          <div className="mt-1.5 flex items-baseline gap-1.5">
            <span className="text-lg font-bold text-emerald-700">
              {ospSum.noise_dropped_pct.toFixed(1)}%
            </span>
            <span className="text-xs text-slate-500">
              vs. {jevSum ? `${jevSum.noise_dropped_pct.toFixed(1)}%` : 'n/a'}
            </span>
          </div>
          <div className="mt-1 text-[11px] text-slate-500">
            Quiet workers: <strong>{ospSum.quiet_agents_undisturbed}/2</strong> vs.{' '}
            <strong className="text-indigo-700">{jevSum?.quiet_agents_undisturbed ?? 'n/a'}/2</strong>{' '}
            (0 decoys each)
          </div>
        </div>
      </div>

      {/* Compact osp-gen1 batch vs 8 sequential calls strip */}
      {savings && (
        <div className="mt-3 flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-100 bg-slate-50 px-3.5 py-2 text-xs text-slate-600">
          <span>
            <strong className="text-slate-800">Inside osp-gen1:</strong> 1 shared batch call (
            <span className="font-mono">{savings.batch_input_tokens?.toLocaleString()}</span> tokens,{' '}
            <span className="font-mono">{formatUsd(savings.batch_cost_usd)}</span>) vs. 8 separate
            per-worker calls (
            <span className="font-mono">{savings.sequential_input_tokens?.toLocaleString()}</span>{' '}
            tokens, <span className="font-mono">{formatUsd(savings.sequential_cost_usd)}</span>)
          </span>
          <span className="font-semibold text-emerald-700">
            {savings.token_savings_multiplier?.toFixed(2)}&times; fewer tokens &amp; cost
            {savings.wall_time_speedup_multiplier
              ? ` · ${savings.wall_time_speedup_multiplier.toFixed(1)}× faster wall time`
              : ''}
          </span>
        </div>
      )}
    </section>
  );
}
