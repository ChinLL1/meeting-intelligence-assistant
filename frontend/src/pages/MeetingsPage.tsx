import { Plus, RefreshCw, Search, Sparkles } from 'lucide-react';
import { useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { MeetingCard } from '../components/meeting/MeetingCard';
import { PageState } from '../components/ui/PageState';
import type { MeetingId, MeetingListItem } from '../domain/meeting';
import { useMeetingService } from '../services/ServiceProvider';
import { environment } from '../config/environment';
import { isAbortError } from '../services/ApiError';

export function MeetingsPage() {
  const meetingService = useMeetingService();
  const [meetings, setMeetings] = useState<MeetingListItem[]>([]);
  const [query, setQuery] = useState('');
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [loadKey, setLoadKey] = useState(0);
  const [retryingId, setRetryingId] = useState<MeetingId | null>(null);

  useEffect(() => {
    let active = true;
    let timer: number | null = null;
    const controller = new AbortController();
    setIsLoading(true);
    setError(null);
    const load = async () => {
      try {
        const items = await meetingService.listMeetings({ signal: controller.signal });
        if (!active) return;
        setMeetings(items);
        setError(null);
        setIsLoading(false);
        if (items.some((meeting) => meeting.status === 'processing')) {
          timer = window.setTimeout(load, environment.pollingIntervalMs);
        }
      } catch (loadError) {
        if (active && !isAbortError(loadError)) {
          setError('Meetings could not be loaded. Please try again.');
          setIsLoading(false);
        }
      }
    };
    void load();
    return () => {
      active = false;
      controller.abort();
      if (timer !== null) window.clearTimeout(timer);
    };
  }, [meetingService, loadKey]);

  const retryMeeting = async (meeting: MeetingListItem) => {
    setRetryingId(meeting.id);
    setError(null);
    try {
      await meetingService.reprocessMeeting(meeting.id);
      setLoadKey((key) => key + 1);
    } catch (retryError) {
      setError(retryError instanceof Error ? retryError.message : 'Processing could not be restarted.');
    } finally {
      setRetryingId(null);
    }
  };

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
          {filteredMeetings.map((meeting) => (
            <MeetingCard
              meeting={meeting}
              isRetrying={retryingId === meeting.id}
              key={meeting.id}
              onRetry={retryMeeting}
            />
          ))}
        </div>
      )}
    </div>
  );
}
