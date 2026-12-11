import { useState } from 'react';
import { ExternalLink } from 'lucide-react';
import { FIXTURE_REPORT, LIVE_REPORT } from './data/reportData';
import type { ApproachKey, DataMode } from './types';
import { Header } from './components/Header';
import { StoryAndComparison } from './components/StoryAndComparison';
import { OspGen1Performance } from './components/OspGen1Performance';
import { ChartsSection } from './components/ChartsSection';
import { AgentFeedExplorer } from './components/AgentFeedExplorer';
import { TryItYourself } from './components/TryItYourself';

export function App() {
  const [dataMode, setDataMode] = useState<DataMode>('live');
  const [selectedApproach, setSelectedApproach] = useState<ApproachKey>('osp-gen1-batch');
  const [selectedAgentId, setSelectedAgentId] = useState<string>('payments-worker');

  const activeReport = dataMode === 'live' ? LIVE_REPORT : FIXTURE_REPORT;
  const ospBatch =
    activeReport.approaches.find((a) => a.approach_id === 'osp-gen1-batch') ??
    activeReport.approaches[activeReport.approaches.length - 1];
  const jevReport =
    activeReport.approaches.find((a) => a.approach_id === 'jev-classifier') ?? null;

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      <Header
        dataMode={dataMode}
        onChangeMode={setDataMode}
        generatedAtUtc={activeReport.generated_at_utc}
      />

      <main className="mx-auto max-w-[1400px] space-y-5 px-5 py-5 sm:px-6">
        <StoryAndComparison
          approaches={activeReport.approaches}
          selectedApproach={selectedApproach}
          onSelectApproach={setSelectedApproach}
        />

        <OspGen1Performance
          isLive={dataMode === 'live'}
          ospBatch={ospBatch}
          jevReport={jevReport}
          savings={activeReport.batch_savings}
          headToHead={activeReport.head_to_head}
        />

        <ChartsSection
          approaches={activeReport.approaches}
          savings={activeReport.batch_savings}
          headToHead={activeReport.head_to_head}
        />

        <AgentFeedExplorer
          approaches={activeReport.approaches}
          selectedApproach={selectedApproach}
          onSelectApproach={setSelectedApproach}
          selectedAgentId={selectedAgentId}
          onSelectAgent={setSelectedAgentId}
        />

        <TryItYourself />

        <footer className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-200 pt-4 pb-6 text-xs text-slate-500">
          <div>
            Synthetic 48-message board &amp; 8-worker fixture dedicated under CC0-1.0 &middot; Code
            licensed MIT.
          </div>
          <a
            href="https://x.com/IshaanGoyal05/status/2130821580427243916"
            target="_blank"
            rel="noreferrer"
            className="inline-flex items-center gap-1 font-medium text-slate-600 hover:text-emerald-700"
          >
            Inspired by multi-agent &ldquo;For You&rdquo; feed scaling discussion
            <ExternalLink className="h-3 w-3" />
          </a>
        </footer>
      </main>
    </div>
  );
}
