import type { ProvisionalInsightSourceMappings } from './chat';

declare const meetingIdBrand: unique symbol;

/** Opaque in the UI while the service-side identifier contract is being standardised. */
export type MeetingId = string & { readonly [meetingIdBrand]: 'MeetingId' };

export const asMeetingId = (value: string): MeetingId => value as MeetingId;

export type MeetingStatus = 'processing' | 'ready' | 'failed';

/** Confirmed AI Processing Service action-item shape. */
export interface ActionItem {
  person: string | null;
  task: string;
  deadline: string | null;
}

/** Confirmed AI Processing Service decision shape. */
export interface Decision {
  decision: string;
}

/** Confirmed Knowledge Assistant turn shape. */
export interface TranscriptTurn {
  index: number;
  speaker: string;
  content: string;
  start: number | null;
  end: number | null;
}

export interface MeetingListItem {
  id: MeetingId;
  title: string;
  date: string;
  status: MeetingStatus;
  durationMinutes: number | null;
  participantCount: number | null;
  failureReason?: string;
  /** Derived by the frontend service adapter; not a confirmed backend list contract. */
  insightCounts?: {
    actionItems: number;
    decisions: number;
  };
}

export interface Meeting extends MeetingListItem {
  fileName: string;
  summary: string;
  topics: string[];
  actionItems: ActionItem[];
  decisions: Decision[];
  transcript: TranscriptTurn[];
  /** Phase 1 mock data only; never treat this as an API response field. */
  mockSourceMappings?: ProvisionalInsightSourceMappings;
}

export interface CreateMeetingInput {
  title: string;
  file: File;
}

export type ProcessingStage = 'uploading' | 'indexing' | 'analysing' | 'complete';

export interface UploadProgress {
  stage: ProcessingStage;
  progress: number;
  message: string;
}
