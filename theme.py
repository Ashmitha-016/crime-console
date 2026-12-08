"""
Visual theme: glassmorphism surfaces, gradients, hero banners and small UI helpers.
"""
import streamlit as st

CSS = """
:root {
  --text: #e8eefc;
  --muted: #94a3b8;
  --a1: #6366f1;
  --a2: #06b6d4;
  --glass-bg: rgba(255, 255, 255, 0.06);
  --glass-border: rgba(255, 255, 255, 0.12);
  --glass-shadow: 0 10px 40px rgba(2, 6, 23, 0.45);
}

html, body, [class*="css"], .stApp {
  font-family: 'Inter', system-ui, -apple-system, 'Segoe UI', sans-serif;
}

.stApp {
  background:
    radial-gradient(circle at 12% 8%, rgba(99, 102, 241, 0.38), transparent 32%),
    radial-gradient(circle at 88% 14%, rgba(6, 182, 212, 0.30), transparent 36%),
    radial-gradient(circle at 60% 100%, rgba(236, 72, 153, 0.18), transparent 42%),
    linear-gradient(160deg, #070b1a 0%, #0c1430 55%, #081a2c 100%);
  background-attachment: fixed;
  color: var(--text);
}
header[data-testid="stHeader"] { background: transparent; }
.block-container { padding-top: 2rem; padding-bottom: 3rem; max-width: 1280px; }

h1, h2, h3, h4 { color: var(--text) !important; letter-spacing: -0.02em; font-weight: 700; }
p, li, label { color: var(--text); }
[data-testid="stCaptionContainer"], .stCaption, small { color: var(--muted) !important; }
.muted { color: var(--muted); font-size: 13px; }
hr { border-color: var(--glass-border) !important; }
iframe { border-radius: 18px; }

/* Glass surfaces */
.glass,
div[data-testid="stVerticalBlockBorderWrapper"],
div[data-testid="stForm"],
div[data-testid="stMetric"],
div[data-testid="stExpander"] {
  background: var(--glass-bg);
  backdrop-filter: blur(18px) saturate(150%);
  -webkit-backdrop-filter: blur(18px) saturate(150%);
  border: 1px solid var(--glass-border);
  border-radius: 20px;
  box-shadow: var(--glass-shadow), inset 0 1px 0 rgba(255, 255, 255, 0.08);
}
div[data-testid="stForm"] { padding: 1.2rem 1.2rem 0.8rem; }

div[data-testid="stMetric"] {
  padding: 16px 18px;
  transition: transform 0.2s ease, box-shadow 0.2s ease;
}
div[data-testid="stMetric"]:hover {
  transform: translateY(-3px);
  box-shadow: 0 16px 48px rgba(99, 102, 241, 0.25);
}
div[data-testid="stMetricLabel"] p { color: var(--muted) !important; font-weight: 500; }
div[data-testid="stMetricValue"] {
  background: linear-gradient(90deg, #c7d2fe, #67e8f9);
  -webkit-background-clip: text;
  background-clip: text;
  color: transparent !important;
  font-weight: 700;
}

/* Hero banner */
.hero { display: flex; gap: 20px; align-items: center; padding: 24px 28px; margin: 0 0 20px; }
.hero h1 { margin: 0; font-size: 1.85rem; }
.hero p { margin: 6px 0 10px; color: var(--muted); font-size: 15px; }
.hero-icon {
  flex: 0 0 68px; height: 68px; border-radius: 20px;
  display: flex; align-items: center; justify-content: center; font-size: 32px;
  background: linear-gradient(135deg, rgba(99, 102, 241, 0.55), rgba(6, 182, 212, 0.45));
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.35), 0 12px 32px rgba(99, 102, 241, 0.35);
}

/* Pills and badges */
.pill {
  display: inline-flex; align-items: center; gap: 6px; padding: 5px 12px; margin-right: 6px;
  border-radius: 999px; font-size: 12px; font-weight: 600; color: #c7d2fe;
  background: rgba(99, 102, 241, 0.18); border: 1px solid rgba(129, 140, 248, 0.45);
}
.pill.green { color: #bef264; background: rgba(132, 204, 22, 0.15); border-color: rgba(163, 230, 53, 0.4); }
.pill.amber { color: #fde68a; background: rgba(245, 158, 11, 0.15); border-color: rgba(251, 191, 36, 0.4); }
.pill.red { color: #fecaca; background: rgba(239, 68, 68, 0.15); border-color: rgba(248, 113, 113, 0.4); }

/* Sidebar profile card */
.side-card { display: flex; gap: 12px; align-items: center; padding: 14px; margin-bottom: 12px; }
.side-avatar {
  width: 44px; height: 44px; border-radius: 14px; font-size: 22px;
  display: flex; align-items: center; justify-content: center;
  background: linear-gradient(135deg, var(--a1), var(--a2));
}

/* Feature cards on the login page */
.feature-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 16px; margin: 4px 0 24px; }
.feature { padding: 18px 20px; }
.feature .fi { font-size: 26px; margin-bottom: 6px; }
.feature h4 { margin: 2px 0 6px; font-size: 1rem; }
.feature p { color: var(--muted); font-size: 14px; margin: 0; }

/* Inputs */
div[data-baseweb="input"] > div,
div[data-baseweb="select"] > div,
div[data-baseweb="textarea"] > div {
  background: rgba(8, 12, 28, 0.55) !important;
  border: 1px solid var(--glass-border) !important;
  border-radius: 12px !important;
}
div[data-baseweb="input"]:focus-within > div,
div[data-baseweb="select"]:focus-within > div {
  border-color: var(--a1) !important;
  box-shadow: 0 0 0 3px rgba(99, 102, 241, 0.25) !important;
}

/* Buttons */
.stButton > button, .stFormSubmitButton > button, .stDownloadButton > button {
  background: linear-gradient(135deg, var(--a1), var(--a2));
  color: #ffffff !important;
  border: 0;
  border-radius: 12px;
  padding: 0.6rem 1.2rem;
  font-weight: 600;
  box-shadow: 0 8px 22px rgba(99, 102, 241, 0.35);
  transition: transform 0.15s ease, box-shadow 0.15s ease, filter 0.15s ease;
}
.stButton > button:hover, .stFormSubmitButton > button:hover, .stDownloadButton > button:hover {
  transform: translateY(-2px);
  box-shadow: 0 12px 30px rgba(99, 102, 241, 0.5);
  filter: brightness(1.08);
}

/* Tabs as pills */
div[data-baseweb="tab-list"] {
  gap: 6px; padding: 5px; width: fit-content; border-radius: 999px;
  background: rgba(255, 255, 255, 0.04); border: 1px solid var(--glass-border);
}
button[data-baseweb="tab"] {
  border-radius: 999px !important; padding: 0.45rem 1rem !important;
  color: var(--muted) !important; font-weight: 600;
}
button[data-baseweb="tab"][aria-selected="true"] { color: #ffffff !important; }
div[data-baseweb="tab-highlight"] {
  background: linear-gradient(135deg, var(--a1), var(--a2)) !important;
  border-radius: 999px !important;
}
div[data-baseweb="tab-border"] { display: none; }

/* Sidebar */
section[data-testid="stSidebar"] > div:first-child {
  background: rgba(10, 14, 30, 0.6);
  backdrop-filter: blur(22px) saturate(150%);
  -webkit-backdrop-filter: blur(22px) saturate(150%);
  border-right: 1px solid var(--glass-border);
}

/* Alerts and tables */
div[data-testid="stAlert"] {
  border-radius: 14px; backdrop-filter: blur(12px); border: 1px solid var(--glass-border);
}
div[data-testid="stDataFrame"] {
  border-radius: 16px; overflow: hidden; border: 1px solid var(--glass-border);
  box-shadow: var(--glass-shadow);
}
"""


def apply_theme():
    st.markdown(f"<style>{CSS}</style>", unsafe_allow_html=True)


def hero(icon: str, title: str, subtitle: str, pills: str = ""):
    st.markdown(
        f'<div class="glass hero"><div class="hero-icon">{icon}</div>'
        f"<div><h1>{title}</h1><p>{subtitle}</p>{pills}</div></div>",
        unsafe_allow_html=True,
    )


def pill(text: str, tone: str = "") -> str:
    return f'<span class="pill {tone}">{text}</span>'


def feature_cards(items):
    cards = "".join(
        f'<div class="glass feature"><div class="fi">{icon}</div><h4>{title}</h4><p>{text}</p></div>'
        for icon, title, text in items
    )
    st.markdown(f'<div class="feature-grid">{cards}</div>', unsafe_allow_html=True)


from typing import Optional

def style_fig(fig, title: Optional[str] = None):
    fig.update_layout(
        template="plotly_dark",
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font_color="#e8eefc",
        title=title,
        margin=dict(t=50, l=10, r=10, b=10),
    )
    return fig