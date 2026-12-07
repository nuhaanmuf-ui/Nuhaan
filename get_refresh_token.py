#!/usr/bin/env python3
"""Run ONCE on your own computer to get the YouTube refresh token.

Setup:
    pip install google-auth-oauthlib
    Put the OAuth client file you downloaded from Google Cloud next to this
    script and name it client_secret.json, then:
    python get_refresh_token.py

A browser opens, you log in with the Google account that owns the channel,
and the script prints the three values to save as GitHub secrets.
"""
import json

from google_auth_oauthlib.flow import InstalledAppFlow

SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]

flow = InstalledAppFlow.from_client_secrets_file("client_secret.json", SCOPES)
creds = flow.run_local_server(port=0, access_type="offline", prompt="consent")

info = json.load(open("client_secret.json"))
info = info.get("installed") or info.get("web")

print("\nSave these as GitHub repository secrets:\n")
print("YT_CLIENT_ID     =", info["client_id"])
print("YT_CLIENT_SECRET =", info["client_secret"])
print("YT_REFRESH_TOKEN =", creds.refresh_token)
