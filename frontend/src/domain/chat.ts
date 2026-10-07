import type { MeetingId } from './meeting';

export type ChatRole = 'user' | 'assistant';

/** Confirmed backend citation contract. Turn ranges are zero-based and inclusive. */
export interface SourceReference {
  id: string;
  meetingId: MeetingId;
  turnStart: number;
  turnEnd: number;
  label: string;
  excerpt: string;
}

/** Fixture-only marker. It never appears in a real backend response. */
export interface MockSourceReference extends SourceReference {
  sourceKind: 'mock-provisional';
}

/**
 * Mock-only links between generated insight cards and transcript turns. These
 * mappings are not part of the AI Processing Service or KAS API contracts.
 */
export interface ProvisionalInsightSourceMappings {
  actionItems: Record<number, MockSourceReference>;
  decisions: Record<number, MockSourceReference>;
}

export interface ChatMessage {
  id: string;
  role: ChatRole;
  content: string;
  createdAt: string;
  sources: SourceReference[] | null;
}
