"""
Crime Hotspot & Dispatch Console
Run with:  streamlit run app.py
"""
import io

import folium
import pandas as pd
import plotly.express as px
import streamlit as st
from folium.plugins import Fullscreen, HeatMap
from streamlit_folium import st_folium

from auth import authenticate, init_auth, register_citizen, setup_police
from hotspot_engine import (
    allocate_units,
    apply_time_window,
    clean_incidents,
    detect_columns,
    detect_hotspots,
)
from reports import (
    CATEGORIES,
    CELL,
    THRESHOLD,
    community_cells,
    init_reports,
    set_status,
    submit_report,
    to_cell,
)
from theme import apply_theme, feature_cards, hero, pill, style_fig

INDIA_BOUNDS = dict(min_lat=6.5, max_lat=37.6, min_lon=68.1, max_lon=97.4)
INDIA_CENTRE = [22.6, 79.0]

DARK_TILES = "https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Base/MapServer/tile/{z}/{y}/{x}"
DARK_ATTR = "Basemap © Esri, HERE, Garmin, OpenStreetMap contributors"
ESRI_IMAGERY = "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}"
ESRI_LABELS = "https://server.arcgisonline.com/ArcGIS/rest/services/Reference/World_Boundaries_and_Places/MapServer/tile/{z}/{y}/{x}"
ESRI_ATTR = "Imagery © Esri, Maxar, Earthstar Geographics, and the GIS User Community"

PALETTE = ["#38bdf8", "#f472b6", "#a3e635", "#facc15", "#c084fc", "#fb923c", "#2dd4bf", "#f87171", "#94a3b8", "#e879f9"]
WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]

st.set_page_config(page_title="Crime Hotspot & Dispatch", page_icon="🛡️", layout="wide", initial_sidebar_state="expanded")
apply_theme()


# ---------- Cached helpers ----------

@st.cache_data(show_spinner=False)
def read_upload(data: bytes, name: str) -> pd.DataFrame:
    buf = io.BytesIO(data)
    return pd.read_excel(buf) if name.lower().endswith(".xlsx") else pd.read_csv(buf)


@st.cache_data(show_spinner=False)
def run_model(cache_key: str, _view: pd.DataFrame, min_cluster: int, min_samples: int, half_life: int):
    # cache_key must include every filter that changes _view, otherwise results go stale
    return detect_hotspots(_view, min_cluster, min_samples, half_life)


@st.cache_data(ttl=30, show_spinner=False)
def cached_community_cells():
    return community_cells()


# ---------- Map helpers (India only) ----------

def base_map(zoom: int = 5, center=None) -> folium.Map:
    m = folium.Map(
        location=center or INDIA_CENTRE,
        zoom_start=zoom,
        min_zoom=4,
        max_zoom=18,
        tiles=None,
        control_scale=True,
        max_bounds=True,
        **INDIA_BOUNDS,
    )
    folium.TileLayer(ESRI_IMAGERY, name="Satellite", attr=ESRI_ATTR, max_zoom=19, show=True).add_to(m)
    folium.TileLayer(ESRI_LABELS, name="Place names", attr=ESRI_ATTR, overlay=True, max_zoom=19, show=True).add_to(m)
    folium.TileLayer(DARK_TILES, name="Dark", attr=DARK_ATTR, max_zoom=19, show=False).add_to(m)
    return m

def risk_color(score: float) -> str:
    if score >= 70:
        return "#dc2626"
    if score >= 40:
        return "#f97316"
    return "#eab308"


