import boardRaw from '../../../fixtures/board_messages.json';
import agentsRaw from '../../../fixtures/agents.json';
import goldRaw from '../../../fixtures/gold_labels.json';
import liveReportRaw from '../../../examples/live_osp_gen1_report.json';
import fixtureReportRaw from '../../../examples/fixture_replay_report.json';
import type {
  ApproachKey,
  BoardMessage,
  GoldLabel,
  SwarmAgent,
  SwarmFeedReport,
} from '../types';

export const BOARD_MESSAGES: BoardMessage[] = boardRaw.messages as BoardMessage[];
export const SWARM_AGENTS: SwarmAgent[] = agentsRaw.agents as SwarmAgent[];
export const GOLD_LABELS: Record<string, GoldLabel> = goldRaw.labels as Record<
  string,
  GoldLabel
>;

export const LIVE_REPORT: SwarmFeedReport = liveReportRaw as unknown as SwarmFeedReport;
export const FIXTURE_REPORT: SwarmFeedReport =
  fixtureReportRaw as unknown as SwarmFeedReport;

export const APPROACH_META: Record<
  ApproachKey,
  {
    name: string;
    shortName: string;
    subtitle: string;
    whatItSends: string;
    strengthNote: string;
    accentColor: string;
    chartColor: string;
  }
> = {
  'mentions-only': {
    name: 'Mentions only',
    shortName: 'Mentions',
    subtitle: '@name pull',
    whatItSends: 'Only posts that explicitly @mention the worker by handle.',
    strengthNote: 'Stays quiet, but misses almost every cross-team update.',
    accentColor: 'text-slate-700',
    chartColor: '#64748b',
  },
  'broadcast-all': {
    name: 'Broadcast all posts',
    shortName: 'Broadcast',
    subtitle: 'Full board dump',
    whatItSends: 'Dumps all 48 board messages into every worker prompt.',
    strengthNote: 'Never misses an update, but floods every context window with noise.',
    accentColor: 'text-rose-700',
    chartColor: '#e11d48',
  },
  'keyword-filter': {
    name: 'Local keyword filter',
    shortName: 'Keywords',
    subtitle: 'Task & path match',
    whatItSends: 'Any post matching words from the worker task or owned file paths.',
    strengthNote: 'Fooled by shared buzzwords (timeout, token, schema, SVG) and wakes quiet workers.',
    accentColor: 'text-amber-700',
    chartColor: '#d97706',
  },
  'jev-classifier': {
    name: 'Jev per-message classifier',
    shortName: 'Jev (48 calls)',
    subtitle: 'typesafe/jev-1.14 · 48 calls',
    whatItSends: 'Scores each board post against all 8 workers (48 calls) and routes whole messages above 50%.',
    strengthNote: 'Strong semantic filtering with 0 decoy traps, at 48× the API calls and ~11.5× the cost.',
    accentColor: 'text-indigo-700',
    chartColor: '#4f46e5',
  },
  'osp-gen1-batch': {
    name: 'osp-gen1 shared-board feed',
    shortName: 'osp-gen1 (1 call)',
    subtitle: 'osp-gen1 · 1 batch call',
    whatItSends: 'Reads the full board once and extracts only verified, verbatim task-relevant quotes.',
    strengthNote: 'Catches every update, drops 100% of noise, leaves quiet workers undisturbed, at 1 call.',
    accentColor: 'text-emerald-700',
    chartColor: '#059669',
  },
};

export function formatBoardSourceText(msg: BoardMessage): string {
  return `[#${msg.seq} ${msg.channel} @${msg.author}] ${msg.text}`;
}
