import type { ProvisionalInsightSourceMappings, SourceReference } from './chat';

declare const meetingIdBrand: unique symbol;

/** Opaque in the UI while the service-side identifier contract is being standardised. */
export type MeetingId = string & { readonly [meetingIdBrand]: 'MeetingId' };

export const asMeetingId = (value: string): MeetingId => value as MeetingId;

/** Transcript formats the upload accepts. The backend's BACKEND_ALLOWED_EXTENSIONS must list the same. */
export const TRANSCRIPT_EXTENSIONS = ['.vtt', '.docx', '.txt'] as const;

export const isSupportedTranscript = (fileName: string): boolean =>
  TRANSCRIPT_EXTENSIONS.some((extension) => fileName.toLowerCase().endsWith(extension));

export type MeetingStatus = 'processing' | 'ready' | 'failed';
export type ProcessingStage = 'uploading' | 'indexing' | 'analysing' | 'complete';

export interface InsightCounts {
  actionItems: number;
  decisions: number;
}

/** Confirmed AI Processing Service action-item shape. */
export interface ActionItem {
  person: string | null;
  task: string;
  deadline: string | null;
  sources?: SourceReference[];
}

/** Confirmed AI Processing Service decision shape. */
export interface Decision {
  decision: string;
  sources?: SourceReference[];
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
  stage: ProcessingStage;
  durationMinutes: number | null;
  participantCount: number | null;
  failureReason: string | null;
  insightCounts: InsightCounts | null;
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

export interface UploadProgress {
  stage: ProcessingStage;
  progress: number;
  message: string;
}
