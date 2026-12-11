import { useMemo, useState } from 'react';
import { FlaskConical, Search, Sparkles } from 'lucide-react';
import { BOARD_MESSAGES } from '../data/reportData';
import { runSandboxKeywordFilter } from '../engine/sandboxFilter';

const PRESET_TASKS = [
  {
    label: 'Mobile SVG Icons (Quiet Trap)',
    task: 'Export updated iOS and Android mobile app launcher icons and SVG vector drawables.',
    files: 'assets/app-icons/',
  },
  {
    label: 'Payment Webhook Timeout',
    task: 'Handle inbound payment webhook timeout, retry logic, and HMAC signature verification.',
    files: 'src/payments/webhook.py',
  },
  {
    label: 'TLS & Staging Infra',
    task: 'Verify staging wildcard TLS certificate renewal and CDN cache warmup rules.',
    files: 'infra/edge/tls.tf',
  },
];

export function TryItYourself() {
  const [taskText, setTaskText] = useState(PRESET_TASKS[0].task);
  const [filesText, setFilesText] = useState(PRESET_TASKS[0].files);

  const result = useMemo(
    () => runSandboxKeywordFilter(BOARD_MESSAGES, taskText, filesText),
    [taskText, filesText],
  );

  return (
    <section className="rounded-2xl border-2 border-dashed border-slate-300 bg-white p-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="space-y-1">
          <div className="inline-flex items-center gap-1.5 rounded-full bg-indigo-50 px-2.5 py-0.5 text-[11px] font-semibold text-indigo-700">
            <FlaskConical className="h-3.5 w-3.5" />
            Interactive Browser Sandbox (Local Keyword Filter)
          </div>
          <h2 className="text-base font-bold text-slate-900">
            Try It Yourself: Filter This 48-Message Board for Your Own Agent Task
          </h2>
          <p className="max-w-3xl text-xs text-slate-600">
            Type any custom worker task and file paths below to see what a local keyword filter
            pulls off this 48-post board in real time&mdash;and why shared buzzwords like{' '}
            <code className="font-mono">timeout</code>, <code className="font-mono">token</code>,{' '}
            <code className="font-mono">schema</code>, or <code className="font-mono">SVG</code>{' '}
            trigger false alarms without semantic filtering from <code className="font-mono">osp-gen1</code>.
          </p>
        </div>

        <div className="flex flex-wrap gap-1.5">
          {PRESET_TASKS.map((preset) => (
            <button
              key={preset.label}
              type="button"
              onClick={() => {
                setTaskText(preset.task);
                setFilesText(preset.files);
              }}
              className="rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1 text-xs font-medium text-slate-700 transition hover:border-indigo-300 hover:bg-indigo-50 hover:text-indigo-800"
            >
              {preset.label}
            </button>
          ))}
        </div>
      </div>

      <div className="mt-4 grid grid-cols-1 gap-4 lg:grid-cols-12">
        <div className="space-y-3 lg:col-span-5">
          <div>
            <label
              htmlFor="sandbox-task"
              className="block text-xs font-semibold text-slate-700"
            >
              Worker task description
            </label>
            <textarea
              id="sandbox-task"
              rows={3}
              value={taskText}
              onChange={(e) => setTaskText(e.target.value)}
              placeholder="Describe what your specialist worker agent is building..."
              className="mt-1 w-full rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-xs text-slate-900 focus:border-indigo-500 focus:bg-white focus:outline-none focus:ring-2 focus:ring-indigo-500/20"
            />
          </div>

          <div>
            <label
              htmlFor="sandbox-files"
              className="block text-xs font-semibold text-slate-700"
            >
              Owned file paths
            </label>
            <input
              id="sandbox-files"
              type="text"
              value={filesText}
              onChange={(e) => setFilesText(e.target.value)}
              placeholder="e.g. src/payments/webhook.py"
              className="mt-1 w-full rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 font-mono text-xs text-slate-900 focus:border-indigo-500 focus:bg-white focus:outline-none focus:ring-2 focus:ring-indigo-500/20"
            />
          </div>

          <div className="rounded-xl border border-slate-200 bg-slate-50 p-3">
            <div className="text-[11px] font-semibold text-slate-600">
              Extracted filter keywords ({result.keywords.length})
            </div>
            <div className="mt-1.5 flex flex-wrap gap-1">
              {result.keywords.length === 0 ? (
                <span className="text-xs text-slate-400">Type a task above to extract terms.</span>
              ) : (
                result.keywords.map((kw) => (
                  <span
                    key={kw}
                    className="rounded-md bg-white px-2 py-0.5 font-mono text-[11px] text-slate-700 ring-1 ring-inset ring-slate-200"
                  >
                    {kw}
                  </span>
                ))
              )}
            </div>
          </div>
        </div>

        <div className="space-y-2.5 lg:col-span-7">
          <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
            <div className="flex items-center gap-1.5 font-semibold text-slate-800">
              <Search className="h-3.5 w-3.5 text-indigo-600" />
              Matched {result.matches.length} of 48 board posts
            </div>
            <span className="font-mono text-[11px] text-slate-500">
              {result.charsInjected.toLocaleString()} / {result.totalBoardChars.toLocaleString()} chars injected
            </span>
          </div>

          <div className="max-h-[260px] space-y-2 overflow-y-auto rounded-xl border border-slate-200 bg-slate-50/70 p-3">
            {result.matches.length === 0 ? (
              <div className="flex flex-col items-center justify-center py-8 text-center text-xs text-slate-500">
                <Sparkles className="mb-1.5 h-5 w-5 text-slate-400" />
                No board posts matched those keywords.
              </div>
            ) : (
              result.matches.map(({ message, matchedTerms }) => (
                <div
                  key={message.id}
                  className="rounded-xl border border-slate-200 bg-white px-3.5 py-2.5 shadow-sm"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2 text-[11px]">
                    <div className="flex items-center gap-1.5">
                      <span className="font-mono font-bold text-slate-700">#{message.seq}</span>
                      <span className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-slate-600">
                        {message.channel}
                      </span>
                      <span className="font-semibold text-slate-700">@{message.author}</span>
                    </div>
                    <div className="flex flex-wrap gap-1">
                      {matchedTerms.map((t) => (
                        <span
                          key={t}
                          className="rounded bg-indigo-50 px-1.5 py-0.5 font-mono text-[10px] font-semibold text-indigo-700"
                        >
                          {t}
                        </span>
                      ))}
                    </div>
                  </div>
                  <p className="mt-1 text-xs leading-relaxed text-slate-700">{message.text}</p>
                </div>
              ))
            )}
          </div>
        </div>
      </div>
    </section>
  );
}
