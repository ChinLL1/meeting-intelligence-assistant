import { Tags } from 'lucide-react';

export function TopicsPanel({ topics }: { topics: string[] }) {
  return (
    <section className="panel">
      <div className="section-heading section-heading--compact">
        <span className="section-heading__icon"><Tags size={18} /></span>
        <div><p className="eyebrow">Themes</p><h2>Topics discussed</h2></div>
      </div>
      {topics.length ? (
        <div className="topic-list">{topics.map((topic) => <span className="topic-chip" key={topic}>{topic}</span>)}</div>
      ) : <p className="empty-copy">No topics were identified.</p>}
    </section>
  );
}
