"""
dashboard/app.py
=================
VerdantWorks IoT — Multi-Domain Streamlit Monitoring Dashboard

Tabs
----
    Domain 1: Machine Health & Predictive Maintenance  (active)
    Domain 2: Environmental Monitoring                 (coming — placeholder)
    Domain 3: Energy & Utilities                       (coming — placeholder)
    Domain 4: Production Quality Control               (coming — placeholder)
    Security : Threat model and mitigation summary

Run with:
    streamlit run dashboard/app.py
"""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import streamlit as st

# ── Page configuration ────────────────────────────────────────────────────────
st.set_page_config(
    page_title="VerdantWorks IoT — Helix Park",
    page_icon="🏭",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ── Custom CSS (premium dark-industrial look) ─────────────────────────────────
st.markdown("""
<style>
    /* Main background */
    .stApp { background-color: #0F1117; }
    /* Metric card borders */
    [data-testid="metric-container"] {
        background: #1A1D27;
        border: 1px solid #2E3250;
        border-radius: 10px;
        padding: 12px;
    }
    /* Status badge helpers */
    .badge-critical { color: #E63946; font-weight: 700; }
    .badge-warning  { color: #F4A261; font-weight: 700; }
    .badge-normal   { color: #2EC4B6; font-weight: 700; }
    /* Section headers */
    .domain-header {
        font-size: 1.1rem;
        font-weight: 600;
        color: #A8B2D8;
        border-bottom: 1px solid #2E3250;
        padding-bottom: 6px;
        margin-bottom: 14px;
    }
</style>
""", unsafe_allow_html=True)

# ── Sidebar ───────────────────────────────────────────────────────────────────
with st.sidebar:
    st.image("https://img.icons8.com/fluency/64/factory.png", width=64)
    st.title("VerdantWorks IoT")
    st.caption("Helix Park Smart City — Industrial Monitoring")
    st.divider()
    uploaded = st.file_uploader("📂 Upload CSV (optional)", type=["csv"])
    st.divider()
    st.markdown("**System Status**")
    st.success("Simulation mode active")
    st.info("MQTT: broker.hivemq.com:1883")
    st.divider()
    st.caption("Run `python main.py --offline` to generate data.")

# ── Tabs ──────────────────────────────────────────────────────────────────────
tab1, tab2, tab3, tab4, tab_sec = st.tabs([
    "🔧 Machine Health",
    "🌫️ Environmental",
    "⚡ Energy",
    "🎯 Quality Control",
    "🔒 Security",
])


# ─────────────────────────────────────────────────────────────────────────────
# TAB 1 — Machine Health & Predictive Maintenance
# ─────────────────────────────────────────────────────────────────────────────
with tab1:
    st.header("Machine Health & Predictive Maintenance")
    st.caption(
        "Continuous machine telemetry from press-01, cnc-02, pump-03. "
        "Bearing-wear and thermal overload fault episodes are injected to "
        "simulate realistic VerdantWorks operating conditions."
    )

    # ── Load data ─────────────────────────────────────────────────────────────
    DATA_PATH    = "outputs/machine_analysed.csv"
    SUMMARY_PATH = "outputs/machine_summary.json"

    source = uploaded if uploaded else DATA_PATH

    try:
        df = pd.read_csv(source)
    except FileNotFoundError:
        st.error(
            "No data found. Run `python main.py --offline` first to generate the dataset.",
            icon="⚠️",
        )
        st.stop()

    # Import analytics here (avoids streamlit module-level import issues)
    import sys
    sys.path.insert(0, str(Path(__file__).parent.parent))
    from analytics.machine_analytics import add_analytics, summary

    df["timestamp"] = pd.to_datetime(df["timestamp"])
    analysed = add_analytics(df)

    # ── Sidebar filters ───────────────────────────────────────────────────────
    with st.sidebar:
        st.markdown("**Domain 1 Filters**")
        machine_filter = st.multiselect(
            "Machine", options=sorted(analysed["machine_id"].unique()),
            default=sorted(analysed["machine_id"].unique()),
        )
        status_filter = st.multiselect(
            "Status", ["NORMAL", "WARNING", "CRITICAL"],
            default=["NORMAL", "WARNING", "CRITICAL"],
        )

    filtered = analysed[
        analysed["machine_id"].isin(machine_filter)
        & analysed["status"].isin(status_filter)
    ]

    # ── KPI cards ─────────────────────────────────────────────────────────────
    kpis = summary(df)
    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Total Readings",   kpis["total_readings"])
    c2.metric("🚨 Critical Events", kpis["critical_events"],
              delta=f"-{kpis['critical_events']} vs target 0", delta_color="inverse")
    c3.metric("⚠️ Warnings",       kpis["warning_events"])
    c4.metric("Max Vibration",    f"{kpis['max_vibration_g']:.3f} g")
    c5.metric("Mean Risk Score",  f"{kpis['mean_risk_score']:.1f} / 100")

    # ── Risk score alert banner ────────────────────────────────────────────────
    if kpis["critical_events"] > 0:
        st.error(
            f"🚨 **{kpis['critical_events']} CRITICAL events detected.** "
            "Recommend immediate inspection: bearing alignment, motor cooling, current draw.",
            icon="🚨",
        )
    elif kpis["warning_events"] > 0:
        st.warning(
            f"⚠️ {kpis['warning_events']} warning events detected. "
            "Schedule preventive maintenance within 48 hours.",
        )
    else:
        st.success("✅ All machines operating within normal parameters.")

    st.divider()

    # ── Trend charts ──────────────────────────────────────────────────────────
    press = filtered[filtered["machine_id"] == "press-01"].set_index("timestamp")

    st.markdown('<p class="domain-header">📈 Sensor Trends — press-01</p>',
                unsafe_allow_html=True)

    col_l, col_r = st.columns(2)

    with col_l:
        st.subheader("Temperature (°C)")
        if not press.empty:
            import altair as alt
            temp_chart = (
                alt.Chart(press.reset_index())
                .transform_fold(["temperature_c", "temp_ma_10"],
                                as_=["metric", "value"])
                .mark_line()
                .encode(
                    x=alt.X("timestamp:T", title="Time"),
                    y=alt.Y("value:Q", title="°C"),
                    color=alt.Color("metric:N",
                        scale=alt.Scale(range=["#4C9BE8", "#F4A261"])),
                )
                .properties(height=200)
            )
            # Threshold rules
            warn_rule = (
                alt.Chart(pd.DataFrame({"y": [75.0]}))
                .mark_rule(color="#F4A261", strokeDash=[4, 2])
                .encode(y="y:Q")
            )
            crit_rule = (
                alt.Chart(pd.DataFrame({"y": [85.0]}))
                .mark_rule(color="#E63946", strokeDash=[4, 2])
                .encode(y="y:Q")
            )
            st.altair_chart(temp_chart + warn_rule + crit_rule,
                            use_container_width=True)
        else:
            st.info("No data for selected filters.")

    with col_r:
        st.subheader("Vibration (g)")
        if not press.empty:
            vib_chart = (
                alt.Chart(press.reset_index())
                .transform_fold(["vibration_g", "vibration_ma_10"],
                                as_=["metric", "value"])
                .mark_line()
                .encode(
                    x=alt.X("timestamp:T", title="Time"),
                    y=alt.Y("value:Q", title="g"),
                    color=alt.Color("metric:N",
                        scale=alt.Scale(range=["#4C9BE8", "#F4A261"])),
                )
                .properties(height=200)
            )
            vib_warn = (
                alt.Chart(pd.DataFrame({"y": [1.20]}))
                .mark_rule(color="#F4A261", strokeDash=[4, 2])
                .encode(y="y:Q")
            )
            vib_crit = (
                alt.Chart(pd.DataFrame({"y": [1.80]}))
                .mark_rule(color="#E63946", strokeDash=[4, 2])
                .encode(y="y:Q")
            )
            st.altair_chart(vib_chart + vib_warn + vib_crit,
                            use_container_width=True)

    # Risk score full-width
    st.subheader("Composite Risk Score (0–100)")
    if not press.empty:
        risk_chart = (
            alt.Chart(press.reset_index())
            .mark_area(
                line={"color": "#E63946"},
                color=alt.Gradient(
                    gradient="linear",
                    stops=[
                        alt.GradientStop(color="#E6394630", offset=0),
                        alt.GradientStop(color="#E6394680", offset=1),
                    ],
                    x1=1, x2=1, y1=1, y2=0,
                ),
            )
            .encode(
                x=alt.X("timestamp:T", title="Time"),
                y=alt.Y("risk_score:Q", title="Risk Score", scale=alt.Scale(domain=[0, 100])),
            )
            .properties(height=180)
        )
        st.altair_chart(risk_chart, use_container_width=True)

    st.divider()

    # ── Current draw chart ────────────────────────────────────────────────────
    st.subheader("Current Draw (A) — All Machines")
    current_pivot = (
        filtered.pivot_table(
            index="timestamp", columns="machine_id",
            values="current_a", aggfunc="mean",
        )
    )
    if not current_pivot.empty:
        st.line_chart(current_pivot)

    # ── Event log ─────────────────────────────────────────────────────────────
    st.divider()
    st.subheader("⚡ Recent Events (last 30 readings)")
    display_cols = [
        "timestamp", "machine_id", "temperature_c", "vibration_g",
        "current_a", "rpm", "risk_score", "status",
    ]
    st.dataframe(
        filtered[display_cols].tail(30).style.map(
            lambda v: "color: #E63946; font-weight:bold" if v == "CRITICAL"
                      else ("color: #F4A261; font-weight:bold" if v == "WARNING" else ""),
            subset=["status"],
        ),
        use_container_width=True,
        hide_index=True,
    )

    # ── Anomaly detection summary ─────────────────────────────────────────────
    with st.expander("🔍 Anomaly Detection Details"):
        from analytics.machine_analytics import detect_anomalies
        anomalies = detect_anomalies(df)
        if anomalies.empty:
            st.success("No sustained anomaly windows detected.")
        else:
            st.warning(f"{len(anomalies)} anomalous readings detected.")
            st.dataframe(anomalies[display_cols + ["anomaly_type"]].head(20),
                         use_container_width=True, hide_index=True)

    # ── Summary JSON ──────────────────────────────────────────────────────────
    with st.expander("📊 Raw KPI Summary (JSON)"):
        st.json(kpis)


# ─────────────────────────────────────────────────────────────────────────────
# TABs 2–4 — Placeholder panels
# ─────────────────────────────────────────────────────────────────────────────
for _tab, _domain, _sensors, _icon in [
    (tab2, "Environmental Monitoring & Worker Safety",
     "CO, CO₂, VOC, PM2.5, noise, gas-leak detectors", "🌫️"),
    (tab3, "Energy & Utilities Management",
     "Per-machine power (kW), water flow, compressed air, HVAC state", "⚡"),
    (tab4, "Production Line & Quality Control",
     "Weight, pressure, proximity, optical barrier, conveyor speed", "🎯"),
]:
    with _tab:
        st.header(f"{_icon} {_domain}")
        st.info(
            f"**Domain coming soon.** Sensors: {_sensors}. "
            "Implementation follows in the next sprint.",
            icon="🔧",
        )


# ─────────────────────────────────────────────────────────────────────────────
# Security tab
# ─────────────────────────────────────────────────────────────────────────────
with tab_sec:
    st.header("🔒 Security Evaluation")
    st.caption("STRIDE threat model | GDPR obligations | Implemented and planned mitigations")

    try:
        from security.tls_config import get_security_summary
        sec = get_security_summary()

        col_a, col_b = st.columns(2)
        with col_a:
            st.subheader("✅ Implemented in Artefact")
            for item in sec["implemented_in_artefact"]:
                st.markdown(f"- {item}")
        with col_b:
            st.subheader("🔧 Required for Production")
            for item in sec["required_for_production"]:
                st.markdown(f"- {item}")

        st.divider()
        tls_status = "✅ Ready" if sec["tls_ready"] else "⚠️ Certificates not present (simulation mode)"
        st.metric("TLS Certificate Status", tls_status)

    except ImportError as e:
        st.error(f"Security module import error: {e}")

    st.divider()
    st.subheader("STRIDE Threat Model Summary")
    stride_data = {
        "Threat": ["Spoofing", "Tampering", "Repudiation", "Information Disclosure",
                   "Denial of Service", "Elevation of Privilege"],
        "Example Attack": [
            "Fake sensor publishes false safety data",
            "MITM modifies temperature readings in transit",
            "No audit trail — device denies publishing bad data",
            "Shift patterns inferred from machine telemetry",
            "Compromised device floods broker with messages",
            "Dashboard write access sends rogue actuator commands",
        ],
        "Mitigation": [
            "mTLS client certificates per device",
            "TLS 1.3 transport; payload HMAC signing",
            "Broker-side message logging with device cert",
            "Topic ACLs; dead-band filter; data minimisation",
            "Per-client rate limiting; QoS 1 queuing",
            "Separate pub/sub credentials; read-only dashboard role",
        ],
        "Status": [
            "Production only", "Production only", "Production only",
            "Partial (dead-band implemented)", "Production only", "Production only",
        ],
    }
    st.dataframe(pd.DataFrame(stride_data), use_container_width=True, hide_index=True)
