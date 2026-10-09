import { AlertCircle, CheckCircle2, LoaderCircle } from 'lucide-react';
import type { MeetingStatus } from '../../domain/meeting';

const statusContent = {
  processing: { label: 'Processing', Icon: LoaderCircle },
  ready: { label: 'Ready', Icon: CheckCircle2 },
  failed: { label: 'Failed', Icon: AlertCircle },
} satisfies Record<MeetingStatus, { label: string; Icon: typeof CheckCircle2 }>;

export function StatusBadge({ status }: { status: MeetingStatus }) {
  const { label, Icon } = statusContent[status];
  return (
    <span className={`status-badge status-badge--${status}`}>
      <Icon size={14} aria-hidden="true" className={status === 'processing' ? 'spin' : ''} />
      {label}
    </span>
  );
}
