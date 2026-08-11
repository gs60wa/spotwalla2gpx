#!/usr/bin/env python3
"""
SpotWalla → Garmin GPX Converter (Web UI)
Defaults: ≤ 5000 points per file, no elevation, pure .gpx tracks only

Run with:  streamlit run spotwalla2gpx_app.py
"""

from __future__ import annotations

import json
import math
import re
from typing import List, Tuple
from urllib.parse import urlparse

import requests
import streamlit as st

# ---------------------------------------------------------------------------
# Core conversion logic
# ---------------------------------------------------------------------------

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/120.0.0.0 Safari/537.36"
)

DEFAULT_MAX_POINTS = 5000


def extract_trip_id(url: str) -> str:
    path = urlparse(url.strip()).path.strip("/")
    parts = path.split("/")
    if len(parts) >= 2 and parts[0] == "trip":
        return parts[1]
    raise ValueError(
        "Could not find a trip ID in that URL.\n"
        "Expected something like:\n"
        "https://spotwalla.com/trip/XXXX-XXXX-XXXX/view"
    )


def fetch_trip_js(trip_id: str) -> str:
    endpoint = (
        f"https://spotwalla.com/ajx/tripJS/{trip_id}"
        "?center=true&homeActive=1&fillFactor=100"
        "&showAll=1&numDays=7&allHistory=1&segment=1"
    )
    resp = requests.get(endpoint, headers={"User-Agent": USER_AGENT}, timeout=90)
    resp.raise_for_status()
    payload = resp.json()
    js = payload.get("theJson")
    if not js:
        raise ValueError("SpotWalla response did not contain track data.")
    return js


def extract_linestring(js: str) -> List[List]:
    pattern = (
        r'gj\s*=\s*'
        r'(\{"type":"Feature","geometry":\{"type":"LineString","coordinates":\[.*?\]\},'
        r'"properties":\{.*?\}\});'
    )
    matches = re.findall(pattern, js, re.DOTALL)
    if not matches:
        raise ValueError(
            "No continuous track (LineString) found.\n"
            "The trip may be empty, private, or use a different data format."
        )

    best, best_len = None, 0
    for m in matches:
        try:
            feat = json.loads(m)
            coords = feat["geometry"]["coordinates"]
            if len(coords) > best_len:
                best, best_len = coords, len(coords)
        except (json.JSONDecodeError, KeyError, TypeError):
            continue

    if not best:
        raise ValueError("Could not parse any track coordinates.")
    return best


def try_extract_title(js: str, fallback: str) -> str:
    m = re.search(r'"name"\s*:\s*"([^"]{3,80})"', js)
    return m.group(1) if m else fallback


def coords_to_trkpts(coords: List[List]) -> List[str]:
    """Convert coordinates to <trkpt> elements. Elevation is omitted."""
    pts = []
    for c in coords:
        try:
            lon, lat = float(c[0]), float(c[1])
        except (IndexError, TypeError, ValueError):
            continue
        pts.append(f'      <trkpt lat="{lat:.6f}" lon="{lon:.6f}"></trkpt>')
    return pts


def build_gpx(trkpts: List[str], name: str, desc: str, source_url: str) -> str:
    header = f"""<?xml version="1.0" encoding="UTF-8"?>
<gpx version="1.1" creator="spotwalla2gpx"
  xmlns="http://www.topografix.com/GPX/1/1"
  xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
  xsi:schemaLocation="http://www.topografix.com/GPX/1/1 http://www.topografix.com/GPX/1/1/gpx.xsd">
  <metadata>
    <name>{name}</name>
    <desc>{desc}</desc>
    <link href="{source_url}">
      <text>SpotWalla Trip</text>
    </link>
  </metadata>
  <trk>
    <name>{name}</name>
    <trkseg>
"""
    footer = """    </trkseg>
  </trk>
</gpx>
"""
    return header + "\n".join(trkpts) + "\n" + footer


# ---------------------------------------------------------------------------
# Streamlit UI
# ---------------------------------------------------------------------------

st.set_page_config(
    page_title="SpotWalla → Garmin GPX",
    page_icon="🗺️",
    layout="centered",
)

st.title("🗺️ SpotWalla → Garmin GPX")
st.caption(
    "Converts public SpotWalla trips into clean track GPX files "
    "optimised for Garmin (≤ 5 000 pts, no elevation)"
)

