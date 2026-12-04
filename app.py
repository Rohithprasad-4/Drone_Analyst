"""Drone Security Analyst: pick a scenario, then review alerts, the activity log, the frame index and ask questions."""
from __future__ import annotations

import html
import os
import re
from pathlib import Path

import pandas as pd
import streamlit as st

from analyst.config import SiteConfig
from analyst.index import FrameIndex
from analyst.llm import get_llm
from analyst.models import fmt_clock, parse_clock
from analyst.pipeline import Analyst, parse_frame_lines, parse_telemetry_lines
from analyst.qa import Agent
from analyst.scenarios import list_scenarios

ROOT = Path(__file__).resolve().parent
SITE_NAME = "Main property"
THING = "Scenario"            # what the picker calls one simulated day; change here to rename it everywhere
SEV_ORDER = ["critical", "high", "medium", "low"]
CUSTOM = "custom"

st.set_page_config(page_title="Drone Security Analyst", layout="wide", initial_sidebar_state="collapsed")
st.markdown("""
<style>
:root{--bg:#f5f4f1;--panel:#fff;--ink:#1c1f24;--muted:#6a6f78;--line:#d9d7d1;--line2:#ebe9e4;--accent:#0f4c5c;
      --crit:#7f1d1d;--high:#dc2626;--med:#f87171;--low:#fca5a5;--mono:ui-monospace,"SF Mono",Menlo,Consolas,monospace;}
.stApp{background:var(--bg);color:var(--ink);}
header[data-testid="stHeader"]{background:transparent;}
#MainMenu,footer,div[data-testid="stToolbar"],div[data-testid="stDecoration"]{display:none !important;}
.block-container{max-width:1320px;padding:1.2rem 1.6rem 4rem;}

/* top bar (results page) */
.topbar{background:var(--panel);border:1px solid var(--line);border-radius:6px;padding:12px 18px;display:flex;
        align-items:baseline;gap:14px;margin-bottom:14px;}
.topbar b{font-size:1.1rem;} .topbar span{color:var(--muted);font-size:.85rem;} .topbar .site{margin-left:auto;}

/* first page */
.hero{text-align:center;padding:7vh 0 3.2rem;}
.hero h1{font-size:3.6rem;line-height:1.1;font-weight:700;margin:0 0 .6rem;padding:0;letter-spacing:-.01em;color:var(--ink);}
.hero p{color:var(--muted);font-size:1rem;margin:0;letter-spacing:.02em;}
.pick-title{text-align:center;font-size:1.4rem;font-weight:650;margin:0 0 .3rem;}
.pick-lead{text-align:center;color:var(--muted);margin:0 0 1.6rem;}
.detail{background:var(--panel);border:1px solid var(--line);border-radius:6px;padding:18px 22px;text-align:center;margin:14px 0;}
.detail .cap{font-size:.75rem;font-weight:600;letter-spacing:.07em;text-transform:uppercase;color:var(--muted);}
.detail h3{margin:.2rem 0 .3rem;font-size:1.1rem;padding:0;} .detail p{margin:0;color:var(--muted);}

/* results page */
.crumb{color:var(--muted);font-size:.9rem;margin:2px 0 4px;}
.rtitle{font-size:1.6rem;font-weight:650;margin:0;} .rdesc{color:var(--muted);margin:2px 0 14px;}
.stats{display:grid;grid-template-columns:repeat(4,1fr);border:1px solid var(--line);background:var(--panel);border-radius:6px;margin-bottom:16px;}
.stat{padding:16px 20px;border-right:1px solid var(--line);} .stat:last-child{border-right:0;}
.stat .n{font-size:2.1rem;font-weight:650;line-height:1.1;font-variant-numeric:tabular-nums;}
.stat .l{color:var(--muted);font-size:.88rem;margin-top:2px;} .stat.r .n{color:var(--crit);}
.summary{background:var(--panel);border:1px solid var(--line);border-left:4px solid var(--accent);border-radius:6px;
         padding:14px 18px;margin-bottom:16px;font-size:1.02rem;}
.sidehead{font-size:.75rem;font-weight:600;letter-spacing:.07em;text-transform:uppercase;color:var(--muted);margin:0 0 6px;}

/* tabs */
div[data-testid="stTab"]{padding:12px 14px !important;}
div[data-testid="stTab"], div[data-testid="stTab"] *{font-size:1.1rem !important;font-weight:700 !important;}

/* alerts */
.alert{display:grid;grid-template-columns:5px 1fr;background:var(--panel);border:1px solid var(--line);border-radius:6px;
       overflow:hidden;margin-bottom:10px;}
.alert .bar{background:var(--low);} .alert.critical .bar{background:var(--crit);}
.alert.high .bar{background:var(--high);} .alert.medium .bar{background:var(--med);}
.alert .in{padding:13px 18px;}
.alert .hd{display:flex;gap:12px;align-items:baseline;}
.alert h4{margin:0;font-size:1rem;flex:1;padding:0;} .alert .time{font-family:var(--mono);font-weight:600;}
.sev{font-size:.72rem;font-weight:700;letter-spacing:.06em;text-transform:uppercase;padding:2px 9px;border-radius:3px;background:#fecaca;color:#7f1d1d;}
.sev.critical{background:#7f1d1d;color:#fff;} .sev.high{background:#dc2626;color:#fff;} .sev.medium{background:#f87171;color:#450a0a;}
.alert p{margin:5px 0 0;color:var(--muted);}
.rec{margin-top:9px;padding-top:9px;border-top:1px solid var(--line2);font-size:.93rem;}
.alert details{margin-top:8px;font-size:.88rem;color:var(--muted);} .alert summary{cursor:pointer;}
.alert details div{font-family:var(--mono);padding:2px 0;}

div.stButton > button{border-radius:5px;font-weight:600;}
button[data-testid="stBaseButton-primary"]{background:var(--accent);border-color:var(--accent);}
</style>""", unsafe_allow_html=True)


