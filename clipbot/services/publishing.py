"""Optional integrations; credentials are kept in Windows Credential Manager via keyring."""
import json

SCOPE = ['https://www.googleapis.com/auth/youtube.upload']

def youtube_credentials(client=None):
    import keyring
    from google.oauth2.credentials import Credentials
    from google.auth.transport.requests import Request
    if client:
        from google_auth_oauthlib.flow import InstalledAppFlow
        creds = InstalledAppFlow.from_client_secrets_file(str(client), SCOPE).run_local_server(port=0, timeout_seconds=180)
    else:
        raw = keyring.get_password('ReznyaBot', 'youtube')
        if not raw:
            raise RuntimeError('Сначала авторизуйся в YouTube.')
        creds = Credentials.from_authorized_user_info(json.loads(raw), SCOPE)
        if creds.expired and creds.refresh_token:
            creds.refresh(Request())
    keyring.set_password('ReznyaBot', 'youtube', creds.to_json())
    return creds

def upload_youtube(path, title, description, privacy):
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload
    api = build('youtube','v3',credentials=youtube_credentials(),cache_discovery=False)
    request = api.videos().insert(part='snippet,status',body={'snippet':{'title':title,'description':description},'status':{'privacyStatus':privacy}},media_body=MediaFileUpload(str(path),chunksize=8*1024*1024,resumable=True))
    result = None
    while result is None:
        _, result = request.next_chunk()
    return result['id']
