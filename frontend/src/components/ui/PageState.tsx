import type { LucideIcon } from 'lucide-react';
import { AlertTriangle, Inbox, LoaderCircle } from 'lucide-react';
import type { ReactNode } from 'react';

interface PageStateProps {
  kind: 'loading' | 'empty' | 'processing' | 'error';
  title: string;
  description: string;
  action?: ReactNode;
  icon?: LucideIcon;
}

export function PageState({ kind, title, description, action, icon }: PageStateProps) {
  const Icon = icon ?? (kind === 'loading' || kind === 'processing' ? LoaderCircle : kind === 'error' ? AlertTriangle : Inbox);
  return (
    <div className={`page-state page-state--${kind}`} role={kind === 'error' ? 'alert' : 'status'}>
      <div className="page-state__icon">
        <Icon className={kind === 'loading' || kind === 'processing' ? 'spin' : ''} aria-hidden="true" />
      </div>
      <h2>{title}</h2>
      <p>{description}</p>
      {action ? <div className="page-state__action">{action}</div> : null}
    </div>
  );
}
