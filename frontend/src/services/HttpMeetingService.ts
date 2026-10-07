import type { ChatMessage, SourceReference } from '../domain/chat';
import {
  asMeetingId,
  type CreateMeetingInput,
  type Meeting,
  type MeetingId,
  type MeetingListItem,
  type ProcessingStage,
  type UploadProgress,
} from '../domain/meeting';
import { environment } from '../config/environment';
import { ApiClient } from './ApiClient';
import { ApiError } from './ApiError';
import type {
  DownloadedMeetingFile,
  MeetingService,
  RequestOptions,
  UploadProgressListener,
} from './MeetingService';

type MeetingDto = Omit<Meeting, 'id'> & { id: string };
type MeetingListItemDto = Omit<MeetingListItem, 'id'> & { id: string };
type SourceReferenceDto = Omit<SourceReference, 'meetingId'> & { meetingId: string };
type ChatMessageDto = Omit<ChatMessage, 'sources'> & { sources: SourceReferenceDto[] | null };

const stageProgress: Record<ProcessingStage, UploadProgress> = {
  uploading: { stage: 'uploading', progress: 20, message: 'Uploading transcript' },
  indexing: { stage: 'indexing', progress: 50, message: 'Preparing transcript turns' },
  analysing: { stage: 'analysing', progress: 78, message: 'Generating meeting insights' },
  complete: { stage: 'complete', progress: 100, message: 'Meeting ready' },
};

function toMeetingListItem(item: MeetingListItemDto): MeetingListItem {
  return { ...item, id: asMeetingId(item.id) };
}

function toMeeting(item: MeetingDto): Meeting {
  return { ...item, id: asMeetingId(item.id) };
}

function toChatMessage(message: ChatMessageDto): ChatMessage {
  return {
    ...message,
    sources: message.sources?.map((source) => ({
      ...source,
      meetingId: asMeetingId(source.meetingId),
    })) ?? null,
  };
}

function wait(milliseconds: number, signal?: AbortSignal): Promise<void> {
  return new Promise((resolve, reject) => {
    if (signal?.aborted) {
      reject(new DOMException('The operation was aborted.', 'AbortError'));
      return;
    }
    const onAbort = () => {
      window.clearTimeout(timer);
      reject(new DOMException('The operation was aborted.', 'AbortError'));
    };
    const timer = window.setTimeout(() => {
      signal?.removeEventListener('abort', onAbort);
      resolve();
    }, milliseconds);
    signal?.addEventListener('abort', onAbort, { once: true });
  });
}

export class HttpMeetingService implements MeetingService {
  constructor(private readonly client: ApiClient) {}

  async listMeetings(options?: RequestOptions): Promise<MeetingListItem[]> {
    const response = await this.client.request<MeetingListItemDto[]>('/api/meetings', {
      signal: options?.signal,
    });
    return response.map(toMeetingListItem);
  }

  async getMeeting(id: MeetingId, options?: RequestOptions): Promise<Meeting | null> {
    try {
      const response = await this.client.request<MeetingDto>(`/api/meetings/${id}`, {
        signal: options?.signal,
      });
      return toMeeting(response);
    } catch (error) {
      if (error instanceof ApiError && error.status === 404) return null;
      throw error;
    }
  }

  async createMeeting(
    input: CreateMeetingInput,
    onProgress?: UploadProgressListener,
    options?: RequestOptions,
  ): Promise<Meeting> {
    const formData = new FormData();
    formData.append('title', input.title);
    formData.append('file', input.file);
    onProgress?.(stageProgress.uploading);

    const created = toMeeting(await this.client.request<MeetingDto>('/api/meetings', {
      method: 'POST',
      body: formData,
      signal: options?.signal,
    }));
    onProgress?.(stageProgress[created.stage]);

    let current = created;
    while (current.status === 'processing') {
      await wait(environment.pollingIntervalMs, options?.signal);
      const next = await this.getMeeting(current.id, options);
      if (!next) throw new ApiError('The uploaded meeting could not be found.', 404);
      current = next;
      onProgress?.(stageProgress[current.stage]);
    }
    return current;
  }

  async reprocessMeeting(id: MeetingId, options?: RequestOptions): Promise<Meeting> {
    const response = await this.client.request<MeetingDto>(`/api/meetings/${id}/reprocess`, {
      method: 'POST',
      signal: options?.signal,
    });
    return toMeeting(response);
  }

  deleteMeeting(id: MeetingId, options?: RequestOptions): Promise<void> {
    return this.client.request<void>(`/api/meetings/${id}`, {
      method: 'DELETE',
      signal: options?.signal,
    });
  }

  async downloadMeetingFile(id: MeetingId, options?: RequestOptions): Promise<DownloadedMeetingFile> {
    const response = await this.client.requestBlob(`/api/meetings/${id}/file`, {
      signal: options?.signal,
    });
    const disposition = response.headers.get('Content-Disposition') ?? '';
    const match = disposition.match(/filename="([^"]+)"/i);
    return { blob: await response.blob(), fileName: match?.[1] ?? 'meeting-transcript.vtt' };
  }

  async getChatHistory(meetingId: MeetingId, options?: RequestOptions): Promise<ChatMessage[]> {
    const response = await this.client.request<ChatMessageDto[]>(`/api/meetings/${meetingId}/chat`, {
      signal: options?.signal,
    });
    return response.map(toChatMessage);
  }

  async sendChatMessage(
    meetingId: MeetingId,
    message: string,
    options?: RequestOptions,
  ): Promise<ChatMessage> {
    const response = await this.client.request<ChatMessageDto>(`/api/meetings/${meetingId}/chat`, {
      method: 'POST',
      body: JSON.stringify({ message }),
      signal: options?.signal,
    });
    return toChatMessage(response);
  }
}
