import type { ChatMessage, SourceReference } from '../domain/chat';
import {
  asMeetingId,
  type CreateMeetingInput,
  type Meeting,
  type MeetingId,
  type MeetingListItem,
} from '../domain/meeting';
import { MOCK_CHAT_HISTORY, MOCK_MEETINGS } from '../mocks/meetingFixtures';
import type { MeetingService, UploadProgressListener } from './MeetingService';

const pause = (milliseconds: number) =>
  new Promise<void>((resolve) => window.setTimeout(resolve, milliseconds));

const copy = <T,>(value: T): T => structuredClone(value);

export class MockMeetingService implements MeetingService {
  private readonly meetings = copy(MOCK_MEETINGS);
  private readonly chatHistory = copy(MOCK_CHAT_HISTORY);

  async listMeetings(): Promise<MeetingListItem[]> {
    await pause(650);
    return this.meetings
      .map(({
        summary: _summary,
        topics: _topics,
        actionItems,
        decisions,
        transcript: _transcript,
        fileName: _fileName,
        mockSourceMappings: _mockSourceMappings,
        ...item
      }) => ({
        ...item,
        insightCounts: item.status === 'ready'
          ? { actionItems: actionItems.length, decisions: decisions.length }
          : undefined,
      }))
      .sort((a, b) => Date.parse(b.date) - Date.parse(a.date));
  }

  async getMeeting(id: MeetingId): Promise<Meeting | null> {
    await pause(500);
    const meeting = this.meetings.find((item) => item.id === id);
    return meeting ? copy(meeting) : null;
  }

  async createMeeting(
    input: CreateMeetingInput,
    onProgress?: UploadProgressListener,
  ): Promise<Meeting> {
    onProgress?.({ stage: 'uploading', progress: 18, message: 'Uploading transcript' });
    await pause(650);
    onProgress?.({ stage: 'indexing', progress: 48, message: 'Preparing transcript turns' });
    await pause(750);
    onProgress?.({ stage: 'analysing', progress: 76, message: 'Generating meeting insights' });
    await pause(900);

    const id = asMeetingId(`meeting-${Date.now()}`);
    const meeting: Meeting = {
      id,
      title: input.title.trim(),
      date: new Date().toISOString(),
      status: 'ready',
      durationMinutes: null,
      participantCount: null,
      fileName: input.file.name,
      summary:
        'This is a mocked Phase 1 analysis. When the backend workflow is available, this panel will display the generated meeting summary.',
      topics: ['Uploaded transcript', 'Mock processing'],
      actionItems: [],
      decisions: [],
      transcript: [
        {
          index: 0,
          speaker: 'Meeting participant',
          content:
            'The transcript was accepted by the mock service. Parsed turns will appear here when the integration contract is available.',
          start: 0,
          end: null,
        },
      ],
    };

    this.meetings.unshift(meeting);
    this.chatHistory[id] = [
      {
        id: `welcome-${id}`,
        role: 'assistant',
        content: 'Your mock meeting is ready. Ask a question to preview the chat experience.',
        createdAt: new Date().toISOString(),
      },
    ];
    onProgress?.({ stage: 'complete', progress: 100, message: 'Meeting ready' });
    await pause(300);
    return copy(meeting);
  }

  async getChatHistory(meetingId: MeetingId): Promise<ChatMessage[]> {
    await pause(300);
    return copy(this.chatHistory[meetingId] ?? []);
  }

  async sendChatMessage(meetingId: MeetingId, message: string): Promise<ChatMessage> {
    this.chatHistory[meetingId] = [
      ...(this.chatHistory[meetingId] ?? []),
      {
        id: `user-${Date.now()}`,
        role: 'user',
        content: message,
        createdAt: new Date().toISOString(),
      },
    ];
    await pause(850);
    const meeting = this.meetings.find((item) => item.id === meetingId);
    if (!meeting || meeting.status !== 'ready') {
      throw new Error('This meeting is not ready for questions.');
    }

    const lowerMessage = message.toLowerCase();
    let content =
      'Based on the mock meeting data, transcript search was prioritised and the team identified follow-up work for the next demonstration.';
    let turnStart = 1;
    let turnEnd = 2;

    if (lowerMessage.includes('action') || lowerMessage.includes('who')) {
      content =
        'Maya will finalise the upload experience by Thursday, and Daniel will prepare integration test transcripts by Friday.';
      turnStart = 3;
      turnEnd = 4;
    } else if (lowerMessage.includes('api') || lowerMessage.includes('format')) {
      content = 'The team decided to use the revised API response format for the upcoming sprint.';
      turnStart = 5;
      turnEnd = 5;
    }

    const availableTurns = meeting.transcript.filter(
      (turn) => turn.index >= turnStart && turn.index <= turnEnd,
    );
    const source: SourceReference | undefined = availableTurns.length
      ? {
          contract: 'provisional-frontend',
          id: `source-${Date.now()}`,
          meetingId,
          turnStart,
          turnEnd,
          label: turnStart === turnEnd ? `Turn ${turnStart + 1}` : `Turns ${turnStart + 1}–${turnEnd + 1}`,
          excerpt: availableTurns.map((turn) => turn.content).join(' '),
        }
      : undefined;

    const response: ChatMessage = {
      id: `assistant-${Date.now()}`,
      role: 'assistant',
      content,
      createdAt: new Date().toISOString(),
      sources: source ? [source] : [],
    };
    this.chatHistory[meetingId] = [...(this.chatHistory[meetingId] ?? []), response];
    return copy(response);
  }
}
