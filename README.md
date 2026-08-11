# SpotWalla → Garmin GPX Converter

Free web app that converts public SpotWalla trips into clean Garmin-friendly track GPX files.

**Defaults:**
- Max 5 000 points per file
- No elevation (better Garmin compatibility)
- Pure track GPX only

## Live Demo
Once deployed on Streamlit Community Cloud you will get a public URL.

## Deploy to Streamlit Community Cloud (free)

1. Fork or upload this repository to your GitHub account
2. Go to https://share.streamlit.io and sign in with GitHub
3. Click **New app**
4. Select this repository
5. Main file path: `spotwalla2gpx_app.py`
6. Click **Deploy**

Your public app will be available at a URL like:  
`https://yourusername-spotwalla2gpx.streamlit.app`

## Local run (optional)

```bash
pip install -r requirements.txt
streamlit run spotwalla2gpx_app.py
```