# ------------------------------------------------------------------------------------ data
@st.cache_resource(show_spinner=False)
def scenarios():
    return {s.name: s for s in list_scenarios()}


@st.cache_data(show_spinner=False)
def scenario_stats():
    """Alert and frame counts per scenario (default settings), shown in the picker."""
    out = {}
    for name, sc in scenarios().items():
        a = sc.run()
        out[name] = dict(alerts=len(a.alerts), critical=sum(1 for x in a.alerts if x.severity == "critical"),
                         frames=len(sc.frames))
    return out


@st.cache_resource(show_spinner=False)
def llm_client():
    key = os.environ.get("GEMINI_API_KEY")
    try:
        key = key or st.secrets.get("GEMINI_API_KEY")
    except Exception:
        pass
    return get_llm(key)


def esc(x) -> str:
    return html.escape(str(x))


def label_of(name: str) -> str:
    return "Write your own" if name == CUSTOM else name.replace("_", " ").capitalize()


def meta_of(name: str) -> str:
    if name == CUSTOM:
        return "type frames and telemetry"
    s = scenario_stats()[name]
    n = s["alerts"]
    crit = f", {s['critical']} critical" if s["critical"] else ""
    return f"{n} alert{'s' if n != 1 else ''}{crit} · {s['frames']} frame{'s' if s['frames'] != 1 else ''}"


sc_map = scenarios()
names = ([n for n, s in sc_map.items() if s.source != "video"] + [n for n, s in sc_map.items() if s.source == "video"]
         + [CUSTOM])          # authored scenarios first, then ones generated from real video
ss = st.session_state
ss.setdefault("page", "pick")
if ss.get("choice") not in names:
    ss["choice"] = "full_day" if "full_day" in names else names[0]


def go(page: str) -> None:
    ss["page"] = page


