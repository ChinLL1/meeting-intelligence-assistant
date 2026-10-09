import { BookOpenText, Gavel } from 'lucide-react';
import type { SourceReference } from '../../domain/chat';
import type { Decision } from '../../domain/meeting';

interface DecisionsPanelProps {
  decisions: Decision[];
  sourceMappings?: Record<number, SourceReference>;
  onSourceSelect?: (source: SourceReference) => void;
}

export function DecisionsPanel({
  decisions,
  sourceMappings,
  onSourceSelect,
}: DecisionsPanelProps) {
  return (
    <section className="panel">
      <div className="section-heading">
        <span className="section-heading__icon section-heading__icon--purple"><Gavel size={18} /></span>
        <div><p className="eyebrow">Outcomes</p><h2>Decisions</h2></div>
        <span className="count-pill">{decisions.length}</span>
      </div>
      {decisions.length ? (
        <ol className="decision-list">
          {decisions.map((item, index) => (
            <li key={`${item.decision}-${index}`}>
              <span className="decision-list__number">{String(index + 1).padStart(2, '0')}</span>
              <div>
                <p>{item.decision}</p>
                {sourceMappings?.[index] && onSourceSelect ? (
                  <button
                    className="view-source-link"
                    onClick={() => onSourceSelect(sourceMappings[index])}
                    type="button"
                  >
                    <BookOpenText size={12} /> View source · {sourceMappings[index].label}
                  </button>
                ) : null}
              </div>
            </li>
          ))}
        </ol>
      ) : <p className="empty-copy">No decisions were identified.</p>}
    </section>
  );
}