with st.expander("About these settings", expanded=False):
    st.markdown(
        """
**Garmin-friendly defaults used by this tool:**

- **Max 5 000 points** per file (safe for most Garmin devices)
- **No elevation** data (better compatibility with older units)
- **Pure track GPX** only (`<trk>` / `<trkpt>`) — no routes
- Individual `.gpx` files only (no zip)

Just paste a public SpotWalla trip URL and click Convert.
        """
    )

url = st.text_input(
    "SpotWalla trip URL",
    placeholder="https://spotwalla.com/trip/XXXX/view",
    help="Must be a public trip view link",
)

col1, col2 = st.columns(2)
with col1:
    max_points = st.number_input(
        "Max points per GPX file",
        min_value=500,
        max_value=20000,
        value=DEFAULT_MAX_POINTS,
        step=500,
        help="Garmin devices generally prefer ≤ 5 000–10 000 points",
    )
with col2:
    force_single = st.checkbox(
        "Force single file (ignore limit)",
        value=False,
        help="Creates one large file even if it exceeds the point limit",
    )

convert_btn = st.button("Convert to GPX", type="primary", use_container_width=True)

if convert_btn:
    if not url or not url.strip():
        st.error("Please paste a SpotWalla trip URL first.")
        st.stop()

    try:
        trip_id = extract_trip_id(url)
    except ValueError as e:
        st.error(str(e))
        st.stop()

    source_url = f"https://spotwalla.com/trip/{trip_id}/view"

    with st.spinner("Downloading track data from SpotWalla…"):
        try:
            js = fetch_trip_js(trip_id)
            coords = extract_linestring(js)
        except Exception as e:
            st.error(f"Could not fetch or parse the track:\n\n{e}")
            st.stop()

    trkpts = coords_to_trkpts(coords)
    if not trkpts:
        st.error("No valid track points were found.")
        st.stop()

    base_name = try_extract_title(js, f"SpotWalla Trip {trip_id}")
    total_pts = len(trkpts)
    safe_base = re.sub(r"[^\w\-.]", "_", base_name)

    st.success(f"Found **{total_pts:,}** track points — “{base_name}”")
    st.caption("Elevation data has been removed for better Garmin compatibility.")

    do_split = (
        not force_single
        and max_points > 0
        and total_pts > max_points
    )

    files: List[Tuple[str, str]] = []  # (filename, content)

    if not do_split:
        content = build_gpx(
            trkpts,
            base_name,
            f"Converted from SpotWalla trip {trip_id} (no elevation)",
            source_url,
        )
        fname = f"{safe_base}.gpx"
        files.append((fname, content))
    else:
        num_parts = math.ceil(total_pts / max_points)
        for i in range(num_parts):
            start = i * max_points
            end = min((i + 1) * max_points, total_pts)
            chunk = trkpts[start:end]
            part = i + 1
            name = f"{base_name} - Part {part}/{num_parts}"
            desc = (
                f"SpotWalla track – part {part} of {num_parts} "
                f"(≤ {max_points} points, no elevation)"
            )
            content = build_gpx(chunk, name, desc, source_url)
            fname = f"{safe_base}_part{part:02d}_of_{num_parts:02d}.gpx"
            files.append((fname, content))

    # Download section – individual .gpx files only
    st.subheader("Download GPX files")

    if len(files) == 1:
        fname, content = files[0]
        st.download_button(
            label=f"⬇️ Download {fname}",
            data=content,
            file_name=fname,
            mime="application/gpx+xml",
            use_container_width=True,
            type="primary",
        )
    else:
        st.write(
            f"**{len(files)} track files** created "
            f"(≤ {max_points} points each, no elevation)"
        )
        for fname, content in files:
            pts = content.count("<trkpt")
            st.download_button(
                label=f"⬇️ {fname}  ({pts:,} pts)",
                data=content,
                file_name=fname,
                mime="application/gpx+xml",
                key=fname,
            )

    st.info(
        "Load the parts in sequential order on your Garmin if you need the "
        "complete continuous route."
    )

st.divider()
st.caption(
    "Works with public SpotWalla trips only. "
    "Output is pure track GPX (no routes, no elevation) optimised for Garmin devices."
)