# ====================================================================== PAGE 1: pick a scenario
if ss["page"] == "pick":
    st.markdown('<div class="hero"><h1>Drone Security Analyst</h1>'
                '<p>Docked-drone patrol: alerts and searchable memory</p></div>', unsafe_allow_html=True)
    _, mid, _ = st.columns([1, 2, 1])
    with mid:
        st.markdown(f'<div class="pick-title">Select a {THING.lower()}</div>'
                    f'<div class="pick-lead">Each {THING.lower()} is a simulated day of drone telemetry and video-frame '
                    f'descriptions. Open the list, pick one, then run the analysis.</div>', unsafe_allow_html=True)
        choice = st.selectbox(THING, names, index=names.index(ss["choice"]), key="choice_box",
                              format_func=lambda n: f"{label_of(n)}   ·   {meta_of(n)}")
        ss["choice"] = choice
        if choice == CUSTOM:
            title, desc = "Write your own frames", "Type frames and telemetry below and the agent analyses them."
        else:
            title, desc = sc_map[choice].title, sc_map[choice].description
        st.markdown(f'<div class="detail"><div class="cap">Selected</div><h3>{esc(title)}</h3><p>{esc(desc)}</p></div>',
                    unsafe_allow_html=True)
        if choice == CUSTOM:
            c1, c2 = st.columns(2)
            c1.text_area("Frames: one per line, time then description", height=170, key="frames_text", value=(
                "00:00:00 Person standing near the main gate\n00:00:30 Person standing near the main gate\n"
                "00:01:00 Person standing near the main gate\n00:01:30 Driveway empty"))
            c2.text_area("Telemetry: time location: x, altitude: m, battery: %", height=170, key="tel_text", value=(
                "00:00:00 location: main gate, altitude: 30, battery: 90\n"
                "00:01:00 location: main gate, altitude: 30, battery: 88"))
        b1, b2, b3 = st.columns([1, 1, 1])
        b2.button("Run analysis", type="primary", width="stretch", on_click=go, args=("results",))
    st.stop()

# ====================================================================== PAGE 2: results
choice = ss["choice"]
st.markdown(f'<div class="topbar"><b>Drone Security Analyst</b><span>Docked-drone patrol</span>'
            f'<span class="site">{esc(SITE_NAME)}</span></div>', unsafe_allow_html=True)
top_l, top_r = st.columns([5, 1])
with top_l:
    src_tag = ("Typed by you" if choice == CUSTOM else
               "Real footage, read by a detector" if sc_map[choice].source == "video" else "Authored scenario")
    st.markdown(f'<div class="crumb">{THING}s / {esc(label_of(choice))} &nbsp;·&nbsp; {src_tag}</div>',
                unsafe_allow_html=True)
    if choice == CUSTOM:
        title, desc = "Your own frames", "Analysed from the frames and telemetry you typed."
    else:
        title, desc = sc_map[choice].title, sc_map[choice].description
    st.markdown(f'<div class="rtitle">{esc(title)}</div><div class="rdesc">{esc(desc)}</div>', unsafe_allow_html=True)
top_r.button(f"Change {THING.lower()}", width="stretch", on_click=go, args=("pick",))

from pathlib import Path
_clip = next((f for f in Path(__file__).parent.joinpath("media").glob(f"{choice}.*")), None) if choice != CUSTOM else None
if _clip is not None:
    with st.expander("Watch the source clip the detector read", expanded=False):
        st.video(str(_clip))

stats_box = st.container()          # filled in once the analysis (and replay position) are known
summary_box = st.container()
left, right = st.columns([3, 1], gap="large")

with right:
    st.markdown('<div class="sidehead">Site settings</div>', unsafe_allow_html=True)
    with st.container(border=True):
        s1, s2 = st.columns(2)
        night_start = s1.text_input("Night starts", "22:00")
        night_end = s2.text_input("Night ends", "05:00")
        loiter_default = int(sc_map[choice].config.get("loiter_seconds", 60)) if choice != CUSTOM else 60
        loiter = st.number_input("Loitering (seconds)", 5, 600, loiter_default, 5, key=f"loiter_{choice}",
                                 help="How long a person may stay in one place before an alert.")
        known_default = ", ".join(sc_map[choice].config.get("known_vehicles", [])) if choice != CUSTOM else ""
        known = st.text_input("Known vehicles", known_default, key=f"known_{choice}",
                              help="Comma separated, e.g. white toyota camry. Known vehicles never raise repeat-visit alerts.")
        restricted = st.text_input("Restricted zones", "back door, fence line, roof, backyard",
                                   help="Comma separated. A person here raises an alert.")
        llm = llm_client()
        use_llm = st.toggle("Use Gemini for answers", value=True) if llm is not None else False

try:
    cfg = SiteConfig(night_start=parse_clock(night_start), night_end=parse_clock(night_end),
                     loiter_seconds=int(loiter),
                     known_vehicles=tuple(k.strip().lower() for k in known.split(",") if k.strip()),
                     restricted_zones=frozenset(z.strip().lower() for z in restricted.split(",") if z.strip()))