def build_map(points: pd.DataFrame, hs: pd.DataFrame) -> folium.Map:
    m = base_map(zoom=5)

    types = sorted(points.crime_type.unique())
    colour = {t: PALETTE[i % len(PALETTE)] for i, t in enumerate(types)}
    fg_points = folium.FeatureGroup(name="Incidents", show=False)
    sample = points.sample(min(len(points), 1000), random_state=0)
    for r in sample.itertuples():
        folium.CircleMarker(
            [r.lat, r.lon],
            radius=3,
            color=colour[r.crime_type],
            fill=True,
            fill_color=colour[r.crime_type],
            fill_opacity=0.85,
            weight=0.5,
            tooltip=f"{r.crime_type.title()} · {r.ts:%d %b %Y %H:%M}",
        ).add_to(fg_points)
    fg_points.add_to(m)

    fg_heat = folium.FeatureGroup(name="Density heatmap", show=False)
    HeatMap(points[["lat", "lon", "weight"]].values.tolist(), radius=25, blur=30).add_to(fg_heat)
    fg_heat.add_to(m)

    fg_hs = folium.FeatureGroup(name="Hotspots & dispatch", show=True)
    for r in hs.itertuples():
        colour_hs = risk_color(r.risk_score)
        popup = folium.Popup(
            f"""
            <div style="font:13px system-ui,sans-serif;min-width:230px">
              <b>{r.hotspot_id}</b> · Risk {r.risk_score:.0f}/100<br>
              Area: {r.top_area}<br>
              Incidents: {r.incidents} (last 12 months: {r.recent_count})<br>
              Top crime: {r.top_crime.title()}<br>
              Peak window: {r.peak_window}<br>
              <b>Units assigned: {r.units}</b>
              <div style="color:#64748b;margin-top:4px">{r.lat:.5f}, {r.lon:.5f}</div>
            </div>
            """,
            max_width=320,
        )
        folium.Circle(
            [r.lat, r.lon],
            radius=r.radius_m,
            color=colour_hs,
            weight=2,
            fill=True,
            fill_color=colour_hs,
            fill_opacity=0.2,
        ).add_to(fg_hs)
        folium.CircleMarker(
            [r.lat, r.lon],
            radius=7,
            color="#ffffff",
            weight=2,
            fill=True,
            fill_color=colour_hs,
            fill_opacity=1,
            popup=popup,
        ).add_to(fg_hs)
        folium.Marker(
            [r.lat, r.lon],
            icon=folium.DivIcon(
                html=f'<div class="hs-label">{r.hotspot_id} · {r.units} unit(s)</div>',
                icon_size=(140, 24),
                icon_anchor=(-10, 12),
            ),
        ).add_to(fg_hs)
    fg_hs.add_to(m)

    m.fit_bounds([[points.lat.min(), points.lon.min()], [points.lat.max(), points.lon.max()]])
    folium.LayerControl(collapsed=False).add_to(m)
    Fullscreen().add_to(m)
    return m


def community_map(cells):
    m = base_map(zoom=5)
    for cell in cells:
        colour = "#a3e635" if cell["status"] == "confirmed" else "#f97316"
        folium.Rectangle(
            bounds=[[cell["cell_lat"], cell["cell_lon"]], [cell["cell_lat"] + CELL, cell["cell_lon"] + CELL]],
            color=colour,
            weight=2,
            fill=True,
            fill_color=colour,
            fill_opacity=0.35,
            tooltip=f"Community area · {cell['status']} · {cell['reporters']} reporters",
        ).add_to(m)
    folium.LayerControl(collapsed=True).add_to(m)
    return st_folium(
        m,
        height=480,
        use_container_width=True,
        returned_objects=["last_clicked"],
        key="community_map",
    )


# ---------- Pages ----------

