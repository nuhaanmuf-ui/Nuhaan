# Free automatic YouTube Shorts bot

Runs on GitHub Actions (free), so your computer can stay off.

```
Gemini (script) -> edge-tts (voice) -> Pixabay/Pexels (footage) -> ffmpeg (video + captions) -> YouTube upload
```

Change the niche, language and voice in `config.py`.

## One-time setup (about 20 minutes)

### 1. Get the free API keys
- **Gemini:** https://aistudio.google.com/apikey -> Create API key.
- **Pixabay (footage, recommended):** sign up at https://pixabay.com, then open https://pixabay.com/api/docs/ while logged in. Your key is shown on that page. Add it as `PIXABAY_API_KEY`.
- **Pexels (optional alternative):** https://www.pexels.com/api/ . New key issuance is sometimes paused; if so, just use Pixabay. If you have both, the bot mixes clips from both.

### 2. Create the YouTube upload credentials
1. Go to https://console.cloud.google.com and create a project.
2. **APIs & Services -> Library**: enable **YouTube Data API v3**.
3. **OAuth consent screen**: choose External, fill in the basics, add your own Google account as a **Test user**, then **Publish app** (set it to "In production") so the refresh token does not expire after 7 days. You will see an "unverified app" warning for your own login; that is normal.
4. **Credentials -> Create credentials -> OAuth client ID -> Desktop app**. Download the JSON, rename it `client_secret.json`, and put it in this folder.
5. On your computer run:
   ```
   pip install google-auth-oauthlib
   python get_refresh_token.py
   ```
   Log in with the Google account that owns the YouTube channel. The script prints three values.

### 3. Put the project on GitHub
1. Create a new repository (public is fine; `.gitignore` keeps your secrets out) and push this folder to it.
2. **Settings -> Secrets and variables -> Actions -> New repository secret**, add:
   `GEMINI_API_KEY`, `PIXABAY_API_KEY` (and/or `PEXELS_API_KEY`), `YT_CLIENT_ID`, `YT_CLIENT_SECRET`, `YT_REFRESH_TOKEN`.
3. **Settings -> Actions -> General -> Workflow permissions**: set to **Read and write**.

### 4. Test
- **Actions -> Make a Short -> Run workflow.** The finished video is also attached to the run as a downloadable artifact.
- Local test without uploading: install ffmpeg, `pip install -r requirements.txt`, set `GEMINI_API_KEY` and `PIXABAY_API_KEY`, then `python main.py --dry-run`. The video appears in `output/`.

After that it runs twice a day by itself. Edit the `cron` lines in `.github/workflows/short.yml` to change that.

## Known catches (read these)
- **Videos may upload as private.** YouTube forces private visibility for uploads from API projects that have not passed Google's compliance audit. If yours are private, either set `YT_PRIVACY` to `private` and switch them to public in YouTube Studio by hand, or download the video from the workflow's artifact and upload it manually. Applying for the audit is free but slow.
- **Quota:** the free API quota allows only a handful of uploads per day (each upload costs about 1,600 units of the 10,000 daily default). Two per day is safe.
- **Monetization:** YouTube demotes and demonetizes repetitive, templated, low-effort content. Pick a narrow niche, tweak the prompt in `main.py` so the scripts have a point of view, and check facts.
- **Free tiers change.** If the Gemini model name stops working, set a repo variable `GEMINI_MODEL`.
- **Scheduled workflows pause** after 60 days without repository activity on public repos. The history commit usually counts, but if runs stop, open the Actions tab and re-enable them.
- **Footage:** Pixabay and Pexels clips are free to use under their own licenses (check them if you monetize). No music is added; if you add some, use only royalty-free tracks.
