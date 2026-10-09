import {
  ArrowUpRight,
  Calendar,
  CheckSquare2,
  Clock3,
  FileText,
  Gavel,
  RefreshCw,
  Users,
} from 'lucide-react';
import { Link } from 'react-router-dom';
import type { MeetingListItem } from '../../domain/meeting';
import { formatMeetingDate } from '../../utils/format';
import { StatusBadge } from '../ui/StatusBadge';

interface MeetingCardProps {
  meeting: MeetingListItem;
  isRetrying?: boolean;
  onRetry: (meeting: MeetingListItem) => void;
}

export function MeetingCard({ meeting, isRetrying, onRetry }: MeetingCardProps) {
  return (
    <article className="meeting-card">
      <div className="meeting-card__top">
        <div className="meeting-card__icon"><FileText size={21} aria-hidden="true" /></div>
        <StatusBadge status={meeting.status} />
      </div>
      <div className="meeting-card__body">
        <h2>{meeting.title}</h2>
        <p className="meeting-card__date"><Calendar size={15} /> {formatMeetingDate(meeting.date)}</p>
        <div className="meeting-card__meta">
          <span><Clock3 size={15} /> {meeting.durationMinutes !== null ? `${meeting.durationMinutes} min` : 'Duration pending'}</span>
          <span><Users size={15} /> {meeting.participantCount ?? '—'} participants</span>
        </div>
        {meeting.status === 'ready' && meeting.insightCounts ? (
          <div className="meeting-card__insights" aria-label="Generated insight counts">
            <span><CheckSquare2 size={14} /> {meeting.insightCounts.actionItems} actions</span>
            <span><Gavel size={14} /> {meeting.insightCounts.decisions} decisions</span>
          </div>
        ) : null}
        {meeting.status === 'failed' && meeting.failureReason ? (
          <p className="meeting-card__failure">{meeting.failureReason}</p>
        ) : null}
        {meeting.status === 'processing' ? (
          <p className="meeting-card__stage">Current stage: {meeting.stage}</p>
        ) : null}
      </div>
      {meeting.status === 'failed' ? (
        <div className="meeting-card__actions">
          <button className="button button--primary button--full" disabled={isRetrying} onClick={() => onRetry(meeting)} type="button">
            <RefreshCw className={isRetrying ? 'spin' : ''} size={15} aria-hidden="true" /> {isRetrying ? 'Retrying…' : 'Retry processing'}
          </button>
          <Link className="meeting-card__text-link" to={`/meetings/${meeting.id}`}>
            View failure details <ArrowUpRight size={14} aria-hidden="true" />
          </Link>
        </div>
      ) : (
        <Link className="button button--secondary button--full" to={`/meetings/${meeting.id}`}>
          Open meeting <ArrowUpRight size={16} aria-hidden="true" />
        </Link>
      )}
    </article>
  );
}