def login_page():
    hero(
        "🛡️",
        "Crime Hotspot & Dispatch",
        "A secure console for police analysts and community reporters across India.",
        pill("🔒 Restricted access", "red") + pill("🇮🇳 India", "green"),
    )
    feature_cards([
        ("🗺️", "Community map", "Report suspicious areas by category. No names, no personal details."),
        ("🎯", "Hotspot analysis", "Police-only. Clusters, peak windows and patrol allocation."),
        ("🚓", "Dispatch plans", "Export orders for supervisors, with data-quality checks."),
    ])

    _, centre, _ = st.columns([1, 1.4, 1])
    with centre:
        tab_police, tab_citizen = st.tabs(["🚓  Police officer", "👤  Citizen"])

        with tab_police:
            st.caption("Use your department-issued officer ID.")
            t_in, t_setup = st.tabs(["Sign in", "First-time setup"])
            with t_in:
                with st.form("police_login"):
                    oid = st.text_input("Officer ID", placeholder="POL-2026-10001")
                    pw = st.text_input("Password", type="password")
                    if st.form_submit_button("Sign in", use_container_width=True):
                        user = authenticate(oid, pw)
                        if user and user["role"] == "police":
                            st.session_state.user = user
                            st.rerun()
                        st.error("Incorrect officer ID or password.")
            with t_setup:
                with st.form("police_setup"):
                    oid = st.text_input("Officer ID", placeholder="POL-2026-10001", key="setup_oid")
                    pw = st.text_input("New password (8+ characters)", type="password", key="setup_pw")
                    pw2 = st.text_input("Confirm password", type="password", key="setup_pw2")
                    if st.form_submit_button("Set password", use_container_width=True):
                        if pw != pw2:
                            st.error("Passwords do not match.")
                        else:
                            ok, msg = setup_police(oid, pw)
                            (st.success if ok else st.error)(msg)

        with tab_citizen:
            t_in, t_up = st.tabs(["Sign in", "Create account"])
            with t_in:
                with st.form("citizen_login"):
                    uname = st.text_input("Username")
                    pw = st.text_input("Password", type="password")
                    if st.form_submit_button("Sign in", use_container_width=True):
                        user = authenticate(uname, pw)
                        if user and user["role"] == "citizen":
                            st.session_state.user = user
                            st.rerun()
                        elif user:
                            st.error("Officer accounts sign in through the Police tab.")
                        else:
                            st.error("Incorrect username or password.")
            with t_up:
                with st.form("citizen_register"):
                    new_user = st.text_input("Choose a username", key="reg_user")
                    new_pass = st.text_input("Choose a password (8+ characters)", type="password", key="reg_pass")
                    if st.form_submit_button("Create account", use_container_width=True):
                        ok, msg = register_citizen(new_user, new_pass)
                        (st.success if ok else st.error)(msg)


def community_page(user: dict):
    is_police = user["role"] == "police"
    hero(
        "🌐",
        "Community map",
        f"Report suspicious activity by area. Areas reported by more than {THRESHOLD} different users "
        "in the last 30 days appear here for police review.",
        pill("Community reports", "green"),
    )

    cells = cached_community_cells()
    col_map, col_panel = st.columns([2.3, 1])
    with col_map:
        with st.container(border=True):
            out = community_map(cells)
    click = out.get("last_clicked") if out else None

    with col_panel:
        with st.container(border=True):
            st.markdown("#### 📝 Report an area")
            if click:
                cl, co = to_cell(click["lat"], click["lng"])
                st.markdown(f"📍 **{cl:.4f}, {co:.4f}**  \n_About a 550 m square_")
                with st.form("report_form", clear_on_submit=True):
                    category = st.selectbox("What did you observe?", CATEGORIES)
                    st.caption("Describe the area only. Never record names or details of individuals.")
                    if st.form_submit_button("Submit report", use_container_width=True):
                        submit_report(user["username"], click["lat"], click["lng"], category)
                        cached_community_cells.clear()
                        st.success("Report submitted. Thank you.")
            else:
                st.info("👆 Click any square on the map to start a report.")

    cells = cached_community_cells()
    st.markdown("#### 📍 Community areas")
    if not cells:
        st.write("No community areas flagged yet.")
    else:
        table = pd.DataFrame([{
            "Square (lat, lon)": f"{c['cell_lat']:.4f}, {c['cell_lon']:.4f}",
            "Reporters": c["reporters"],
            "Status": c["status"].title(),
            "Last report (UTC)": c["last_report"][:16].replace("T", " "),
        } for c in cells])
        st.dataframe(table, hide_index=True, use_container_width=True)

    if is_police and cells:
        st.markdown("#### 🛡️ Police review")
        st.caption("Confirm only after checking the pattern. Confirmed areas are shown to all users. Dismissed areas are hidden.")
        for c in cells:
            key = f"{c['cell_lat']}_{c['cell_lon']}"
            with st.container(border=True):
                left, right, b1, b2 = st.columns([3, 1.4, 1, 1])
                left.markdown(f"**{c['cell_lat']:.4f}, {c['cell_lon']:.4f}**  \n{c['categories']}")
                right.markdown(pill(f"{c['reporters']} reporters") + pill(c["status"].title(), "amber" if c["status"] == "pending" else "green"), unsafe_allow_html=True)
                if b1.button("Confirm", key=f"confirm_{key}"):
                    set_status(c["cell_lat"], c["cell_lon"], "confirmed", user["username"])
                    cached_community_cells.clear()
                    st.rerun()
                if b2.button("Dismiss", key=f"dismiss_{key}"):
                    set_status(c["cell_lat"], c["cell_lon"], "dismissed", user["username"])
                    cached_community_cells.clear()
                    st.rerun()


