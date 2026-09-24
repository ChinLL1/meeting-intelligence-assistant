import type { ChatMessage } from '../domain/chat';
import { asMeetingId, type Meeting } from '../domain/meeting';

export const MOCK_MEETINGS: Meeting[] = [
  {
    id: asMeetingId('sprint-planning-24'),
    title: 'Product Sprint Planning',
    date: '2026-09-22T10:00:00+08:00',
    status: 'ready',
    durationMinutes: 42,
    participantCount: 4,
    fileName: 'sprint-planning.vtt',
    summary:
      'The team reviewed the dashboard milestone and agreed to prioritise transcript search before the next demonstration. Maya will finalise the upload experience, while Daniel will prepare integration test transcripts by Friday. The team will use the revised API response format for the upcoming sprint.',
    topics: ['Dashboard milestone', 'Transcript search', 'API integration', 'Demo readiness'],
    actionItems: [
      {
        person: 'Maya',
        task: 'Finalise the meeting upload experience',
        deadline: 'Thursday',
      },
      {
        person: 'Daniel',
        task: 'Prepare integration test transcripts',
        deadline: 'Friday',
      },
      {
        person: null,
        task: 'Review accessibility across the meeting detail page',
        deadline: null,
      },
    ],
    decisions: [
      { decision: 'Transcript search will be prioritised before the next demonstration.' },
      { decision: 'The revised API response format will be used for the upcoming sprint.' },
    ],
    transcript: [
      {
        index: 0,
        speaker: 'Maya Chen',
        content: 'Let us start with the dashboard milestone. The meeting list and detail views are ready for review.',
        start: 4.2,
        end: 15.8,
      },
      {
        index: 1,
        speaker: 'Daniel Tan',
        content: 'The retrieval evaluation looks promising. I think transcript search should be our priority before the demonstration.',
        start: 16.1,
        end: 31.4,
      },
      {
        index: 2,
        speaker: 'Priya Nair',
        content: 'Agreed. We will prioritise transcript search, then connect the supporting references to the viewer.',
        start: 31.8,
        end: 43.6,
      },
      {
        index: 3,
        speaker: 'Maya Chen',
        content: 'I will finalise the upload experience by Thursday and make sure the validation states are clear.',
        start: 45.0,
        end: 57.3,
      },
      {
        index: 4,
        speaker: 'Daniel Tan',
        content: 'I will prepare the integration test transcripts by Friday, including a longer Teams export.',
        start: 58.0,
        end: 69.7,
      },
      {
        index: 5,
        speaker: 'Ethan Lim',
        content: 'For the upcoming sprint, we will use the revised API response format shared yesterday.',
        start: 70.3,
        end: 82.1,
      },
      {
        index: 6,
        speaker: 'Priya Nair',
        content: 'We should also review accessibility across the meeting detail page before handover.',
        start: 83.4,
        end: 94.0,
      },
    ],
    mockSourceMappings: {
      contract: 'provisional-frontend-mock',
      actionItems: {
        0: {
          contract: 'provisional-frontend',
          id: 'mock-action-upload',
          meetingId: asMeetingId('sprint-planning-24'),
          turnStart: 3,
          turnEnd: 3,
          label: 'Turn 4',
          excerpt: 'I will finalise the upload experience by Thursday…',
        },
        1: {
          contract: 'provisional-frontend',
          id: 'mock-action-tests',
          meetingId: asMeetingId('sprint-planning-24'),
          turnStart: 4,
          turnEnd: 4,
          label: 'Turn 5',
          excerpt: 'I will prepare the integration test transcripts by Friday…',
        },
        2: {
          contract: 'provisional-frontend',
          id: 'mock-action-accessibility',
          meetingId: asMeetingId('sprint-planning-24'),
          turnStart: 6,
          turnEnd: 6,
          label: 'Turn 7',
          excerpt: 'We should also review accessibility across the meeting detail page…',
        },
      },
      decisions: {
        0: {
          contract: 'provisional-frontend',
          id: 'mock-decision-search',
          meetingId: asMeetingId('sprint-planning-24'),
          turnStart: 1,
          turnEnd: 2,
          label: 'Turns 2–3',
          excerpt: 'We will prioritise transcript search…',
        },
        1: {
          contract: 'provisional-frontend',
          id: 'mock-decision-api',
          meetingId: asMeetingId('sprint-planning-24'),
          turnStart: 5,
          turnEnd: 5,
          label: 'Turn 6',
          excerpt: 'We will use the revised API response format…',
        },
      },
    },
  },
  {
    id: asMeetingId('research-sync-18'),
    title: 'Weekly Research Sync',
    date: '2026-09-24T14:30:00+08:00',
    status: 'processing',
    durationMinutes: 28,
    participantCount: 5,
    fileName: 'research-sync.vtt',
    summary: '',
    topics: [],
    actionItems: [],
    decisions: [],
    transcript: [],
  },
  {
    id: asMeetingId('architecture-review-07'),
    title: 'Architecture Review',
    date: '2026-09-20T09:00:00+08:00',
    status: 'failed',
    durationMinutes: null,
    participantCount: null,
    fileName: 'architecture-review.vtt',
    failureReason: 'The uploaded transcript did not contain readable speech cues.',
    summary: '',
    topics: [],
    actionItems: [],
    decisions: [],
    transcript: [],
  },
];

export const MOCK_CHAT_HISTORY: Record<string, ChatMessage[]> = {
  'sprint-planning-24': [
    {
      id: 'chat-welcome',
      role: 'assistant',
      content:
        'I can help you explore this meeting. Ask about decisions, assigned work, or a specific part of the discussion.',
      createdAt: '2026-09-22T10:45:00+08:00',
    },
    {
      id: 'chat-user-1',
      role: 'user',
      content: 'What did the team decide to prioritise?',
      createdAt: '2026-09-22T10:46:00+08:00',
    },
    {
      id: 'chat-assistant-1',
      role: 'assistant',
      content:
        'The team agreed to prioritise transcript search before the next demonstration, followed by connecting supporting references to the transcript viewer.',
      createdAt: '2026-09-22T10:46:04+08:00',
      sources: [
        {
          contract: 'provisional-frontend',
          id: 'source-priority',
          meetingId: asMeetingId('sprint-planning-24'),
          turnStart: 1,
          turnEnd: 2,
          label: 'Turns 2–3',
          excerpt: 'We will prioritise transcript search, then connect the supporting references…',
        },
      ],
    },
  ],
};
