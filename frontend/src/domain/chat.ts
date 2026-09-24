import type { MeetingId } from './meeting';

export type ChatRole = 'user' | 'assistant';

/**
 * Frontend-only placeholder. This is deliberately not presented as a backend/KAS
 * contract and should be replaced once the team agrees on citation semantics.
 */
export interface SourceReference {
  contract: 'provisional-frontend';
  id: string;
  meetingId: MeetingId;
  turnStart: number;
  turnEnd: number;
  label: string;
  excerpt: string;
}

/**
 * Mock-only links between generated insight cards and transcript turns. These
 * mappings are not part of the AI Processing Service or KAS API contracts.
 */
export interface ProvisionalInsightSourceMappings {
  contract: 'provisional-frontend-mock';
  actionItems: Record<number, SourceReference>;
  decisions: Record<number, SourceReference>;
}

export interface ChatMessage {
  id: string;
  role: ChatRole;
  content: string;
  createdAt: string;
  sources?: SourceReference[];
}