except ValueError as e:
    st.error(f"Check the times in site settings: {e}")
    st.stop()

if choice == CUSTOM:
    try:
        telemetry = parse_telemetry_lines(ss.get("tel_text", ""))
        frames = parse_frame_lines(ss.get("frames_text", ""))
    except ValueError as e:
        st.error(str(e))
        st.stop()
    analysis = Analyst(cfg).run(telemetry, frames)
else:
    sc = sc_map[choice]
    analysis = Analyst(cfg).run(sc.telemetry, sc.frames)

if not analysis.frames and not analysis.telemetry:
    st.info("Add at least one frame or telemetry line.")
    st.stop()

moments = sorted({r.raw.t for r in analysis.frames} | {a.t for a in analysis.alerts} | {analysis.end_t})
labels_t = [fmt_clock(t, True) for t in moments]
with left:
    now_label = st.select_slider("Replay: show only what the agent knew up to", options=labels_t, value=labels_t[-1])
T = parse_clock(now_label)

logs = [l for l in analysis.logs if l.t <= T]
alerts = sorted([a for a in analysis.alerts if a.t <= T], key=lambda a: (a.t, SEV_ORDER.index(a.severity)))
ents = {k: e for k, e in analysis.entities.items() if e.visits and e.visits[0].start <= T and e.kind != "state"}
frames_up = [r for r in analysis.frames if r.raw.t <= T]
index = FrameIndex().add_analysis(analysis)
agent = Agent(analysis, index, llm if use_llm else None)

with summary_box:
    summary = agent.summary()
    st.markdown(f'<div class="summary">{esc(summary.text)}</div>', unsafe_allow_html=True)
with stats_box:
    unread = [r for r in frames_up if r.parsed.unparsed]
    n_det = sum(1 for r in frames_up for d in r.parsed.detections if d.kind != "state")
    merged = max(n_det - len(ents), 0)
    cells = [("Frames processed", len(frames_up), ""), ("Subjects tracked", len(ents), ""),
             ("Alerts", len(alerts), "r" if alerts else ""), ("Needs review", len(unread), "")]
    st.markdown('<div class="stats">' + "".join(
        f'<div class="stat {c}"><div class="n">{n}</div><div class="l">{l}</div></div>' for l, n, c in cells) + '</div>'
        f'<div class="crumb">{merged} repeat sighting{"s" if merged != 1 else ""} matched to subjects already tracked, '
        f'so no duplicate alerts were raised for them.</div>', unsafe_allow_html=True)

