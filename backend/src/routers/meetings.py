"""Transcript upload and meeting management. Every route needs a signed-in user and
only ever touches that user's meetings.

GET    /api/meetings                 list my meetings, newest first
POST   /api/meetings                 upload a transcript and start processing it
GET    /api/meetings/{id}            one meeting with summary, insights and transcript
DELETE /api/meetings/{id}            delete a meeting everywhere
POST   /api/meetings/{id}/reprocess  run the processing workflow again
GET    /api/meetings/{id}/file       download the original upload
"""

import io
import uuid
import zipfile
from pathlib import Path
from urllib.parse import quote
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Response, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from .. import models
from ..clients import AIProcessingClient, KnowledgeAssistantClient, UpstreamError, get_ai_client, get_kas_client
from ..config import settings
from ..deps import CurrentUser, DbSession, OwnedMeeting, get_session_factory, get_storage
from ..processing import process_meeting
from ..schemas import MeetingListItem, MeetingOut, meeting_list_item, meeting_out
from ..storage import LocalStorage

router = APIRouter(prefix="/api/meetings", tags=["Meetings"])

Storage = Annotated[LocalStorage, Depends(get_storage)]
Kas = Annotated[KnowledgeAssistantClient, Depends(get_kas_client)]
Ai = Annotated[AIProcessingClient, Depends(get_ai_client)]
SessionFactory = Annotated[sessionmaker, Depends(get_session_factory)]

# what the browser is told a downloaded file is, so it opens or saves it correctly
MEDIA_TYPES = {
    ".vtt": "text/vtt",
    ".txt": "text/plain",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}


def _check_contents(extension: str, data: bytes) -> None:
    """Reject a file the Knowledge Assistant Service could never read.

    These are the same first checks its parsers make (parsing/transcript.py, docx.py),
    done here so the user gets the error at once instead of as a failed meeting later.
    The full parse still happens in the Knowledge Assistant Service.
    """
    if extension == ".docx":
        # a .docx is a zip archive with the document text in word/document.xml
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                archive.getinfo("word/document.xml")
        except (zipfile.BadZipFile, KeyError):
            raise HTTPException(status_code=422, detail="File is not a valid .docx document") from None
    else:
        # every other allowed type is a text format; utf-8-sig also accepts a byte order mark
        try:
            data.decode("utf-8-sig")
        except UnicodeDecodeError:
            raise HTTPException(status_code=422, detail="File is not UTF-8 text") from None


@router.get("", response_model=list[MeetingListItem])
def list_meetings(user: CurrentUser, session: DbSession):
    meetings = session.scalars(
        select(models.Meeting).where(models.Meeting.user_id == user.id)
        .order_by(models.Meeting.created_at.desc(), models.Meeting.id.desc())
    )
    return [meeting_list_item(m) for m in meetings]


@router.post("", response_model=MeetingOut, status_code=202)
def create_meeting(
    title: Annotated[str, Form(min_length=1, max_length=200)],
    file: Annotated[UploadFile, File()],
    user: CurrentUser,
    session: DbSession,
    background: BackgroundTasks,
    storage: Storage,
    kas: Kas,
    ai: Ai,
    session_factory: SessionFactory,
):
    """Store the upload and return at once with status "processing".

    Indexing and analysis take a while, so they run after the response is sent; poll
    GET /api/meetings/{id} and watch `stage` and `status` to follow progress.
    """
    if not title.strip():
        raise HTTPException(status_code=422, detail="Title must not be blank")
    # Path(...).name drops any directory part a client put in the filename
    filename = Path(file.filename or "").name[:255]
    extension = Path(filename).suffix.lower()
    if extension not in settings.allowed_extensions:
        supported = ", ".join(settings.allowed_extensions)
        raise HTTPException(
            status_code=415,
            detail=f"Unsupported file type {extension or '(none)'}; supported: {supported}")
    # read one byte past the limit: enough to know it is too big without loading it all
    data = file.file.read(settings.max_upload_bytes + 1)
    if len(data) > settings.max_upload_bytes:
        raise HTTPException(
            status_code=413,
            detail=f"File is larger than {settings.max_upload_bytes // (1024 * 1024)} MB")
    if not data.strip():
        raise HTTPException(status_code=422, detail="File is empty")
    _check_contents(extension, data)

    # the key is generated here; the uploaded name never becomes part of a path
    storage_key = f"{user.id}/{uuid.uuid4().hex}{extension}"
    storage.save(storage_key, data)
    meeting = models.Meeting(
        user_id=user.id, title=title.strip(), filename=filename, storage_key=storage_key)
    session.add(meeting)
    session.commit()

    background.add_task(process_meeting, meeting.id, session_factory, storage, kas, ai)
    return meeting_out(meeting)


@router.get("/{meeting_id}", response_model=MeetingOut)
def get_meeting(meeting: OwnedMeeting):
    return meeting_out(meeting)


@router.post("/{meeting_id}/reprocess", response_model=MeetingOut, status_code=202)
def reprocess_meeting(
    meeting: OwnedMeeting,
    session: DbSession,
    background: BackgroundTasks,
    storage: Storage,
    kas: Kas,
    ai: Ai,
    session_factory: SessionFactory,
):
    """Retry a failed meeting, or regenerate a ready one, from the stored file."""
    if meeting.status == models.PROCESSING:
        raise HTTPException(status_code=409, detail="Meeting is already being processed")
    meeting.status = models.PROCESSING
    meeting.stage = models.UPLOADING
    meeting.failure_reason = None
    session.commit()

    background.add_task(process_meeting, meeting.id, session_factory, storage, kas, ai)
    return meeting_out(meeting)


@router.delete("/{meeting_id}", status_code=204)
def delete_meeting(meeting: OwnedMeeting, session: DbSession, storage: Storage, kas: Kas):
    """Delete the meeting's index, stored file and database rows."""
    if meeting.status == models.PROCESSING:
        # the background workflow would write the meeting back into the index
        raise HTTPException(status_code=409, detail="Meeting is still being processed")
    try:
        # the index goes first: if this fails nothing has been deleted and the user can
        # retry, rather than transcript text being left behind where they cannot see it
        kas.delete(meeting.id)
    except UpstreamError as error:
        raise HTTPException(status_code=502, detail=str(error)) from None
    storage_key = meeting.storage_key
    session.delete(meeting)
    session.commit()
    storage.delete(storage_key)


@router.get("/{meeting_id}/file")
def download_file(meeting: OwnedMeeting, storage: Storage):
    try:
        data = storage.read(meeting.storage_key)
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="Stored file is missing") from None
    return Response(
        content=data,
        media_type=MEDIA_TYPES.get(Path(meeting.filename).suffix.lower(), "application/octet-stream"),
        headers={"Content-Disposition": _content_disposition(meeting.filename)},
    )


def _content_disposition(filename: str) -> str:
    """Name the download after the upload, whatever characters that name contains.

    Headers can only hold Latin-1, so a name like "Sync – 12 Nov.docx" (en dash) or one
    in Chinese cannot go in as it is. Following RFC 6266, filename= gets a plain ASCII
    copy for old clients, and filename*= the exact name, percent-encoded as UTF-8, which
    every current browser uses instead.
    """
    # the name is user-supplied: anything that could end the quoted string becomes "_"
    ascii_name = "".join(c if " " <= c <= "~" and c not in '"\\' else "_" for c in filename)
    return f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(filename, safe='')}"
