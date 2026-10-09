import type { ChatMessage } from '../domain/chat';
import type {
  CreateMeetingInput,
  Meeting,
  MeetingId,
  MeetingListItem,
  UploadProgress,
} from '../domain/meeting';

export type UploadProgressListener = (progress: UploadProgress) => void;

export interface RequestOptions {
  signal?: AbortSignal;
}

export interface DownloadedMeetingFile {
  blob: Blob;
  fileName: string;
}

/** Stable UI boundary shared by the mock and real HTTP adapters. */
export interface MeetingService {
  listMeetings(options?: RequestOptions): Promise<MeetingListItem[]>;
  getMeeting(id: MeetingId, options?: RequestOptions): Promise<Meeting | null>;
  createMeeting(
    input: CreateMeetingInput,
    onProgress?: UploadProgressListener,
    options?: RequestOptions,
  ): Promise<Meeting>;
  reprocessMeeting(id: MeetingId, options?: RequestOptions): Promise<Meeting>;
  deleteMeeting(id: MeetingId, options?: RequestOptions): Promise<void>;
  downloadMeetingFile(id: MeetingId, options?: RequestOptions): Promise<DownloadedMeetingFile>;
  getChatHistory(meetingId: MeetingId, options?: RequestOptions): Promise<ChatMessage[]>;
  sendChatMessage(
    meetingId: MeetingId,
    message: string,
    options?: RequestOptions,
  ): Promise<ChatMessage>;
}
