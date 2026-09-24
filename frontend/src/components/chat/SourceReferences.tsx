import { BookOpenText, ChevronRight } from 'lucide-react';
import type { SourceReference } from '../../domain/chat';

interface SourceReferencesProps {
  sources: SourceReference[];
  onSourceSelect: (source: SourceReference) => void;
}

export function SourceReferences({ sources, onSourceSelect }: SourceReferencesProps) {
  if (!sources.length) return null;
  return (
    <div className="sources">
      <p><BookOpenText size={14} /> Supporting sources <span>Provisional</span></p>
      {sources.map((source) => (
        <a
          className="source-card"
          href={`#turn-${source.turnStart}`}
          key={source.id}
          onClick={(event) => {
            event.preventDefault();
            onSourceSelect(source);
          }}
        >
          <span><strong>{source.label}</strong><small>{source.excerpt}</small></span>
          <ChevronRight size={16} aria-hidden="true" />
        </a>
      ))}
    </div>
  );
}
