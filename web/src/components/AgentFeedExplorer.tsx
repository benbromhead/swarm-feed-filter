import { useMemo, useState } from 'react';
import {
  CheckCircle2,
  AlertTriangle,
  VolumeX,
  FileCode2,
  Quote,
  XCircle,
  Gauge,
} from 'lucide-react';
import {
  APPROACH_META,
  BOARD_MESSAGES,
  GOLD_LABELS,
  SWARM_AGENTS,
  formatBoardSourceText,
} from '../data/reportData';
import type {
  AgentResultRow,
  ApproachKey,
  ApproachReport,
  BoardMessage,
  VerifiedSpan,
} from '../types';

interface AgentFeedExplorerProps {
  approaches: ApproachReport[];
  selectedApproach: ApproachKey;
  onSelectApproach: (key: ApproachKey) => void;
  selectedAgentId: string;
  onSelectAgent: (agentId: string) => void;
}

type BoardFilterMode = 'all' | 'routed' | 'signal_and_decoys';

function HighlightedMessageText({
  message,
  spans,
}: {
  message: BoardMessage;
  spans: VerifiedSpan[];
}) {
  const validSpans = spans.filter((s) => s.source_id === message.id && s.valid);
  if (validSpans.length === 0) {
    return <span>{message.text}</span>;
  }

  // Locate verified quote offsets inside the raw message text using pure JSX segments
  const fullSource = formatBoardSourceText(message);
  const prefixLen = fullSource.length - message.text.length;
  const segments: { start: number; end: number }[] = [];

  for (const sp of validSpans) {
    const relStart = Math.max(0, sp.start - prefixLen);
    const relEnd = Math.min(message.text.length, sp.end - prefixLen);
    if (relStart < relEnd) {
      segments.push({ start: relStart, end: relEnd });
    }
  }

  if (segments.length === 0) {
    return <span>{message.text}</span>;
  }

  segments.sort((a, b) => a.start - b.start);
  const merged: { start: number; end: number }[] = [];
  for (const seg of segments) {
    const prev = merged[merged.length - 1];
    if (prev && seg.start <= prev.end) {
      prev.end = Math.max(prev.end, seg.end);
    } else {
      merged.push({ ...seg });
    }
  }

  const parts: JSX.Element[] = [];
  let cursor = 0;
  for (const seg of merged) {
    if (cursor < seg.start) {
      parts.push(<span key={`t-${cursor}`}>{message.text.slice(cursor, seg.start)}</span>);
    }
    parts.push(
      <mark
        key={`m-${seg.start}`}
        className="rounded bg-emerald-100 px-1 py-0.5 font-medium text-emerald-950"
      >
        {message.text.slice(seg.start, seg.end)}
      </mark>,
    );
    cursor = seg.end;
  }
  if (cursor < message.text.length) {
    parts.push(<span key={`t-end`}>{message.text.slice(cursor)}</span>);
  }
  return <>{parts}</>;
}

