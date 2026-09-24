import { ArrowLeft, ArrowRight, Info, ShieldCheck, Sparkles } from 'lucide-react';
import { type FormEvent, useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { FileDropzone } from '../components/upload/FileDropzone';
import { ProcessingTimeline } from '../components/upload/ProcessingTimeline';
import type { UploadProgress } from '../domain/meeting';
import { useMeetingService } from '../services/ServiceProvider';

export function NewMeetingPage() {
  const meetingService = useMeetingService();
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const isReplacement = searchParams.has('replace');
  const [title, setTitle] = useState('');
  const [file, setFile] = useState<File | null>(null);
  const [titleError, setTitleError] = useState<string | null>(null);
  const [fileError, setFileError] = useState<string | null>(null);
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [progress, setProgress] = useState<UploadProgress | null>(null);
  const isProcessing = progress !== null && progress.stage !== 'complete';

  const selectFile = (nextFile: File | null) => {
    setFile(nextFile);
    setFileError(null);
    if (!nextFile) return;
    if (!nextFile.name.toLowerCase().endsWith('.vtt')) {
      setFileError('Choose a WebVTT (.vtt) transcript. Other document formats are not supported yet.');
    } else if (nextFile.size === 0) {
      setFileError('This file is empty. Choose a transcript that contains meeting content.');
    }
  };

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    const cleanTitle = title.trim();
    const currentTitleError = cleanTitle ? null : 'Enter a title for this meeting.';
    const currentFileError = !file
      ? 'Choose a transcript to upload.'
      : !file.name.toLowerCase().endsWith('.vtt')
        ? 'Choose a WebVTT (.vtt) transcript.'
        : file.size === 0
          ? 'This file is empty.'
          : null;
    setTitleError(currentTitleError);
    setFileError(currentFileError);
    setSubmitError(null);
    if (currentTitleError || currentFileError || !file) return;

    try {
      const meeting = await meetingService.createMeeting(
        { title: cleanTitle, file },
        setProgress,
      );
      navigate(`/meetings/${meeting.id}`);
    } catch {
      setProgress(null);
      setSubmitError('The mocked upload could not be completed. Please try again.');
    }
  };

  return (
    <div className="page-stack page-stack--narrow">
      <Link className="back-link" to="/meetings"><ArrowLeft size={16} /> Back to meetings</Link>
      <section className="hero-row upload-hero">
        <div>
          <p className="eyebrow">{isReplacement ? 'Phase 1 · Mock replacement' : 'Create meeting'}</p>
          <h1>{isReplacement ? 'Replace the meeting transcript' : 'Turn conversation into clarity'}</h1>
          <p>Upload a transcript to prepare its summary, decisions, action items, and searchable source turns.</p>
        </div>
        <span className="hero-illustration"><Sparkles size={31} /></span>
      </section>

      <div className="upload-layout">
        <form className="panel upload-form" onSubmit={submit} noValidate>
          <div className="form-section">
            <div className="form-section__number">1</div>
            <div className="form-section__content">
              <label htmlFor="meeting-title">Meeting title</label>
              <p>Use a name that will be easy to recognise later.</p>
              <input
                id="meeting-title"
                className={titleError ? 'input-error' : ''}
                disabled={isProcessing}
                onChange={(event) => { setTitle(event.target.value); setTitleError(null); }}
                placeholder="e.g. Weekly product sync"
                value={title}
              />
              {titleError ? <span className="field-error" role="alert">{titleError}</span> : null}
            </div>
          </div>

          <div className="form-divider" />

          <div className="form-section">
            <div className="form-section__number">2</div>
            <div className="form-section__content">
              <label>Meeting transcript</label>
              <p>Phase 1 follows the currently confirmed KAS upload format.</p>
              <FileDropzone file={file} error={fileError ?? undefined} disabled={isProcessing} onFileChange={selectFile} />
            </div>
          </div>

          {submitError ? <p className="form-alert" role="alert">{submitError}</p> : null}
          {progress ? <ProcessingTimeline state={progress} /> : null}

          <div className="form-actions">
            <Link className="button button--ghost" to="/meetings">Cancel</Link>
            <button className="button button--primary" disabled={isProcessing} type="submit">
              {isProcessing ? 'Processing…' : isReplacement ? 'Replace and process' : 'Upload and process'} <ArrowRight size={17} />
            </button>
          </div>
        </form>

        <aside className="upload-aside">
          <section className="tip-card">
            <span><ShieldCheck size={21} /></span>
            <div><h2>Your transcript stays in the mock layer</h2><p>This phase does not send files to AI Processing or Knowledge Assistant services.</p></div>
          </section>
          <section className="info-card">
            <h2><Info size={17} /> Before uploading</h2>
            <ul>
              <li>Export the transcript as WebVTT (.vtt).</li>
              <li>Check that the file contains readable speech cues.</li>
              <li>Speaker names and timestamps improve the transcript view.</li>
            </ul>
          </section>
        </aside>
      </div>
    </div>
  );
}
