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

export function MeetingDetailPage() {
  const { meetingId = '' } = useParams();
  const meetingService = useMeetingService();
  const [meeting, setMeeting] = useState<Meeting | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [loadKey, setLoadKey] = useState(0);
  const [highlightedRange, setHighlightedRange] = useState<{ start: number; end: number } | null>(null);
  const highlightTimer = useRef<number | null>(null);

  useEffect(() => {
    let active = true;
    setIsLoading(true);
    setError(null);
    meetingService.getMeeting(asMeetingId(meetingId))
      .then((result) => {
        if (!active) return;
        setMeeting(result);
        if (!result) setError('The requested meeting does not exist.');
      })
      .catch(() => active && setError('Meeting details could not be loaded.'))
      .finally(() => active && setIsLoading(false));
    return () => { active = false; };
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
        <PageState kind="processing" title="Meeting is being processed" description="The transcript is being prepared and insights will appear when processing is complete." />
      </div>
    );
  }

  if (meeting.status === 'failed') {
    return (
      <div className="page-stack page-stack--narrow">
        <Link className="back-link" to="/meetings"><ArrowLeft size={16} /> Back to meetings</Link>
        <PageState kind="error" icon={AlertTriangle} title="Processing failed" description={meeting.failureReason ?? 'This meeting could not be processed.'} action={<Link className="button button--primary" to="/meetings/new">Upload another transcript</Link>} />
      </div>
    );
  }

  return (
    <div className="page-stack meeting-detail">
      <Link className="back-link" to="/meetings"><ArrowLeft size={16} /> Back to meetings</Link>
      <header className="detail-header">
        <div>
          <div className="detail-header__status"><StatusBadge status={meeting.status} /><span>AI insights available</span></div>
          <h1>{meeting.title}</h1>
          <div className="detail-meta">
            <span className="detail-meta__item"><Calendar size={16} /><span><small>Date & time</small><strong>{formatMeetingDate(meeting.date)}</strong></span></span>
            <span className="detail-meta__item"><Clock3 size={16} /><span><small>Duration</small><strong>{meeting.durationMinutes ? `${meeting.durationMinutes} minutes` : 'Unavailable'}</strong></span></span>
            <span className="detail-meta__item"><Users size={16} /><span><small>Participants</small><strong>{meeting.participantCount ?? '—'}</strong></span></span>
            <span className="detail-meta__item"><FileText size={16} /><span><small>Transcript</small><strong>{meeting.fileName}</strong></span></span>
          </div>
        </div>
      </header>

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