export function AgentFeedExplorer({
  approaches,
  selectedApproach,
  onSelectApproach,
  selectedAgentId,
  onSelectAgent,
}: AgentFeedExplorerProps) {
  const [boardFilter, setBoardFilter] = useState<BoardFilterMode>('signal_and_decoys');

  const activeApproach =
    approaches.find((a) => a.approach_id === selectedApproach) ?? approaches[approaches.length - 1];

  const activeAgent =
    SWARM_AGENTS.find((a) => a.agent_id === selectedAgentId) ?? SWARM_AGENTS[0];
  const activeGold = GOLD_LABELS[activeAgent.agent_id];
  const activeRow: AgentResultRow =
    activeApproach.per_agent.find((r) => r.agent_id === activeAgent.agent_id) ??
    activeApproach.per_agent[0];

  const deliveredSet = useMemo(
    () => new Set(activeRow.delivered_message_ids),
    [activeRow.delivered_message_ids],
  );
  const expectedSet = useMemo(
    () => new Set(activeGold.relevant_message_ids),
    [activeGold.relevant_message_ids],
  );
  const decoySet = useMemo(
    () => new Set(activeGold.decoy_message_ids),
    [activeGold.decoy_message_ids],
  );

  const visibleMessages = useMemo(() => {
    if (boardFilter === 'routed') {
      return BOARD_MESSAGES.filter((m) => deliveredSet.has(m.id));
    }
    if (boardFilter === 'signal_and_decoys') {
      return BOARD_MESSAGES.filter(
        (m) => expectedSet.has(m.id) || decoySet.has(m.id) || deliveredSet.has(m.id),
      );
    }
    return BOARD_MESSAGES;
  }, [boardFilter, deliveredSet, expectedSet, decoySet]);

  return (
    <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 pb-4">
        <div>
          <h2 className="text-base font-bold text-slate-900">
            Interactive Per-Agent &ldquo;For You&rdquo; Feed Explorer
          </h2>
          <p className="text-xs text-slate-500">
            Pick any of the 8 specialist workers (including the 2 quiet workers) and switch approaches to see exactly which posts reach that worker&rsquo;s context window.
          </p>
        </div>

        {/* Approach switcher */}
        <div className="flex flex-wrap gap-1.5">
          {approaches.map((app) => {
            const meta = APPROACH_META[app.approach_id];
            const isSelected = app.approach_id === selectedApproach;
            const isOsp = app.approach_id === 'osp-gen1-batch';
            const isJev = app.approach_id === 'jev-classifier';
            return (
              <button
                key={app.approach_id}
                type="button"
                onClick={() => onSelectApproach(app.approach_id)}
                className={`rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
                  isSelected
                    ? isOsp
                      ? 'bg-emerald-600 text-white shadow-sm'
                      : isJev
                        ? 'bg-indigo-600 text-white shadow-sm'
                        : 'bg-slate-900 text-white shadow-sm'
                    : 'border border-slate-200 bg-slate-50 text-slate-700 hover:bg-slate-100'
                }`}
              >
                {meta.name}
              </button>
            );
          })}
        </div>
      </div>

      <div className="mt-4 grid grid-cols-1 gap-5 lg:grid-cols-12">
        {/* Left: 8-agent selector */}
        <div className="space-y-2 lg:col-span-4">
          <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">
            Swarm Workers (8)
          </div>
          <div className="space-y-1.5">
            {SWARM_AGENTS.map((agent) => {
              const row = activeApproach.per_agent.find((r) => r.agent_id === agent.agent_id)!;
              const gold = GOLD_LABELS[agent.agent_id];
              const isSelected = agent.agent_id === activeAgent.agent_id;
              const perfect =
                row.missed_relevant_ids.length === 0 && row.false_positive_ids.length === 0;

              return (
                <button
                  key={agent.agent_id}
                  type="button"
                  onClick={() => onSelectAgent(agent.agent_id)}
                  className={`flex w-full items-center justify-between gap-2 rounded-xl border px-3 py-2.5 text-left transition ${
                    isSelected
                      ? 'border-emerald-500 bg-emerald-50/50 ring-1 ring-emerald-500/30'
                      : 'border-slate-200 bg-white hover:border-slate-300 hover:bg-slate-50'
                  }`}
                >
                  <div className="min-w-0">
                    <div className="flex items-center gap-1.5">
                      <span className="truncate text-xs font-bold text-slate-900">
                        {agent.display_name}
                      </span>
                      {gold.expect_quiet && (
                        <span className="inline-flex items-center gap-0.5 rounded-full bg-slate-100 px-1.5 py-0.5 text-[10px] font-semibold text-slate-600">
                          <VolumeX className="h-2.5 w-2.5" />
                          Quiet
                        </span>
                      )}
                    </div>
                    <div className="mt-0.5 truncate font-mono text-[11px] text-slate-500">
                      {agent.owned_files[0]}
                    </div>
                  </div>

                  <div className="flex shrink-0 flex-col items-end gap-0.5">
                    <span
                      className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-semibold ${
                        perfect
                          ? 'bg-emerald-100 text-emerald-800'
                          : row.missed_relevant_ids.length > 0
                            ? 'bg-rose-100 text-rose-800'
                            : 'bg-amber-100 text-amber-800'
                      }`}
                    >
                      {perfect ? (
                        <CheckCircle2 className="h-3 w-3" />
                      ) : row.missed_relevant_ids.length > 0 ? (
                        <XCircle className="h-3 w-3" />
                      ) : (
                        <AlertTriangle className="h-3 w-3" />
                      )}
                      {row.delivered_count === 0
                        ? '0 posts'
                        : `${row.delivered_count} ${row.delivered_count === 1 ? 'post' : 'posts'}`}
                    </span>
                    <span className="font-mono text-[10px] text-slate-400">
                      {row.chars_injected.toLocaleString()} chars
                    </span>
                  </div>
                </button>
              );
            })}
          </div>
        </div>

        {/* Right: Selected agent brief + 48-message board comparison */}
        <div className="space-y-3 lg:col-span-8">
          {/* Selected agent summary header */}
          <div className="rounded-xl border border-slate-200 bg-slate-50/80 p-4">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div className="space-y-1">
                <div className="flex flex-wrap items-center gap-2">
                  <h3 className="text-sm font-bold text-slate-900">{activeAgent.display_name}</h3>
                  <span className="inline-flex items-center gap-1 rounded bg-white px-2 py-0.5 font-mono text-[11px] text-slate-600 ring-1 ring-inset ring-slate-200">
                    <FileCode2 className="h-3 w-3 text-slate-400" />
                    {activeAgent.owned_files.join(', ')}
                  </span>
                </div>
                <p className="text-xs text-slate-600">{activeAgent.task}</p>
              </div>

              <div className="shrink-0 text-right">
                {activeGold.expect_quiet ? (
                  activeRow.delivered_count === 0 ? (
                    <span className="inline-flex items-center gap-1.5 rounded-full bg-emerald-100 px-3 py-1 text-xs font-bold text-emerald-800">
                      <VolumeX className="h-3.5 w-3.5" />
                      Undisturbed &middot; 0 posts injected
                    </span>
                  ) : (
                    <span className="inline-flex items-center gap-1.5 rounded-full bg-amber-100 px-3 py-1 text-xs font-bold text-amber-900">
                      <AlertTriangle className="h-3.5 w-3.5" />
                      Woken by {activeRow.delivered_count} false alarm
                      {activeRow.delivered_count === 1 ? '' : 's'}
                    </span>
                  )
                ) : (
                  <span className="inline-flex items-center gap-1.5 rounded-full bg-white px-3 py-1 text-xs font-semibold text-slate-800 ring-1 ring-inset ring-slate-200">
                    {activeRow.matched_relevant_ids.length}/{activeRow.expected_message_ids.length}{' '}
                    relevant caught &middot; {activeRow.false_positive_ids.length} noise
                  </span>
                )}
                <div className="mt-1 font-mono text-[11px] text-slate-500">
                  {selectedApproach === 'osp-gen1-batch' &&
                  activeRow.quote_chars_injected !== undefined &&
                  activeRow.quote_chars_injected < activeRow.chars_injected ? (
                    <>
                      Extracted {activeRow.quote_chars_injected.toLocaleString()} quote chars (
                      {activeRow.chars_injected.toLocaleString()} full-msg) /{' '}
                      {activeRow.board_chars_total.toLocaleString()} ({activeRow.noise_dropped_pct.toFixed(1)}% noise dropped)
                    </>
                  ) : (
                    <>
                      Injected {activeRow.chars_injected.toLocaleString()} /{' '}
                      {activeRow.board_chars_total.toLocaleString()} board chars (
                      {activeRow.noise_dropped_pct.toFixed(1)}% noise dropped)
                    </>
                  )}
                </div>
              </div>
            </div>

            <div className="mt-2.5 rounded-lg border border-slate-200/80 bg-white px-3 py-2 text-xs text-slate-600">
              <strong className="text-slate-800">Why this matters:</strong> {activeGold.rationale}
            </div>
          </div>

          {/* Board view filter pills */}
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="inline-flex rounded-lg border border-slate-200 bg-slate-100 p-0.5 text-xs">
              <button
                type="button"
                onClick={() => setBoardFilter('all')}
                className={`rounded-md px-2.5 py-1 font-medium transition ${
                  boardFilter === 'all'
                    ? 'bg-white text-slate-900 shadow-sm'
                    : 'text-slate-600 hover:text-slate-900'
                }`}
              >
                All 48 board posts
              </button>
              <button
                type="button"
                onClick={() => setBoardFilter('signal_and_decoys')}
                className={`rounded-md px-2.5 py-1 font-medium transition ${
                  boardFilter === 'signal_and_decoys'
                    ? 'bg-white text-slate-900 shadow-sm'
                    : 'text-slate-600 hover:text-slate-900'
                }`}
              >
                Relevant, decoys &amp; routed
              </button>
              <button
                type="button"
                onClick={() => setBoardFilter('routed')}
                className={`rounded-md px-2.5 py-1 font-medium transition ${
                  boardFilter === 'routed'
                    ? 'bg-white text-slate-900 shadow-sm'
                    : 'text-slate-600 hover:text-slate-900'
                }`}
              >
                Delivered feed ({activeRow.delivered_count})
              </button>
            </div>

            <div className="flex flex-wrap items-center gap-3 text-[11px] text-slate-500">
              <span className="inline-flex items-center gap-1">
                <span className="h-2.5 w-2.5 rounded-full bg-emerald-500" /> Relevant &amp; delivered
              </span>
              <span className="inline-flex items-center gap-1">
                <span className="h-2.5 w-2.5 rounded-full bg-amber-500" /> False alarm / decoy
              </span>
              <span className="inline-flex items-center gap-1">
                <span className="h-2.5 w-2.5 rounded-full bg-rose-500" /> Missed update
              </span>
            </div>
          </div>

          {/* Scrollable 48-message board */}
          <div className="max-h-[430px] space-y-2 overflow-y-auto rounded-xl border border-slate-200 bg-slate-50/50 p-3">
            {visibleMessages.length === 0 ? (
              <div className="flex flex-col items-center justify-center rounded-xl border border-dashed border-emerald-200 bg-emerald-50/40 px-6 py-10 text-center">
                <VolumeX className="h-7 w-7 text-emerald-600" />
                <p className="mt-2 text-sm font-bold text-emerald-950">
                  Zero posts delivered &mdash; {activeAgent.display_name} stays completely undisturbed
                </p>
                <p className="mt-1 max-w-md text-xs text-emerald-800">
                  {activeGold.expect_quiet
                    ? 'No board message affects this worker’s task, so its context window and KV cache remain untouched.'
                    : 'This approach delivered no messages for this worker — switch to "All 48 board posts" to see the missed cross-team updates.'}
                </p>
              </div>
            ) : (
              visibleMessages.map((msg) => {
                const isDelivered = deliveredSet.has(msg.id);
                const isExpected = expectedSet.has(msg.id);
                const isDecoy = decoySet.has(msg.id);
                const isMissed = isExpected && !isDelivered;
                const isFalseAlarm = isDelivered && !isExpected;
                const matchedKw = activeRow.matched_keywords?.[msg.id] ?? [];
                const msgSpans = activeRow.spans.filter((s) => s.source_id === msg.id && s.valid);
                const jevScore = activeRow.message_scores?.[msg.id];
                const jevThreshold = activeApproach.telemetry.routing_threshold ?? 0.5;

                let cardStyle =
                  'border-slate-200/70 bg-white/70 opacity-55 hover:opacity-90';
                if (isDelivered && isExpected) {
                  cardStyle = 'border-emerald-300 bg-white shadow-sm ring-1 ring-emerald-500/20';
                } else if (isFalseAlarm) {
                  cardStyle = 'border-amber-300 bg-amber-50/60 shadow-sm';
                } else if (isMissed) {
                  cardStyle = 'border-rose-300 bg-rose-50/60 shadow-sm';
                } else if (isDecoy) {
                  cardStyle = 'border-slate-200 bg-white/90 opacity-80';
                }

                return (
                  <div
                    key={msg.id}
                    className={`rounded-xl border px-3.5 py-2.5 transition ${cardStyle}`}
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
                        <span className="font-mono font-bold text-slate-700">#{msg.seq}</span>
                        <span className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-slate-600">
                          {msg.channel}
                        </span>
                        <span className="font-semibold text-slate-700">@{msg.author}</span>
                        <span className="text-slate-400">
                          {msg.timestamp.slice(11, 16)} UTC
                        </span>
                      </div>

                      <div className="flex flex-wrap items-center gap-1.5">
                        {isDelivered && isExpected && (
                          <span className="inline-flex items-center gap-1 rounded-full bg-emerald-100 px-2 py-0.5 text-[10px] font-bold text-emerald-800">
                            <CheckCircle2 className="h-3 w-3" />
                            Relevant update routed
                          </span>
                        )}
                        {isFalseAlarm && (
                          <span className="inline-flex items-center gap-1 rounded-full bg-amber-100 px-2 py-0.5 text-[10px] font-bold text-amber-900">
                            <AlertTriangle className="h-3 w-3" />
                            {isDecoy ? 'Decoy trap triggered' : 'Irrelevant post routed'}
                          </span>
                        )}
                        {isMissed && (
                          <span className="inline-flex items-center gap-1 rounded-full bg-rose-100 px-2 py-0.5 text-[10px] font-bold text-rose-800">
                            <XCircle className="h-3 w-3" />
                            Missed cross-team update
                          </span>
                        )}
                        {!isDelivered && isDecoy && (
                          <span className="rounded-full bg-slate-100 px-2 py-0.5 text-[10px] font-medium text-slate-600">
                            Decoy ignored
                          </span>
                        )}
                      </div>
                    </div>

                    <p className="mt-1.5 text-xs leading-relaxed text-slate-800">
                      {selectedApproach === 'osp-gen1-batch' && isDelivered ? (
                        <HighlightedMessageText message={msg} spans={msgSpans} />
                      ) : (
                        msg.text
                      )}
                    </p>

                    {selectedApproach === 'osp-gen1-batch' && msgSpans.length > 0 && (
                      <div className="mt-2 flex items-center gap-1.5 text-[11px] text-emerald-700">
                        <Quote className="h-3 w-3 shrink-0" />
                        <span>
                          Verified verbatim quote extracted ({msgSpans.reduce((acc, sp) => acc + sp.text.length, 0)} chars vs. {msg.text.length} full post)
                        </span>
                      </div>
                    )}

                    {selectedApproach === 'jev-classifier' && jevScore !== undefined && (
                      <div className="mt-2 flex flex-wrap items-center gap-2 text-[11px]">
                        <span
                          className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 font-mono font-semibold ${
                            jevScore >= jevThreshold
                              ? isExpected
                                ? 'bg-indigo-100 text-indigo-800'
                                : 'bg-amber-100 text-amber-900'
                              : 'bg-slate-100 text-slate-600'
                          }`}
                        >
                          <Gauge className="h-3 w-3" />
                          Jev relevance: {(jevScore * 100).toFixed(0)}%
                        </span>
                        <span className="text-slate-500">
                          {jevScore >= jevThreshold
                            ? `Whole post routed (≥ ${(jevThreshold * 100).toFixed(0)}% threshold)`
                            : `Ignored (< ${(jevThreshold * 100).toFixed(0)}% threshold)`}
                        </span>
                      </div>
                    )}

                    {selectedApproach === 'keyword-filter' && matchedKw.length > 0 && (
                      <div className="mt-2 flex flex-wrap items-center gap-1 text-[11px] text-amber-800">
                        <span>Matched keywords:</span>
                        {matchedKw.map((kw) => (
                          <span
                            key={kw}
                            className="rounded bg-amber-100 px-1.5 py-0.5 font-mono text-[10px] font-semibold"
                          >
                            {kw}
                          </span>
                        ))}
                      </div>
                    )}
                  </div>
                );
              })
            )}
          </div>
        </div>
      </div>
    </section>
  );
}
