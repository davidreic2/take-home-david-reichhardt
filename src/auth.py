"""Authentication helper.

Resolution order:
  1. GOOGLE_APPLICATION_CREDENTIALS env var pointing to a JSON file.
  2. Application Default Credentials (gcloud user, Cloud Run metadata, etc).

Local dev: `gcloud auth application-default login` once, then nothing else.
Production: Cloud Run Jobs inject the attached service account identity
automatically, no key file needed in the container.
"""

import os

import google.auth
from google.oauth2 import service_account


def get_credentials(scopes=None):
    """Return Google credentials, optionally scoped."""
    key_path = os.environ.get("GOOGLE_APPLICATION_CREDENTIALS")
    if key_path and os.path.exists(key_path):
        return service_account.Credentials.from_service_account_file(
            key_path, scopes=scopes
        )
    creds, _ = google.auth.default(scopes=scopes)
    return creds
