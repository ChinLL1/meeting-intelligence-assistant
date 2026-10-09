import { AlignLeft } from 'lucide-react';

export function SummaryPanel({ summary }: { summary: string }) {
  return (
    <section className="panel summary-panel">
      <div className="section-heading">
        <span className="section-heading__icon"><AlignLeft size={18} /></span>
        <div><p className="eyebrow">At a glance</p><h2>Meeting summary</h2></div>
      </div>
      <p className="summary-panel__text">{summary}</p>
    </section>
  );
}