def analysis_page(user: dict):
    if user["role"] != "police":
        st.error("Hotspot analysis is restricted to authorised police officers.")
        st.stop()

    hero(
        "🛰️",
        "Hotspot analysis",
        "Detects incident clusters from uploaded records and recommends patrol allocation by time window.",
        pill("🔒 Police only", "red") + pill("India", "green"),
    )

    with st.sidebar:
        st.markdown("### 📂 Data")
        upload = st.file_uploader("Incident dataset", type=["csv", "xlsx"])

    if upload is None:
        st.info(
            "Upload a CSV or XLSX of incidents to begin. Required columns: latitude, longitude, and a timestamp. "
            "Crime type, area, state and district are optional but improve the output."
        )
        st.stop()

    raw = read_upload(upload.getvalue(), upload.name)
    detected = detect_columns(raw)
    options = ["(none)"] + list(raw.columns)

    with st.sidebar.expander("🧭 Column mapping", expanded=not {"lat", "lon", "time"} <= detected.keys()):
        mapping = {}
        labels = [
            ("lat", "Latitude *"),
            ("lon", "Longitude *"),
            ("time", "Timestamp *"),
            ("type", "Crime type"),
            ("area", "Area / station"),
            ("state", "State"),
            ("district", "District"),
        ]
        for key, label in labels:
            default = detected.get(key, "(none)")
            choice = st.selectbox(label, options, index=options.index(default), key=f"map_{key}")
            if choice != "(none)":
                mapping[key] = choice

    missing = [k for k in ("lat", "lon", "time") if k not in mapping]
    if missing:
        st.error("Map the required columns (latitude, longitude, timestamp) in the sidebar to continue.")
        st.stop()

    df, quality = clean_incidents(raw, mapping)
    if df.empty:
        st.error("No valid records after cleaning. Check the coordinate and timestamp columns.")
        st.stop()

    for col in ("state", "district"):
        if col in df.columns:
            df[col] = df[col].astype(str).str.strip().str.title()

    data_end = df.ts.max()
    age_days = (pd.Timestamp.now().normalize() - data_end.normalize()).days
    if age_days > 365:
        st.warning(
            f"The latest record is {data_end:%d %b %Y}, about {age_days / 365:.1f} years before today. "
            "Recency weights are measured from that date, not from today."
        )

    with st.sidebar:
        st.markdown("### 🎛️ Filters")
        d_min, d_max = df.ts.dt.date.min(), df.ts.dt.date.max()
        date_sel = st.date_input("Date range", value=(d_min, d_max), min_value=d_min, max_value=d_max)

        st.markdown("### 📍 Region")
        if "state" in df.columns:
            states = ["All India"] + sorted(df["state"].dropna().unique().tolist())
            sel_state = st.selectbox("State", states)
        else:
            sel_state = "All India"

        scope = df if sel_state == "All India" else df[df["state"] == sel_state]
        if "district" in df.columns:
            districts = ["All districts"] + sorted(scope["district"].dropna().unique().tolist())
            sel_district = st.selectbox("District", districts)
        else:
            sel_district = "All districts"

        all_types = sorted(df.crime_type.unique())
        sel_types = st.multiselect("Crime types", all_types, default=all_types)

        st.markdown("### ⚙️ Model")
        min_cluster = st.slider("Minimum hotspot size (incidents)", 2, 50, 3)
        min_samples = st.slider("Core density (min samples)", 1, 10, 2)
        half_life = st.slider("Recency half-life (days)", 30, 1800, 365, step=5)

        st.markdown("### 🚓 Dispatch")
        start_h, end_h = st.select_slider(
            "Time window",
            options=list(range(24)),
            value=(0, 23),
            format_func=lambda h: f"{h:02d}:00",
        )
        units = st.number_input("Patrol units available", min_value=0, max_value=200, value=12)

        st.divider()
        st.caption(
            "Hotspots show where incidents were reported, which reflects both crime and policing patterns. "
            "Use outputs for planning and review, validate with station records, and never as grounds for "
            "action against an individual."
        )

    if isinstance(date_sel, tuple) and len(date_sel) == 2:
        start_date, end_date = date_sel
    else:
        start_date = end_date = date_sel[0] if isinstance(date_sel, tuple) else date_sel

    region_mask = pd.Series(True, index=df.index)
    if sel_state != "All India" and "state" in df.columns:
        region_mask &= df["state"] == sel_state
    if sel_district != "All districts" and "district" in df.columns:
        region_mask &= df["district"] == sel_district

    mask = (
        (df.ts >= pd.Timestamp(start_date))
        & (df.ts < pd.Timestamp(end_date) + pd.Timedelta(days=1))
        & df.crime_type.isin(sel_types)
        & region_mask
    )

    region_label = " / ".join(x for x in (sel_state, sel_district) if x not in ("All India", "All districts"))
    st.info(f"📍 Showing: {region_label or 'All India'} · {int(mask.sum()):,} incidents in range")

    confirmed = [c for c in cached_community_cells() if c["status"] == "confirmed"]
    st.caption(
        f"Community-confirmed areas: {len(confirmed)}. These are self-reported and are not included in the "
        "statistical model, so they appear on the Community map only."
    )

    view = df[mask].copy()
    if len(view) < min_cluster:
        st.warning(f"Only {len(view)} incidents match the filters. Widen the date range or lower the hotspot size.")
        st.stop()

    cache_key = (
        f"{upload.name}|{upload.size}|{start_date}|{end_date}|{sel_state}|{sel_district}|"
        f"{','.join(sel_types)}|{min_cluster}|{min_samples}|{half_life}"
    )
    with st.spinner("Detecting hotspots..."):
        hs_raw, labeled = run_model(cache_key, view, min_cluster, min_samples, half_life)
    if hs_raw.empty:
        st.warning("No hotspots found. Try lowering the minimum hotspot size or core density.")
        st.stop()

    hs = apply_time_window(labeled, hs_raw, start_h, end_h)
    hs = allocate_units(hs, int(units), "window_score")
    hs = hs.sort_values(["window_score", "risk_score"], ascending=False).reset_index(drop=True)

    clustered_share = (labeled.cluster >= 0).mean()
    k1, k2, k3, k4, k5 = st.columns(5)
    k1.metric("🧾 Incidents analysed", f"{len(labeled):,}")
    k2.metric("🔥 Hotspots detected", len(hs))
    k3.metric("🎯 Inside hotspots", f"{clustered_share:.0%}")
    k4.metric("🚓 Units deployed", f"{int(hs.units.sum())} / {int(units)}")
    top = hs.iloc[0]
    k5.metric("⭐ Top hotspot", f"{top.hotspot_id} · {top.top_area}")

    tab_map, tab_dispatch, tab_analytics, tab_quality = st.tabs(
        ["🗺️ Hotspot map", "🚓 Dispatch plan", "📊 Analytics", "🧪 Data quality"]
    )

    with tab_map:
        with st.container(border=True):
            st_folium(build_map(labeled, hs), height=640, use_container_width=True, returned_objects=[])

    with tab_dispatch:
        plan = hs[[
            "hotspot_id", "top_area", "lat", "lon", "radius_m", "risk_score", "window_score",
            "window_incidents", "peak_window", "top_crime", "units",
        ]].rename(columns={
            "hotspot_id": "Hotspot", "top_area": "Area", "lat": "Latitude", "lon": "Longitude",
            "radius_m": "Radius (m)", "risk_score": "Risk", "window_score": "Window score",
            "window_incidents": "Incidents in window", "peak_window": "Peak window",
            "top_crime": "Top crime", "units": "Units",
        })
        st.dataframe(
            plan,
            use_container_width=True,
            hide_index=True,
            column_config={
                "Risk": st.column_config.ProgressColumn("Risk", min_value=0, max_value=100, format="%.0f"),
                "Window score": st.column_config.ProgressColumn("Window score", min_value=0, max_value=100, format="%.0f"),
                "Latitude": st.column_config.NumberColumn(format="%.5f"),
                "Longitude": st.column_config.NumberColumn(format="%.5f"),
            },
        )

        st.subheader("📋 Dispatch orders")
        orders = hs[hs.units > 0]
        if orders.empty:
            st.info("No units assigned. Increase the units available in the sidebar.")
        for _, r in orders.iterrows():
            with st.container(border=True):
                st.markdown(
                    f"**{r.hotspot_id}** ({r.top_area}): send **{int(r.units)}** unit(s) to "
                    f"{r.lat:.5f}, {r.lon:.5f} for the {r.peak_window} window, focusing on {r.top_crime}."
                )

        st.download_button(
            "⬇️ Download dispatch plan (CSV)",
            plan.to_csv(index=False).encode("utf-8"),
            file_name="dispatch_plan.csv",
            mime="text/csv",
        )

    with tab_analytics:
        c1, c2 = st.columns(2)
        by_type = labeled.crime_type.value_counts().reset_index()
        by_type.columns = ["crime_type", "incidents"]
        with c1.container(border=True):
            st.plotly_chart(
                style_fig(px.bar(by_type, x="incidents", y="crime_type", orientation="h",
                                 title="Incidents by crime type", color_discrete_sequence=["#818cf8"])
                          .update_layout(yaxis_title=None)),
                use_container_width=True,
            )

        pivot = labeled.pivot_table(index="weekday", columns="hour", values="severity", aggfunc="count", fill_value=0)
        pivot = pivot.reindex(WEEKDAYS).fillna(0)
        with c2.container(border=True):
            st.plotly_chart(
                style_fig(px.imshow(pivot, aspect="auto", color_continuous_scale="Viridis",
                                    labels=dict(x="Hour", y="", color="Incidents"),
                                    title="Incidents by weekday and hour")),
                use_container_width=True,
            )

        monthly = labeled.groupby("month").size().reset_index(name="incidents")
        with st.container(border=True):
            st.plotly_chart(
                style_fig(px.line(monthly, x="month", y="incidents", markers=True,
                                  title="Monthly incident trend", color_discrete_sequence=["#22d3ee"])),
                use_container_width=True,
            )

    with tab_quality:
        st.subheader("🧪 Cleaning report")
        q_labels = [
            ("rows_in", "Rows received"),
            ("rows_kept", "Rows used"),
            ("missing_or_invalid_coords", "Invalid coordinates"),
            ("outside_study_area", "Outside India"),
            ("bad_timestamp", "Unreadable timestamps"),
            ("duplicates_removed", "Duplicates removed"),
        ]
        for row_start in range(0, len(q_labels), 3):
            cols = st.columns(3)
            for col, (key, label) in zip(cols, q_labels[row_start:row_start + 3]):
                col.metric(label, f"{quality[key]:,}")
        st.caption(
            f"Date coverage: {labeled.ts.min():%d %b %Y} to {labeled.ts.max():%d %b %Y}. "
            "Risk weights combine crime severity with recency, measured from the latest record."
        )


# ---------- App shell ----------

def main():
    init_auth()
    init_reports()

    if "user" not in st.session_state:
        login_page()
        st.stop()

    user = st.session_state.user
    is_police = user["role"] == "police"

    with st.sidebar:
        st.markdown(
            f'<div class="glass side-card"><div class="side-avatar">{"🚓" if is_police else "👤"}</div>'
            f'<div><b>{user["username"]}</b><br><span class="muted">'
            f'{"Police officer" if is_police else "Citizen reporter"}</span></div></div>',
            unsafe_allow_html=True,
        )
        pages = ["🌐 Community map"]
        if is_police:
            pages.append("🛰️ Hotspot analysis")
        page = st.radio("Navigate", pages, label_visibility="collapsed")
        if st.button("🚪 Sign out", use_container_width=True):
            st.session_state.pop("user", None)
            st.rerun()

    if page.startswith("🌐"):
        community_page(user)
    else:
        analysis_page(user)


main()