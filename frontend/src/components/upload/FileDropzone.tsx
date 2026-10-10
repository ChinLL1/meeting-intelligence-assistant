import { FileCheck2, FileUp, X } from 'lucide-react';
import { type DragEvent, useRef, useState } from 'react';
import { TRANSCRIPT_EXTENSIONS } from '../../domain/meeting';

interface FileDropzoneProps {
  inputId?: string;
  file: File | null;
  error?: string;
  disabled?: boolean;
  onFileChange: (file: File | null) => void;
}

export function FileDropzone({
  inputId = 'meeting-transcript',
  file,
  error,
  disabled,
  onFileChange,
}: FileDropzoneProps) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [isDragging, setIsDragging] = useState(false);

  const handleDrop = (event: DragEvent<HTMLDivElement>) => {
    event.preventDefault();
    setIsDragging(false);
    if (!disabled) onFileChange(event.dataTransfer.files[0] ?? null);
  };

  if (file) {
    return (
      <div className={`selected-file${error ? ' selected-file--error' : ''}`}>
        <span className="selected-file__icon"><FileCheck2 size={24} /></span>
        <span><strong>{file.name}</strong><small>{Math.max(1, Math.round(file.size / 1024))} KB · Meeting transcript</small></span>
        <button type="button" onClick={() => onFileChange(null)} disabled={disabled} aria-label="Remove selected file"><X size={18} /></button>
        {error ? <p role="alert">{error}</p> : null}
      </div>
    );
  }

  return (
    <div
      className={`dropzone${isDragging ? ' dropzone--active' : ''}${error ? ' dropzone--error' : ''}`}
      aria-disabled={disabled}
      onClick={() => !disabled && inputRef.current?.click()}
      onDragEnter={(event) => { event.preventDefault(); setIsDragging(true); }}
      onDragLeave={() => setIsDragging(false)}
      onDragOver={(event) => event.preventDefault()}
      onDrop={handleDrop}
      role="button"
      tabIndex={disabled ? -1 : 0}
      onKeyDown={(event) => {
        if ((event.key === 'Enter' || event.key === ' ') && !disabled) inputRef.current?.click();
      }}
    >
      <input
        ref={inputRef}
        id={inputId}
        accept={TRANSCRIPT_EXTENSIONS.join(',')}
        disabled={disabled}
        onChange={(event) => onFileChange(event.target.files?.[0] ?? null)}
        type="file"
      />
      <span className="dropzone__icon"><FileUp size={28} /></span>
      <strong>Drop your transcript here</strong>
      <p>or <span>browse from your computer</span></p>
      <small>{TRANSCRIPT_EXTENSIONS.join(', ')} · up to 10 MB</small>
      {error ? <p className="field-error" role="alert">{error}</p> : null}
    </div>
  );
}
