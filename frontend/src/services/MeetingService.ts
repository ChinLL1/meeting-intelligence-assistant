import type { ChatMessage } from '../domain/chat';
import type {
  CreateMeetingInput,
  Meeting,
  MeetingId,
  MeetingListItem,
  UploadProgress,
} from '../domain/meeting';

export type UploadProgressListener = (progress: UploadProgress) => void;

/** Stable UI boundary. A future HttpMeetingService will implement this interface. */
export interface MeetingService {
  listMeetings(): Promise<MeetingListItem[]>;
  getMeeting(id: MeetingId): Promise<Meeting | null>;
  createMeeting(
    input: CreateMeetingInput,
    onProgress?: UploadProgressListener,
  ): Promise<Meeting>;
  getChatHistory(meetingId: MeetingId): Promise<ChatMessage[]>;
  sendChatMessage(meetingId: MeetingId, message: string): Promise<ChatMessage>;
}
