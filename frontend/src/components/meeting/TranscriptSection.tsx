import { Clock3, ScrollText } from 'lucide-react';
import type { TranscriptTurn } from '../../domain/meeting';
import { formatTime } from '../../utils/format';

const speakerColour = (speaker: string) => {
  const palette = ['blue', 'purple', 'green', 'amber'];
  const score = [...speaker].reduce((sum, character) => sum + character.charCodeAt(0), 0);
  return palette[score % palette.length];
};

interface TranscriptSectionProps {
  turns: TranscriptTurn[];
  highlightedRange?: { start: number; end: number } | null;
}

export function TranscriptSection({ turns, highlightedRange }: TranscriptSectionProps) {
  return (
    <section className="panel transcript-panel" id="transcript">
      <div className="section-heading">
        <span className="section-heading__icon"><ScrollText size={18} /></span>
        <div><p className="eyebrow">Source record</p><h2>Transcript</h2></div>
        <span className="count-pill">{turns.length} turns</span>
      </div>
      {turns.length ? (
        <div className="transcript-list">
          {turns.map((turn) => (
            <article
              className={`transcript-turn${
                highlightedRange && turn.index >= highlightedRange.start && turn.index <= highlightedRange.end
                  ? ' transcript-turn--highlighted'
                  : ''
              }`}
              id={`turn-${turn.index}`}
              key={turn.index}
            >
              <div className={`speaker-avatar speaker-avatar--${speakerColour(turn.speaker)}`}>
                {turn.speaker.split(/\s+/).map((part) => part[0]).join('').slice(0, 2)}
              </div>
              <div className="transcript-turn__body">
                <div className="transcript-turn__meta">
                  <strong>{turn.speaker}</strong>
                  <a href={`#turn-${turn.index}`}><Clock3 size={13} /> {formatTime(turn.start)}</a>
                </div>
                <p>{turn.content}</p>
              </div>
            </article>
          ))}
        </div>
      ) : <p className="empty-copy">Transcript turns are not available.</p>}
    </section>
  );
}
