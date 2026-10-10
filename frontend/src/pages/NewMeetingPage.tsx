import { ArrowLeft, ArrowRight, Info, ShieldCheck, Sparkles } from 'lucide-react';
import { type FormEvent, useEffect, useRef, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useAuth } from '../auth/AuthProvider';
import { FileDropzone } from '../components/upload/FileDropzone';
import { ProcessingTimeline } from '../components/upload/ProcessingTimeline';
import { isSupportedTranscript, TRANSCRIPT_EXTENSIONS, type UploadProgress } from '../domain/meeting';
import { useMeetingService } from '../services/ServiceProvider';
import { ApiError, isAbortError } from '../services/ApiError';

const MAX_FILE_BYTES = 10 * 1024 * 1024;
const SUPPORTED_FORMATS = TRANSCRIPT_EXTENSIONS.join(', ');

function uploadErrorMessage(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.status === 413) return 'This transcript is larger than 10 MB. Choose a smaller file.';
    // the backend's own message names the types it is configured to accept
    if (error.status === 415) return error.message || 'The backend does not accept this file type.';
    if (error.status === 422) return error.message || 'Check the meeting title and transcript, then try again.';
    return error.message;
  }
  return error instanceof Error ? error.message : 'The upload could not be completed. Please try again.';
}

export function NewMeetingPage() {
  const meetingService = useMeetingService();
  const { isMockMode } = useAuth();
  const navigate = useNavigate();
  const uploadController = useRef<AbortController | null>(null);
  const [title, setTitle] = useState('');
  const [file, setFile] = useState<File | null>(null);
  const [titleError, setTitleError] = useState<string | null>(null);
  const [fileError, setFileError] = useState<string | null>(null);
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [progress, setProgress] = useState<UploadProgress | null>(null);
  const isProcessing = progress !== null && progress.stage !== 'complete';

  useEffect(() => () => uploadController.current?.abort(), []);

  const selectFile = (nextFile: File | null) => {
    setFile(nextFile);
    setFileError(null);
    if (!nextFile) return;
    if (!isSupportedTranscript(nextFile.name)) {
      setFileError(`Choose a transcript in one of these formats: ${SUPPORTED_FORMATS}.`);
    } else if (nextFile.size === 0) {
      setFileError('This file is empty. Choose a transcript that contains meeting content.');
    } else if (nextFile.size > MAX_FILE_BYTES) {
      setFileError('This transcript is larger than 10 MB. Choose a smaller file.');
    }
  };

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    const cleanTitle = title.trim();
    const currentTitleError = !cleanTitle
      ? 'Enter a title for this meeting.'
      : cleanTitle.length > 200
        ? 'Meeting titles can contain at most 200 characters.'
        : null;
    const currentFileError = !file
      ? 'Choose a transcript to upload.'
      : !isSupportedTranscript(file.name)
        ? `Choose a transcript in one of these formats: ${SUPPORTED_FORMATS}.`
        : file.size === 0
          ? 'This file is empty.'
          : file.size > MAX_FILE_BYTES
            ? 'This transcript is larger than 10 MB.'
          : null;
    setTitleError(currentTitleError);
    setFileError(currentFileError);
    setSubmitError(null);
    if (currentTitleError || currentFileError || !file) return;

    uploadController.current?.abort();
    const controller = new AbortController();
    uploadController.current = controller;
    try {
      const meeting = await meetingService.createMeeting(
        { title: cleanTitle, file },
        setProgress,
        { signal: controller.signal },
      );
      navigate(`/meetings/${meeting.id}`);
    } catch (uploadError) {
      if (!isAbortError(uploadError)) {
        setProgress(null);
        setSubmitError(uploadErrorMessage(uploadError));
      }
    } finally {
      if (uploadController.current === controller) uploadController.current = null;
    }
  };

  return (
    <div className="page-stack page-stack--narrow">
      <Link className="back-link" to="/meetings"><ArrowLeft size={16} /> Back to meetings</Link>
      <section className="hero-row upload-hero">
        <div>
          <p className="eyebrow">{isMockMode ? 'Phase 1 · Mock upload' : 'Create meeting'}</p>
          <h1>Turn conversation into clarity</h1>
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
                maxLength={200}
                value={title}
              />
              {titleError ? <span className="field-error" role="alert">{titleError}</span> : null}
            </div>
          </div>

          <div className="form-divider" />

          <div className="form-section">
            <div className="form-section__number">2</div>
            <div className="form-section__content">
              <label htmlFor="meeting-transcript">Meeting transcript</label>
              <p>Upload the transcript exported from your meeting tool.</p>
              <FileDropzone inputId="meeting-transcript" file={file} error={fileError ?? undefined} disabled={isProcessing} onFileChange={selectFile} />
            </div>
          </div>

          {submitError ? <p className="form-alert" role="alert">{submitError}</p> : null}
          {progress ? <ProcessingTimeline isMock={isMockMode} state={progress} /> : null}

          <div className="form-actions">
            <Link className="button button--ghost" to="/meetings">Cancel</Link>
            <button className="button button--primary" disabled={isProcessing} type="submit">
              {isProcessing ? 'Processing…' : 'Upload and process'} <ArrowRight size={17} />
            </button>
          </div>
        </form>

        <aside className="upload-aside">
          <section className="tip-card">
            <span><ShieldCheck size={21} /></span>
            <div>
              <h2>{isMockMode ? 'Your transcript stays in the mock layer' : 'Upload through the secure backend'}</h2>
              <p>{isMockMode ? 'This mode does not send files to backend services.' : 'The browser sends the transcript only to the application backend, never directly to AI or KAS services.'}</p>
            </div>
          </section>
          <section className="info-card">
            <h2><Info size={17} /> Before uploading</h2>
            <ul>
              <li>Accepted formats: {SUPPORTED_FORMATS}.</li>
              <li>Keep the file at or below 10 MB.</li>
              <li>Check that the file contains readable speech cues.</li>
              <li>Speaker names and timestamps improve the transcript view.</li>
            </ul>
          </section>
        </aside>
      </div>
    </div>
  );
}
