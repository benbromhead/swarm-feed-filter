import { Radio, Sparkles, Database } from 'lucide-react';
import type { DataMode } from '../types';

interface HeaderProps {
  dataMode: DataMode;
  onChangeMode: (mode: DataMode) => void;
  generatedAtUtc: string;
}

export function Header({ dataMode, onChangeMode, generatedAtUtc }: HeaderProps) {
  const isLive = dataMode === 'live';

  return (
    <header className="sticky top-0 z-20 border-b border-slate-200 bg-white/95 backdrop-blur">
      <div className="mx-auto flex max-w-[1400px] flex-wrap items-center justify-between gap-4 px-5 py-3.5 sm:px-6">
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-emerald-600 text-white shadow-sm">
            <Radio className="h-5 w-5" />
          </div>
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h1 className="text-lg font-bold tracking-tight text-slate-900">
                Swarm Feed Filter
              </h1>
              <span
                className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-medium ${
                  isLive
                    ? 'bg-emerald-50 text-emerald-700 ring-1 ring-inset ring-emerald-200'
                    : 'bg-slate-100 text-slate-700 ring-1 ring-inset ring-slate-200'
                }`}
              >
                {isLive ? (
                  <>
                    <Sparkles className="h-3 w-3" />
                    Live osp-gen1 vs. Jev run
                  </>
                ) : (
                  <>
                    <Database className="h-3 w-3" />
                    Offline sample replay
                  </>
                )}
              </span>
            </div>
            <p className="text-xs text-slate-500">
              Personalized &ldquo;For You&rdquo; message-board feeds for multi-agent swarms &middot; 48 board posts &rarr; 8 specialist workers
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <div
            className="inline-flex rounded-lg border border-slate-200 bg-slate-100 p-0.5"
            role="tablist"
            aria-label="Select dataset source"
          >
            <button
              type="button"
              role="tab"
              aria-selected={isLive}
              onClick={() => onChangeMode('live')}
              className={`rounded-md px-3 py-1.5 text-xs font-semibold transition ${
                isLive
                  ? 'bg-white text-emerald-700 shadow-sm'
                  : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              Live osp-gen1 vs. Jev
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={!isLive}
              onClick={() => onChangeMode('fixture')}
              className={`rounded-md px-3 py-1.5 text-xs font-semibold transition ${
                !isLive
                  ? 'bg-white text-slate-900 shadow-sm'
                  : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              Offline sample data
            </button>
          </div>
          <span className="hidden text-[11px] text-slate-400 lg:inline">
            Captured {generatedAtUtc.replace('T', ' ').replace('Z', ' UTC')}
          </span>
        </div>
      </div>
    </header>
  );
}
