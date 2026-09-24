import { Plus, RefreshCw, Search, Sparkles } from 'lucide-react';
import { useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { MeetingCard } from '../components/meeting/MeetingCard';
import { PageState } from '../components/ui/PageState';
import type { MeetingListItem } from '../domain/meeting';
import { useMeetingService } from '../services/ServiceProvider';

export function MeetingsPage() {
  const meetingService = useMeetingService();
  const [meetings, setMeetings] = useState<MeetingListItem[]>([]);
  const [query, setQuery] = useState('');
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [loadKey, setLoadKey] = useState(0);

  useEffect(() => {
    let active = true;
    setIsLoading(true);
    setError(null);
    meetingService.listMeetings()
      .then((items) => active && setMeetings(items))
      .catch(() => active && setError('Meetings could not be loaded. Please try again.'))
      .finally(() => active && setIsLoading(false));
    return () => { active = false; };
  }, [meetingService, loadKey]);

  const filteredMeetings = useMemo(() => {
    const normalized = query.trim().toLowerCase();
    return normalized
      ? meetings.filter((meeting) => meeting.title.toLowerCase().includes(normalized))
      : meetings;
  }, [meetings, query]);

  const readyCount = meetings.filter((meeting) => meeting.status === 'ready').length;
  const processingCount = meetings.filter((meeting) => meeting.status === 'processing').length;
  const failedCount = meetings.filter((meeting) => meeting.status === 'failed').length;

  return (
    <div className="page-stack">
      <section className="hero-row">
        <div>
          <p className="eyebrow">Meeting workspace</p>
          <h1>Your meetings</h1>
          <p>Review key outcomes, revisit the transcript, and ask questions across every conversation.</p>
        </div>
        <Link className="button button--primary" to="/meetings/new"><Plus size={17} /> New meeting</Link>
      </section>

      <section className="overview-strip" aria-label="Meeting overview">
        <div className="overview-stat"><span className="overview-strip__icon"><Sparkles size={18} /></span><p><strong>{meetings.length}</strong><small>Total meetings</small></p></div>
        <div className="overview-stat"><span className="overview-stat__dot overview-stat__dot--ready" /><p><strong>{readyCount}</strong><small>Ready to review</small></p></div>
        <div className="overview-stat"><span className="overview-stat__dot overview-stat__dot--processing" /><p><strong>{processingCount}</strong><small>Currently processing</small></p></div>
        <div className="overview-stat"><span className="overview-stat__dot overview-stat__dot--failed" /><p><strong>{failedCount}</strong><small>Failed</small></p></div>
      </section>

      <div className="toolbar">
        <div><h2>Recent meetings</h2><p>All transcripts and generated insights</p></div>
        <label className="search-field">
          <Search size={17} aria-hidden="true" />
          <span className="sr-only">Search meetings</span>
          <input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Search meetings…" />
        </label>
      </div>

      {isLoading ? (
        <div className="meeting-grid" aria-label="Loading meetings">
          {[0, 1, 2].map((item) => <div className="meeting-card meeting-card--skeleton" key={item}><i /><i /><i /><i /></div>)}
        </div>
      ) : error ? (
        <PageState
          kind="error"
          title="Unable to load meetings"
          description={error}
          action={<button className="button button--secondary" onClick={() => setLoadKey((key) => key + 1)}><RefreshCw size={16} /> Try again</button>}
        />
      ) : filteredMeetings.length === 0 ? (
        <PageState
          kind="empty"
          title={query ? 'No matching meetings' : 'No meetings yet'}
          description={query ? 'Try a different search term.' : 'Upload your first transcript to start building meeting intelligence.'}
          action={query ? <button className="button button--secondary" onClick={() => setQuery('')}>Clear search</button> : <Link className="button button--primary" to="/meetings/new">Create meeting</Link>}
        />
      ) : (
        <div className="meeting-grid">
          {filteredMeetings.map((meeting) => <MeetingCard meeting={meeting} key={meeting.id} />)}
        </div>
      )}
    </div>
  );
}
