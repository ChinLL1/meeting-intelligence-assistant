import { BookOpenText, CalendarClock, CheckSquare2, UserRound } from 'lucide-react';
import type { SourceReference } from '../../domain/chat';
import type { ActionItem } from '../../domain/meeting';

interface ActionItemsPanelProps {
  items: ActionItem[];
  sourceMappings?: Record<number, SourceReference>;
  onSourceSelect?: (source: SourceReference) => void;
}

export function ActionItemsPanel({
  items,
  sourceMappings,
  onSourceSelect,
}: ActionItemsPanelProps) {
  return (
    <section className="panel">
      <div className="section-heading">
        <span className="section-heading__icon section-heading__icon--amber"><CheckSquare2 size={18} /></span>
        <div><p className="eyebrow">Follow-through</p><h2>Action items</h2></div>
        <span className="count-pill">{items.length}</span>
      </div>
      {items.length ? (
        <div className="item-list">
          {items.map((item, index) => (
            <article className="action-item" key={`${item.task}-${index}`}>
              <span className="action-item__check" aria-hidden="true" />
              <div className="action-item__content">
                <h3>{item.task}</h3>
                <div className="action-item__meta">
                  <span><UserRound size={14} /> {item.person || 'Unassigned'}</span>
                  <span><CalendarClock size={14} /> {item.deadline || 'No deadline'}</span>
                </div>
                {onSourceSelect ? (item.sources?.length ? item.sources : sourceMappings?.[index] ? [sourceMappings[index]] : []).map((source) => (
                  <button
                    className="view-source-link"
                    key={source.id}
                    onClick={() => onSourceSelect(source)}
                    style={{ marginRight: 12 }}
                    type="button"
                  >
                    <BookOpenText size={12} /> View source · {source.label}
                  </button>
                )) : null}
              </div>
            </article>
          ))}
        </div>
      ) : <p className="empty-copy">No action items were identified.</p>}
    </section>
  );
}
