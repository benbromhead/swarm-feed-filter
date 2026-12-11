import type { BoardMessage } from '../types';

const STOPWORDS = new Set([
  'a', 'an', 'and', 'are', 'as', 'at', 'be', 'by', 'for', 'from', 'has', 'have',
  'how', 'in', 'into', 'is', 'it', 'of', 'on', 'or', 'that', 'the', 'their',
  'this', 'to', 'under', 'with', 'src', 'app', 'py', 'tsx', 'ts', 'js', 'md',
  'sql', 'db', 'web', 'assets', 'all', 'new', 'implement', 'maintain', 'author',
  'update', 'updated', 'updating', 'write', 'export', 'compile', 'consuming',
  'explaining', 'handling', 'enable', 'invite', 'changes', 'change', 'notes',
  'customer', 'facing', 'public', 'internal', 'user', 'self', 'serve', 'full',
  'text', 'store', 'table', 'reporting', 'formatting', 'display', 'component',
  'teammates', 'verification', 'lookups', 'pipeline',
]);

function normalizeToken(word: string): string {
  const w = word.toLowerCase().replace(/^[_-]+|[_-]+$/g, '');
  if (w.length > 4 && w.endsWith('ies')) return `${w.slice(0, -3)}y`;
  if (w.length > 4 && w.endsWith('ing')) return w.slice(0, -3);
  if (w.length > 4 && w.endsWith('es') && !w.endsWith('ses') && !w.endsWith('ces')) {
    return w.slice(0, -2);
  }
  if (w.length > 3 && w.endsWith('s') && !w.endsWith('ss')) return w.slice(0, -1);
  return w;
}

export function extractKeywords(text: string): string[] {
  const seen = new Set<string>();
  const parts = text.toLowerCase().split(/[^a-z0-9]+/);
  for (const chunk of parts) {
    if (chunk.length < 3 || STOPWORDS.has(chunk)) continue;
    const norm = normalizeToken(chunk);
    if (norm.length >= 3 && !STOPWORDS.has(norm)) {
      seen.add(norm);
    }
  }
  return Array.from(seen).sort();
}

export interface SandboxMatch {
  message: BoardMessage;
  matchedTerms: string[];
  score: number;
}

export function runSandboxKeywordFilter(
  messages: BoardMessage[],
  taskText: string,
  ownedFilesText: string,
): { keywords: string[]; matches: SandboxMatch[]; charsInjected: number; totalBoardChars: number } {
  const keywords = extractKeywords(`${taskText} ${ownedFilesText}`);
  const kwSet = new Set(keywords);
  const matches: SandboxMatch[] = [];
  let totalBoardChars = 0;
  let charsInjected = 0;

  for (const msg of messages) {
    const formattedLen = `[#${msg.seq} ${msg.channel} @${msg.author}] ${msg.text}`.length;
    totalBoardChars += formattedLen;
    if (kwSet.size === 0) continue;

    const msgTerms = extractKeywords(`${msg.channel} ${msg.text}`);
    const overlap = msgTerms.filter((t) => kwSet.has(t));
    if (overlap.length > 0) {
      matches.push({
        message: msg,
        matchedTerms: overlap,
        score: overlap.length,
      });
      charsInjected += formattedLen;
    }
  }

  matches.sort((a, b) => b.score - a.score || a.message.seq - b.message.seq);
  return { keywords, matches, charsInjected, totalBoardChars };
}
