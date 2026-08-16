from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build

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
        fields="files(id,name,mimeType,size,modifiedTime,webViewLink,thumbnailLink,iconLink)",
        orderBy="folder,name_natural",
        pageSize=1000,
        supportsAllDrives=True,
        includeItemsFromAllDrives=True,
    ).execute()
    return result.get("files", [])

