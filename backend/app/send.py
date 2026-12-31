"""Files in and out. Use ``receive`` for every upload and ``tracked`` with ``send`` for every download and document."""

from fastapi import APIRouter, Depends, HTTPException, UploadFile
from fastapi.responses import FileResponse, RedirectResponse
from sqlalchemy.orm import Session
from wekalp_core.common import CoreError
from wekalp_core.download import finish_download, list_downloads, open_download, start_download
from wekalp_core.files import DATA_TYPES, receive_upload
from wekalp_core.users import User

from . import settings
from .access import logged_in

api = APIRouter(prefix="/api")


def receive(upload: UploadFile, allowed_types=DATA_TYPES) -> str:
    """Takes a file the browser sent into the storage and gives its path there. Too large or a wrong type: refused in words.

    Without ``allowed_types`` only data files (CSV, Excel, Parquet). For documents pass ``core_settings().limits.document_types``.
    """
    try:
        return receive_upload(settings.core_settings(), upload.file, upload.filename or "", allowed_types)
    except CoreError as error:
        raise HTTPException(400, str(error))


def send(result):
    """``result`` is what core's ``download``, ``open_download`` or ``download_document`` returned. Works the same on every storage."""
    if result.local_file:  # local folder storage: the app sends the file itself
        return FileResponse(result.local_file, filename=result.file_name)
    return RedirectResponse(result.url)  # S3: a signed link that works for a few minutes


def tracked(user: User, title: str, make) -> dict:
    """Makes a download and puts it on the user's list in the menu, with its status. Every download goes through here.

    ``make(db)`` calls core's ``download`` or ``download_rows`` and returns the result. The screen's ``Download`` part
    then fetches the file by the id this returns.
    """
    with Session(settings.engine()) as db:
        download_id = start_download(db, user.user_name, title)
        db.commit()  # the list shows it as "preparing" while the file is made
        try:
            finish_download(db, download_id, make(db))
        except Exception as error:
            db.rollback()
            refusal = str(error) if isinstance(error, CoreError) else None
            finish_download(db, download_id, message=refusal)
            db.commit()
            if refusal:
                raise HTTPException(400, refusal)
            raise
        db.commit()
    return {"id": download_id}


@api.get("/downloads")
def downloads(user: User = Depends(logged_in)):
    """The user's own downloads, newest first, for as long as the files are kept."""
    with Session(settings.engine()) as db:
        return {"downloads": [{"id": one.id, "title": one.title, "status": one.status, "rows": one.row_count,
                               "message": one.message, "when": settings.utc(one.created_at)}
                              for one in list_downloads(db, settings.core_settings(), user.user_name)]}


@api.get("/downloads/{download_id}/file")
def download_file(download_id: int, user: User = Depends(logged_in)):
    with Session(settings.engine()) as db:
        try:
            return send(open_download(db, settings.core_settings(), download_id, user.user_name))
        except CoreError as error:
            raise HTTPException(404, str(error))
