import { Check, Circle, LoaderCircle } from 'lucide-react';
import type { ProcessingStage, UploadProgress } from '../../domain/meeting';

const stages: Array<{ id: ProcessingStage; label: string }> = [
  { id: 'uploading', label: 'Upload transcript' },
  { id: 'indexing', label: 'Prepare transcript' },
  { id: 'analysing', label: 'Generate insights' },
  { id: 'complete', label: 'Meeting ready' },
];

export function ProcessingTimeline({ state, isMock }: { state: UploadProgress; isMock: boolean }) {
  const activeIndex = stages.findIndex((stage) => stage.id === state.stage);
  return (
    <section className="processing-card" aria-live="polite">
      <div className="processing-card__top">
        <div><p className="eyebrow">{isMock ? 'Mock processing' : 'Processing meeting'}</p><h2>{state.message}</h2></div>
        <strong>{state.progress}%</strong>
      </div>
      <div className="progress-track"><span style={{ width: `${state.progress}%` }} /></div>
      <ol className="processing-steps">
        {stages.map((stage, index) => {
          const isComplete = index < activeIndex || state.stage === 'complete';
          const isActive = index === activeIndex && state.stage !== 'complete';
          return (
            <li className={isComplete ? 'is-complete' : isActive ? 'is-active' : ''} key={stage.id}>
              <span>{isComplete ? <Check size={15} /> : isActive ? <LoaderCircle className="spin" size={15} /> : <Circle size={12} />}</span>
              {stage.label}
            </li>
          );
        })}
      </ol>
      <p>You can keep this page open while the {isMock ? 'mocked ' : ''}workflow completes.</p>
    </section>
  );
}
