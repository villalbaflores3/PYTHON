from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseUpload

FOLDER_MIME = "application/vnd.google-apps.folder"


def service_from_session(session):
    credentials = Credentials(**session["credentials"])
    return build("drive", "v3", credentials=credentials, cache_discovery=False)


def _escape(value):
    return value.replace("\\", "\\\\").replace("'", "\\'")


def list_client_folders(service, root_folder_id):
    query = (
        f"'{_escape(root_folder_id)}' in parents and "
        f"mimeType = '{FOLDER_MIME}' and trashed = false"
    )
    folders, page_token = [], None
    while True:
        result = service.files().list(
            q=query,
            fields="nextPageToken, files(id,name)",
            orderBy="name_natural",
            pageSize=1000,
            pageToken=page_token,
            supportsAllDrives=True,
            includeItemsFromAllDrives=True,
        ).execute()
        folders.extend(result.get("files", []))
        page_token = result.get("nextPageToken")
        if not page_token:
            return folders


def list_documents(service, folder_id):
    query = f"'{_escape(folder_id)}' in parents and trashed = false"
    result = service.files().list(
        q=query,
        fields="files(id,name,mimeType,size,modifiedTime,webViewLink,thumbnailLink,iconLink,capabilities(canTrash))",
        orderBy="folder,name_natural",
        pageSize=1000,
        supportsAllDrives=True,
        includeItemsFromAllDrives=True,
    ).execute()
    return result.get("files", [])


def create_client_folder(service, root_folder_id, name):
    metadata = {"name": name, "mimeType": FOLDER_MIME, "parents": [root_folder_id]}
    return service.files().create(
        body=metadata, fields="id,name", supportsAllDrives=True
    ).execute()


def upload_document(service, folder_id, file_storage):
    media = MediaIoBaseUpload(
        file_storage.stream,
        mimetype=file_storage.mimetype or "application/octet-stream",
        resumable=False,
    )
    return service.files().create(
        body={"name": file_storage.filename, "parents": [folder_id]},
        media_body=media,
        fields="id,name,mimeType,size,modifiedTime,webViewLink",
        supportsAllDrives=True,
    ).execute()


def trash_document(service, folder_id, file_id):
    item = service.files().get(
        fileId=file_id,
        fields="id,name,parents,mimeType,capabilities(canTrash)",
        supportsAllDrives=True,
    ).execute()
    if folder_id not in item.get("parents", []):
        raise ValueError("El documento no pertenece a este expediente")
    if not item.get("capabilities", {}).get("canTrash", False):
        raise PermissionError("Tu cuenta no tiene permiso para enviar este documento a la papelera")
    service.files().update(
        fileId=file_id, body={"trashed": True}, supportsAllDrives=True
    ).execute()
    return item
