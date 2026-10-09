import { AlertTriangle, ArrowLeft, Calendar, Clock3, FileText, RefreshCw, Users } from 'lucide-react';
import { useEffect, useRef, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { ChatPanel } from '../components/chat/ChatPanel';
import { ActionItemsPanel } from '../components/meeting/ActionItemsPanel';
import { DecisionsPanel } from '../components/meeting/DecisionsPanel';
import { SummaryPanel } from '../components/meeting/SummaryPanel';
import { TopicsPanel } from '../components/meeting/TopicsPanel';
import { TranscriptSection } from '../components/meeting/TranscriptSection';
import { PageState } from '../components/ui/PageState';
import { StatusBadge } from '../components/ui/StatusBadge';
import type { SourceReference } from '../domain/chat';
import { asMeetingId, type Meeting } from '../domain/meeting';
import { useMeetingService } from '../services/ServiceProvider';
import { formatMeetingDate } from '../utils/format';
import { environment } from '../config/environment';
import { isAbortError } from '../services/ApiError';

function MeetingHeader({ meeting }: { meeting: Meeting }) {
  return (
    <header className="detail-header">
      <div>
        <div className="detail-header__status">
          <StatusBadge status={meeting.status} />
          <span>{meeting.status === 'processing' ? `Stage: ${meeting.stage}` : meeting.status === 'ready' ? 'AI insights available' : `Stopped during ${meeting.stage}`}</span>
        </div>
        <h1>{meeting.title}</h1>
        <div className="detail-meta">
          <span className="detail-meta__item"><Calendar size={16} /><span><small>Date & time</small><strong>{formatMeetingDate(meeting.date)}</strong></span></span>
          <span className="detail-meta__item"><Clock3 size={16} /><span><small>Duration</small><strong>{meeting.durationMinutes !== null ? `${meeting.durationMinutes} minutes` : 'Unavailable'}</strong></span></span>
          <span className="detail-meta__item"><Users size={16} /><span><small>Participants</small><strong>{meeting.participantCount ?? '—'}</strong></span></span>
          <span className="detail-meta__item"><FileText size={16} /><span><small>Transcript</small><strong>{meeting.fileName}</strong></span></span>
        </div>
      </div>
    </header>
  );
}

export function MeetingDetailPage() {
  const { meetingId = '' } = useParams();
  const meetingService = useMeetingService();
  const [meeting, setMeeting] = useState<Meeting | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [loadKey, setLoadKey] = useState(0);
  const [isRetrying, setIsRetrying] = useState(false);
  const [operationError, setOperationError] = useState<string | null>(null);
  const [highlightedRange, setHighlightedRange] = useState<{ start: number; end: number } | null>(null);
  const highlightTimer = useRef<number | null>(null);

  useEffect(() => {
    let active = true;
    let timer: number | null = null;
    const controller = new AbortController();
    setIsLoading(true);
    setError(null);
    setOperationError(null);
    const load = async () => {
      try {
        const result = await meetingService.getMeeting(asMeetingId(meetingId), { signal: controller.signal });
        if (!active) return;
        setMeeting(result);
        setIsLoading(false);
        if (!result) {
          setError('The requested meeting does not exist.');
        } else if (result.status === 'processing') {
          timer = window.setTimeout(load, environment.pollingIntervalMs);
        }
      } catch (loadError) {
        if (active && !isAbortError(loadError)) {
          setError(loadError instanceof Error ? loadError.message : 'Meeting details could not be loaded.');
          setIsLoading(false);
        }
      }
    };
    void load();
    return () => {
      active = false;
      controller.abort();
      if (timer !== null) window.clearTimeout(timer);
    };
  }, [meetingId, meetingService, loadKey]);

  useEffect(() => () => {
    if (highlightTimer.current !== null) window.clearTimeout(highlightTimer.current);
  }, []);

  const viewSource = (source: SourceReference) => {
    if (source.meetingId !== asMeetingId(meetingId)) return;

    setHighlightedRange({ start: source.turnStart, end: source.turnEnd });
    if (highlightTimer.current !== null) window.clearTimeout(highlightTimer.current);

    window.requestAnimationFrame(() => {
      document.getElementById(`turn-${source.turnStart}`)?.scrollIntoView({
        behavior: 'smooth',
        block: 'center',
      });
    });

    highlightTimer.current = window.setTimeout(() => {
      setHighlightedRange(null);
      highlightTimer.current = null;
    }, 2400);
  };

  const retryProcessing = async () => {
    if (!meeting) return;
    setIsRetrying(true);
    setOperationError(null);
    try {
      const processingMeeting = await meetingService.reprocessMeeting(meeting.id);
      setMeeting(processingMeeting);
      setLoadKey((key) => key + 1);
    } catch (retryError) {
      setOperationError(retryError instanceof Error ? retryError.message : 'Processing could not be restarted.');
    } finally {
      setIsRetrying(false);
    }
  };

  if (isLoading) {
    return <PageState kind="loading" title="Loading meeting" description="Retrieving transcript and insights…" />;
  }

  if (error || !meeting) {
    return (
      <PageState
        kind="error"
        title="Meeting unavailable"
        description={error ?? 'The requested meeting could not be found.'}
        action={<div className="button-row"><Link className="button button--secondary" to="/meetings">Back to meetings</Link><button className="button button--ghost" onClick={() => setLoadKey((key) => key + 1)}><RefreshCw size={16} /> Retry</button></div>}
      />
    );
  }

  if (meeting.status === 'processing') {
    return (
      <div className="page-stack page-stack--narrow">
        <Link className="back-link" to="/meetings"><ArrowLeft size={16} /> Back to meetings</Link>
        <MeetingHeader meeting={meeting} />
        <PageState kind="processing" title="Meeting is being processed" description={`Current stage: ${meeting.stage}. Insights will appear when processing is complete.`} />
      </div>
    );
  }

  if (meeting.status === 'failed') {
    return (
      <div className="page-stack page-stack--narrow">
        <Link className="back-link" to="/meetings"><ArrowLeft size={16} /> Back to meetings</Link>
        <MeetingHeader meeting={meeting} />
        <PageState
          kind="error"
          icon={AlertTriangle}
          title="Processing failed"
          description={operationError ?? meeting.failureReason ?? 'This meeting could not be processed.'}
          action={<button className="button button--primary" disabled={isRetrying} onClick={retryProcessing} type="button"><RefreshCw className={isRetrying ? 'spin' : ''} size={16} /> {isRetrying ? 'Retrying…' : 'Retry processing'}</button>}
        />
      </div>
    );
  }

  return (
    <div className="page-stack meeting-detail">
      <Link className="back-link" to="/meetings"><ArrowLeft size={16} /> Back to meetings</Link>
      <MeetingHeader meeting={meeting} />

      <div className="detail-grid">
        <div className="detail-main">
          <SummaryPanel summary={meeting.summary} />
          <TopicsPanel topics={meeting.topics} />
          <div className="insights-grid">
            <ActionItemsPanel
              items={meeting.actionItems}
              onSourceSelect={viewSource}
              sourceMappings={meeting.mockSourceMappings?.actionItems}
            />
            <DecisionsPanel
              decisions={meeting.decisions}
              onSourceSelect={viewSource}
              sourceMappings={meeting.mockSourceMappings?.decisions}
            />
          </div>
          <TranscriptSection highlightedRange={highlightedRange} turns={meeting.transcript} />
        </div>
        <aside className="detail-aside">
          <ChatPanel meetingId={meeting.id} onSourceSelect={viewSource} />
        </aside>
      </div>
    </div>
  );
}