with left:
    tab_alerts, tab_log, tab_index, tab_ask = st.tabs(
        [f"Alerts ({len(alerts)})", "Activity log", "Frame index", "Ask the agent"])

    # ------------------------------------------------------------------------------- alerts
    with tab_alerts:
        shown = st.segmented_control("Severity", [s.capitalize() for s in SEV_ORDER], selection_mode="multi",
                                     default=[s.capitalize() for s in SEV_ORDER], key="sev_filter")
        shown = {s.lower() for s in (shown or [])}
        frame_text = {r.raw.frame_id: r.raw for r in analysis.frames}
        cards = []
        for a in alerts:
            if a.severity not in shown:
                continue
            ev = "".join(f"<div>{fmt_clock(frame_text[f].t, True)} &nbsp; {esc(frame_text[f].text)}</div>"
                         for f in a.frame_ids if f in frame_text)
            ev_html = (f"<details><summary>Evidence ({len(a.frame_ids)} frame{'s' if len(a.frame_ids) != 1 else ''})"
                       f"</summary>{ev}</details>") if ev else ""
            clean_title = re.sub(r",\s*\d{2}:\d{2}\.?$", "", a.title)
            cards.append(
                f'<div class="alert {a.severity}"><div class="bar"></div><div class="in">'
                f'<div class="hd"><span class="sev {a.severity}">{a.severity}</span><h4>{esc(clean_title)}</h4>'
                f'<span class="time">{fmt_clock(a.t)}</span></div><p>{esc(a.details)}</p>'
                f'<div class="rec"><b>Recommended:</b> {esc(a.recommendation)}</div>{ev_html}</div></div>')
        if cards:
            st.markdown("".join(cards), unsafe_allow_html=True)
        else:
            st.info("No alerts so far." if not alerts else "No alerts match the filter.")

    # ------------------------------------------------------------------------------------- log
    with tab_log:
        def subject_of(l) -> str:
            e = analysis.entities.get(l.entity_id) if l.entity_id else None
            if e is None:
                return "-"
            if len(e.visits) > 1:
                n = sum(1 for v in e.visits if v.start <= l.t)
                return f"{e.name()}, visit {max(n, 1)}"
            return e.name()

        show_cont = st.toggle("Show repeated sightings (\"still at ...\")", value=False)
        rows = [{"Time": fmt_clock(l.t, True), "Event": l.text, "Subject": subject_of(l), "Zone": (l.zone or "").capitalize()}
                for l in logs if show_cont or l.level == "event"]
        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch", height=440)

    # ------------------------------------------------------------------------------------ index
    with tab_index:
        mode = st.radio("Search by", ["Object or text", "Time range"], horizontal=True)
        preset = None
        if mode == "Object or text":
            chips = st.columns(4)
            for col, (label, q) in zip(chips, [("All truck events", "truck"), ("All people", "person"),
                                               ("All vehicles", "vehicles"), ("Gate events", "gate")]):
                if col.button(label, key=f"chip_{q}", width="stretch"):
                    preset = q
            q = st.text_input("Object or text (e.g. truck, blue truck, person at the main gate, smoke)",
                              value=preset or "truck")
            hits = index.by_object(q, end=T) or [h for h in index.search(q, limit=200) if h["t"] <= T]
            rows = []
            for h in hits:
                fr = index.frame(h["frame_id"]) if h.get("frame_id") is not None else None
                rows.append({"Time": h["clock"], "Frame text": h["text"], "Objects": h.get("name") or "-",
                             "Drone at": (h.get("drone_location") or "").capitalize(),
                             "Battery": f"{fr['battery']:.0f}%" if fr and fr.get("battery") is not None else "-"})
        else:
            opts = [fmt_clock(r.raw.t, True) for r in analysis.frames] or labels_t
            c1, c2 = st.columns(2)
            lo = c1.selectbox("From", opts, index=0)
            hi = c2.selectbox("To", opts, index=len(opts) - 1)
            hits = index.by_time(parse_clock(lo), min(parse_clock(hi), T))
            rows = [{"Time": h["clock"], "Frame text": h["text"],
                     "Objects": ", ".join(d["name"] for d in h["detections"]) or "-",
                     "Drone at": (h["drone_location"] or "").capitalize(),
                     "Battery": f"{h['battery']:.0f}%" if h.get("battery") is not None else "-"} for h in hits]
        st.caption(f"{len(rows)} matching frames")
        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch", height=380)
        if unread:
            with st.expander(f"{len(unread)} frame(s) need review: stored, but not searchable by object"):
                for r in unread:
                    st.markdown(f"`{fmt_clock(r.raw.t, True)}` {esc(r.raw.text)}", unsafe_allow_html=True)

    # ------------------------------------------------------------------------------------- ask
    with tab_ask:
        st.caption("Ask a follow-up question. The agent answers from what it tracked and shows the frames it used.")
        examples = ["What objects were in the video?", "How many times did the blue truck enter?",
                    "Any alerts at night?", "What happened at 14:20?", "Was there a dog?", "Show all truck events"]
        cols = st.columns(3)
        asked = None
        for i, ex in enumerate(examples):
            if cols[i % 3].button(ex, key=f"ex_{i}", width="stretch"):
                asked = ex
        typed = st.chat_input("Ask about the footage...")
        question = typed or asked
        hist = st.session_state.setdefault("history", [])
        if question:
            hist.append((question, agent.answer(question)))
        for q, ans in reversed(hist[-6:]):
            with st.chat_message("user"):
                st.write(q)
            with st.chat_message("assistant"):
                st.write(ans.text)
                if ans.evidence:
                    with st.expander(f"Evidence ({len(ans.evidence)})"):
                        st.dataframe(pd.DataFrame([{k: e.get(k) for k in ("clock", "text", "zone", "action") if k in e}
                                                   for e in ans.evidence[:50]]), hide_index=True, width="stretch")
