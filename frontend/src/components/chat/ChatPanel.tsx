import { Bot, CornerDownLeft, LoaderCircle, MessageCircle, Send, UserRound } from 'lucide-react';
import { type FormEvent, useEffect, useRef, useState } from 'react';
import type { ChatMessage, SourceReference } from '../../domain/chat';
import type { MeetingId } from '../../domain/meeting';
import { useMeetingService } from '../../services/ServiceProvider';
import { ApiError, isAbortError } from '../../services/ApiError';
import { useAuth } from '../../auth/AuthProvider';
import { formatMessageTime } from '../../utils/format';
import { SourceReferences } from './SourceReferences';

interface ChatPanelProps {
  meetingId: MeetingId;
  onSourceSelect: (source: SourceReference) => void;
}

export function ChatPanel({ meetingId, onSourceSelect }: ChatPanelProps) {
  const meetingService = useMeetingService();
  const { isMockMode } = useAuth();
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState('');
  const [isLoading, setIsLoading] = useState(true);
  const [isSending, setIsSending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const bottomRef = useRef<HTMLDivElement>(null);
  const sendControllerRef = useRef<AbortController | null>(null);
  const requestScopeRef = useRef(0);
  const currentMeetingIdRef = useRef(meetingId);
  currentMeetingIdRef.current = meetingId;

  useEffect(() => {
    const requestScope = ++requestScopeRef.current;
    let active = true;
    const controller = new AbortController();
    sendControllerRef.current?.abort();
    sendControllerRef.current = null;
    setMessages([]);
    setInput('');
    setIsLoading(true);
    setIsSending(false);
    setError(null);
    meetingService.getChatHistory(meetingId, { signal: controller.signal })
      .then((history) => {
        if (active && requestScopeRef.current === requestScope) setMessages(history);
      })
      .catch((loadError) => {
        if (active && requestScopeRef.current === requestScope && !isAbortError(loadError)) {
          setError('Chat history could not be loaded.');
        }
      })
      .finally(() => {
        if (active && requestScopeRef.current === requestScope) setIsLoading(false);
      });
    return () => {
      active = false;
      requestScopeRef.current += 1;
      controller.abort();
      sendControllerRef.current?.abort();
      sendControllerRef.current = null;
    };
  }, [meetingId, meetingService]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
  }, [messages, isSending]);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    const content = input.trim();
    if (!content || isSending || isLoading) return;

    const requestMeetingId = meetingId;
    const requestScope = requestScopeRef.current;
    const controller = new AbortController();
    sendControllerRef.current?.abort();
    sendControllerRef.current = controller;

    const userMessage: ChatMessage = {
      id: `user-${Date.now()}`,
      role: 'user',
      content,
      createdAt: new Date().toISOString(),
      sources: null,
    };
    setMessages((current) => [...current, userMessage]);
    setInput('');
    setError(null);
    setIsSending(true);

    try {
      const response = await meetingService.sendChatMessage(
        requestMeetingId,
        content,
        { signal: controller.signal },
      );
      if (
        controller.signal.aborted
        || currentMeetingIdRef.current !== requestMeetingId
        || requestScopeRef.current !== requestScope
      ) return;
      setMessages((current) => [...current, response]);
    } catch (sendError) {
      if (
        isAbortError(sendError)
        || currentMeetingIdRef.current !== requestMeetingId
        || requestScopeRef.current !== requestScope
      ) return;
      setMessages((current) => current.filter((message) => message.id !== userMessage.id));
      setInput(content);
      if (sendError instanceof ApiError && sendError.status === 409) {
        setError('This meeting is not ready for questions yet.');
      } else if ((sendError instanceof ApiError && sendError.status >= 502) || sendError instanceof TypeError) {
        setError('The meeting assistant is temporarily unavailable. Your question was not saved; please try again.');
      } else {
        setError(sendError instanceof Error ? sendError.message : 'The assistant could not respond.');
      }
    } finally {
      if (
        currentMeetingIdRef.current === requestMeetingId
        && requestScopeRef.current === requestScope
      ) {
        if (sendControllerRef.current === controller) sendControllerRef.current = null;
        setIsSending(false);
      }
    }
  };

  return (
    <section className="panel chat-panel">
      <div className="chat-panel__header">
        <span className="section-heading__icon section-heading__icon--purple"><MessageCircle size={18} /></span>
        <div><p className="eyebrow">Ask this meeting</p><h2>Meeting assistant</h2></div>
        {isMockMode ? <span className="mock-label">Mock</span> : null}
      </div>

      <div className="chat-messages" aria-live="polite">
        {isLoading ? (
          <div className="chat-loading"><LoaderCircle className="spin" size={20} /> Loading conversation…</div>
        ) : messages.map((message) => (
          <div className={`chat-message chat-message--${message.role}`} key={message.id}>
            <div className="chat-message__avatar">
              {message.role === 'assistant' ? <Bot size={16} /> : <UserRound size={16} />}
            </div>
            <div className="chat-message__body">
              <div className="chat-message__meta">
                <strong>{message.role === 'assistant' ? 'Meeting assistant' : 'You'}</strong>
                <span>{formatMessageTime(message.createdAt)}</span>
              </div>
              <p>{message.content}</p>
              {message.sources ? (
                <SourceReferences sources={message.sources} onSourceSelect={onSourceSelect} />
              ) : null}
            </div>
          </div>
        ))}
        {isSending ? (
          <div className="chat-message chat-message--assistant">
            <div className="chat-message__avatar"><Bot size={16} /></div>
            <div className="typing-indicator" aria-label="Assistant is responding"><i /><i /><i /></div>
          </div>
        ) : null}
        <div ref={bottomRef} />
      </div>

      {error ? <p className="inline-error" role="alert">{error}</p> : null}
      <form className="chat-composer" onSubmit={submit}>
        <textarea
          aria-label="Ask about this meeting"
          disabled={isLoading}
          onChange={(event) => setInput(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === 'Enter' && !event.shiftKey) {
              event.preventDefault();
              event.currentTarget.form?.requestSubmit();
            }
          }}
          maxLength={2000}
          placeholder="Ask about decisions, tasks, or discussion…"
          rows={2}
          value={input}
        />
        <button className="send-button" disabled={!input.trim() || isSending || isLoading} type="submit" aria-label="Send message">
          <Send size={18} />
        </button>
      </form>
      <p className="chat-hint"><CornerDownLeft size={12} /> Enter to send · Shift + Enter for a new line</p>
    </section>
  );
}
