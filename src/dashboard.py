"""
Dashboard-Modul: Gesamtauswertung und klassenweise Analyse.
Kombiniert neue Einzelstimmen-Daten mit alten session_logs.
"""

import streamlit as st
import pandas as pd
import plotly.graph_objects as go
import plotly.express as px
import src.db as db


def draw_dashboard():
    """Zeichnet das vollständige Dashboard mit Tabs für Gesamt- und Klassenansicht."""
    # Daten laden
    votes_df = db.get_new_votes_df()  # Einzelstimmen (neues System)
    sessions_df = db.get_aggregated_sessions_df()  # Aggregiert nach Session
    legacy_df = db.get_legacy_df()  # Alte session_logs

    has_new_data = not votes_df.empty or not sessions_df.empty
    has_legacy = not legacy_df.empty

    if not has_new_data and not has_legacy:
        st.warning("📭 Noch keine Daten vorhanden. Starte eine Kiosk-Session, um Daten zu erfassen.")
        return

    # ── Tabs ──────────────────────────────────────────────────────────────────
    tab_gesamt, tab_klassen, tab_legacy = st.tabs(["🌍 Gesamtansicht", "🏫 Klassenweise", "📂 Alte Daten"])

    with tab_gesamt:
        _draw_gesamtansicht(votes_df, legacy_df, sessions_df)

    with tab_klassen:
        _draw_klassenansicht(votes_df, sessions_df)

    with tab_legacy:
        _draw_legacy_view(legacy_df)


def _build_combined_vote_summary(votes_df: pd.DataFrame, legacy_df: pd.DataFrame) -> pd.DataFrame:
    """Kombiniert neue Einzelstimmen und alte Session-Logs nach Datum, Phase und Stimmung."""
    frames = []
    if not votes_df.empty and {"date", "phase", "vote"}.issubset(votes_df.columns):
        new_grouped = votes_df.groupby(["date", "phase", "vote"]).size().reset_index(name="count")
        frames.append(new_grouped)

    if not legacy_df.empty and {"date", "phase"}.issubset(legacy_df.columns):
        legacy_rows = []
        vote_col_map = {"gut_count": "Gut", "mittel_count": "Mittel", "schlecht_count": "Schlecht"}
        for _, row in legacy_df.iterrows():
            for col_name, vote_label in vote_col_map.items():
                cnt = int(row.get(col_name, 0) or 0)
                if cnt > 0:
                    legacy_rows.append({"date": row["date"], "phase": row["phase"], "vote": vote_label, "count": cnt})
        if legacy_rows:
            frames.append(pd.DataFrame(legacy_rows))

    if not frames:
        return pd.DataFrame(columns=["date", "phase", "vote", "count"])
    combined = pd.concat(frames, ignore_index=True)
    combined["date"] = pd.to_datetime(combined["date"]).dt.date
    return combined


# ---------------------------------------------------------------------------
# Tab 1: Gesamtansicht
# ---------------------------------------------------------------------------


def _draw_gesamtansicht(votes_df, legacy_df, sessions_df):
    st.subheader("🌍 Gesamtauswertung (alle Klassen)")

    # Kombinierte Gesamtzahlen aus neuen Votes
    if not votes_df.empty:
        gut_neu = int((votes_df["vote"] == "Gut").sum())
        mittel_neu = int((votes_df["vote"] == "Mittel").sum())
        schlecht_neu = int((votes_df["vote"] == "Schlecht").sum())
    else:
        gut_neu = mittel_neu = schlecht_neu = 0

    # Legacy-Summen dazurechnen
    if not legacy_df.empty:
        gut_alt = int(legacy_df["gut_count"].sum())
        mittel_alt = int(legacy_df["mittel_count"].sum())
        schlecht_alt = int(legacy_df["schlecht_count"].sum())
    else:
        gut_alt = mittel_alt = schlecht_alt = 0

    gut_total = gut_neu + gut_alt
    mittel_total = mittel_neu + mittel_alt
    schlecht_total = schlecht_neu + schlecht_alt
    total_votes = gut_total + mittel_total + schlecht_total

    # ── KPIs ──────────────────────────────────────────────────────────────────
    st.markdown("### 📈 Kennzahlen")
    kpi1, kpi2, kpi3, kpi4 = st.columns(4)

    pct_gut = round((gut_total / total_votes) * 100, 1) if total_votes > 0 else 0.0
    pct_mittel = round((mittel_total / total_votes) * 100, 1) if total_votes > 0 else 0.0
    pct_schlecht = round((schlecht_total / total_votes) * 100, 1) if total_votes > 0 else 0.0
    kpi1.metric("Anteil 'Gut' 😃", f"{pct_gut}%")
    kpi2.metric("Anteil 'Mittel' 😐", f"{pct_mittel}%")
    kpi3.metric("Anteil 'Schlecht' ☹️", f"{pct_schlecht}%")
    kpi4.metric("Sessions gesamt", len(sessions_df) + len(legacy_df) if not legacy_df.empty else len(sessions_df))

    st.markdown("---")

    # ── Tortendiagramm Gesamt ─────────────────────────────────────────────────
    st.subheader("Stimmungsverteilung gesamt")
    if total_votes > 0:
        fig = go.Figure(
            data=[
                go.Pie(
                    labels=["Gut", "Mittel", "Schlecht"],
                    values=[gut_total, mittel_total, schlecht_total],
                    marker=dict(colors=["#2ecc71", "#f39c12", "#e74c3c"]),
                    hole=0.4,
                    textinfo="label+percent",
                    hovertemplate="%{label}: %{percent}<extra></extra>",
                )
            ]
        )
        fig.update_layout(margin=dict(t=10, b=10), height=350)
        st.plotly_chart(fig, width="stretch")
    else:
        st.info("Noch keine abgegebenen Stimmen vorhanden.")

    combined_df = _build_combined_vote_summary(votes_df, legacy_df)

    # ── Zeitlicher Verlauf (neue + alte Daten mit Datum) ──────────────────────
    if not combined_df.empty:
        st.markdown("---")
        st.subheader("📅 Verlauf über Zeit")

        # Datum-Filter (Von / Bis)
        min_d = combined_df["date"].min()
        max_d = combined_df["date"].max()
        col_from, col_to = st.columns(2)
        with col_from:
            start_d = st.date_input(
                "Von",
                value=min_d,
                key="gesamt_date_from",
            )
        with col_to:
            end_d = st.date_input(
                "Bis",
                value=max_d,
                key="gesamt_date_to",
            )

        if start_d > end_d:
            st.warning("⚠️ Startdatum liegt nach dem Enddatum.")
            filtered = pd.DataFrame()
        else:
            filtered = combined_df[(combined_df["date"] >= start_d) & (combined_df["date"] <= end_d)]

        if not filtered.empty:
            daily = filtered.groupby(["date", "vote"], as_index=False)["count"].sum()
            daily = daily.sort_values("date")
            day_totals = daily.groupby("date")["count"].transform("sum")
            daily["pct"] = ((daily["count"] / day_totals) * 100).round(1)
            daily["pct_label"] = daily["pct"].map(lambda v: f"{v}%")
            daily["date_label"] = pd.to_datetime(daily["date"]).dt.strftime("%d.%m.%Y")
            ordered_dates = list(dict.fromkeys(daily["date_label"]))
            fig_line = px.bar(
                daily,
                x="date_label",
                y="pct",
                color="vote",
                text="pct_label",
                category_orders={"date_label": ordered_dates, "vote": ["Gut", "Mittel", "Schlecht"]},
                color_discrete_map={"Gut": "#2ecc71", "Mittel": "#f39c12", "Schlecht": "#e74c3c"},
                barmode="stack",
                labels={"date_label": "Datum", "pct": "Anteil (%)", "vote": "Stimmung"},
            )
            fig_line.update_traces(hovertemplate="Datum: %{x}<br>%{fullData.name}: %{y:.1f}%<extra></extra>")
            fig_line.update_layout(
                margin=dict(t=10, b=10),
                height=300,
                xaxis=dict(type="category"),
                yaxis=dict(range=[0, 100], ticksuffix="%"),
            )
            st.plotly_chart(fig_line, width="stretch")
        else:
            st.info("Keine Stimmen im gewählten Zeitraum.")

    # ── Phase-Vergleich ───────────────────────────────────────────────────────
    if not combined_df.empty:
        st.markdown("---")
        st.subheader("🕐 Vergleich: Ankunft vs. Abgang")

        phase_counts = combined_df.groupby(["phase", "vote"], as_index=False)["count"].sum()
        if not phase_counts.empty:
            phase_totals = phase_counts.groupby("phase")["count"].transform("sum")
            phase_counts["pct"] = ((phase_counts["count"] / phase_totals) * 100).round(1)
            phase_counts["pct_label"] = phase_counts["pct"].map(lambda v: f"{v}%")
            fig_phase = px.bar(
                phase_counts,
                x="phase",
                y="pct",
                color="vote",
                text="pct_label",
                color_discrete_map={"Gut": "#2ecc71", "Mittel": "#f39c12", "Schlecht": "#e74c3c"},
                barmode="group",
                labels={"phase": "Phase", "pct": "Anteil (%)", "vote": "Stimmung"},
            )
            fig_phase.update_traces(hovertemplate="Phase: %{x}<br>%{fullData.name}: %{y:.1f}%<extra></extra>")
            fig_phase.update_layout(
                margin=dict(t=10, b=10),
                height=300,
                yaxis=dict(range=[0, 100], ticksuffix="%"),
            )
            st.plotly_chart(fig_phase, width="stretch")


# ---------------------------------------------------------------------------
# Tab 2: Klassenweise
# ---------------------------------------------------------------------------


def _draw_klassenansicht(votes_df, sessions_df):
    st.subheader("🏫 Auswertung nach Klasse")

    if votes_df.empty and sessions_df.empty:
        st.info("Noch keine Daten aus dem neuen Klassen-System vorhanden.")
        return

    class_set = set()
    phase_set = set()
    dates = []
    for df in (votes_df, sessions_df):
        if not df.empty:
            if "class_name" in df.columns:
                class_set.update(df["class_name"].dropna().unique())
            if "phase" in df.columns:
                phase_set.update(df["phase"].dropna().unique())
            if "date" in df.columns:
                dates.extend(pd.to_datetime(df["date"]).dt.date.dropna().tolist())

    available_classes = sorted(class_set, key=str.casefold)
    available_phases = sorted(phase_set)

    # Filter: Klasse & Phase
    col_f1, col_f2 = st.columns(2)
    with col_f1:
        selected_classes = st.multiselect(
            "Klassen wählen",
            available_classes,
            default=available_classes,
            key="klassen_filter",
        )
    with col_f2:
        selected_phases = st.multiselect(
            "Phase wählen",
            available_phases,
            default=available_phases,
            key="phase_filter",
        )

    # Datum-Filter (Von / Bis)
    start_d = end_d = None
    if dates:
        min_d = min(dates)
        max_d = max(dates)
        col_d1, col_d2 = st.columns(2)
        with col_d1:
            start_d = st.date_input(
                "Von",
                value=min_d,
                key="klassen_date_from",
            )
        with col_d2:
            end_d = st.date_input(
                "Bis",
                value=max_d,
                key="klassen_date_to",
            )

    date_invalid = start_d is not None and end_d is not None and start_d > end_d
    if date_invalid:
        st.warning("⚠️ Startdatum liegt nach dem Enddatum.")
        filtered = pd.DataFrame()
    elif not votes_df.empty:
        votes_dates = pd.to_datetime(votes_df["date"]).dt.date
        mask = votes_df["class_name"].isin(selected_classes) & votes_df["phase"].isin(selected_phases)
        if start_d is not None and end_d is not None:
            mask = mask & (votes_dates >= start_d) & (votes_dates <= end_d)
        filtered = votes_df[mask]
    else:
        filtered = pd.DataFrame()

    if filtered.empty:
        if not date_invalid:
            st.info("Keine abgegebenen Stimmen für die gewählten Filter.")
    else:
        # ── Vergleichsdiagramm: alle Klassen nebeneinander ────────────────────
        st.markdown("---")
        st.subheader("📊 Stimmungsverteilung je Klasse")

        class_summary = filtered.groupby(["class_name", "vote"]).size().reset_index(name="count")
        class_totals = class_summary.groupby("class_name")["count"].transform("sum")
        class_summary["pct"] = ((class_summary["count"] / class_totals) * 100).round(1)
        class_summary["pct_label"] = class_summary["pct"].map(lambda v: f"{v}%")
        ordered_classes = sorted(class_summary["class_name"].dropna().unique(), key=str.casefold)

        fig_class = px.bar(
            class_summary,
            x="class_name",
            y="pct",
            color="vote",
            text="pct_label",
            category_orders={"class_name": ordered_classes, "vote": ["Gut", "Mittel", "Schlecht"]},
            color_discrete_map={"Gut": "#2ecc71", "Mittel": "#f39c12", "Schlecht": "#e74c3c"},
            barmode="group",
            labels={"class_name": "Klasse", "pct": "Anteil (%)", "vote": "Stimmung"},
        )
        fig_class.update_traces(hovertemplate="Klasse: %{x}<br>%{fullData.name}: %{y:.1f}%<extra></extra>")
        fig_class.update_layout(
            margin=dict(t=10, b=10),
            height=350,
            xaxis=dict(type="category"),
            yaxis=dict(range=[0, 100], ticksuffix="%"),
        )
        st.plotly_chart(fig_class, width="stretch")

        # ── Einzelne Klassen-Karten ────────────────────────────────────────────
        st.markdown("---")
        st.subheader("🔍 Details pro Klasse")

        # In Spalten zu je 2 aufteilen (alphabetisch sortiert)
        classes_to_show = sorted(filtered["class_name"].dropna().unique(), key=str.casefold)
        cols_per_row = 2

        for i in range(0, len(classes_to_show), cols_per_row):
            cols = st.columns(cols_per_row)
            for j, cls in enumerate(classes_to_show[i : i + cols_per_row]):
                cls_data = filtered[filtered["class_name"] == cls]
                gut = int((cls_data["vote"] == "Gut").sum())
                mittel = int((cls_data["vote"] == "Mittel").sum())
                schlecht = int((cls_data["vote"] == "Schlecht").sum())
                total = gut + mittel + schlecht

                with cols[j]:
                    st.markdown(
                        "<div style='border:1px solid #dee2e6; border-radius:8px;"
                        " padding:12px 16px; margin-bottom:8px;'>",
                        unsafe_allow_html=True,
                    )
                    st.markdown(f"**🏷️ {cls}**")
                    if total > 0:
                        gut_pct = round((gut / total) * 100, 1)
                        mittel_pct = round((mittel / total) * 100, 1)
                        schlecht_pct = round((schlecht / total) * 100, 1)
                        fig_mini = go.Figure(
                            data=[
                                go.Pie(
                                    labels=["Gut", "Mittel", "Schlecht"],
                                    values=[gut, mittel, schlecht],
                                    marker=dict(colors=["#2ecc71", "#f39c12", "#e74c3c"]),
                                    hole=0.5,
                                    textinfo="percent",
                                    hovertemplate="%{label}: %{percent}<extra></extra>",
                                    showlegend=False,
                                )
                            ]
                        )
                        fig_mini.update_layout(
                            margin=dict(t=5, b=5, l=5, r=5),
                            height=200,
                        )
                        st.plotly_chart(fig_mini, width="stretch")
                        col_g, col_m, col_s = st.columns(3)
                        col_g.metric("😃", f"{gut_pct}%")
                        col_m.metric("😐", f"{mittel_pct}%")
                        col_s.metric("☹️", f"{schlecht_pct}%")
                    st.markdown("</div>", unsafe_allow_html=True)

    # ── Session-Verlauf pro Klasse ─────────────────────────────────────────────
    if not sessions_df.empty and "class_name" in sessions_df.columns:
        st.markdown("---")
        st.subheader("📋 Session-Verlauf")

        sess_mask = sessions_df["class_name"].isin(selected_classes)
        if "phase" in sessions_df.columns:
            sess_mask = sess_mask & sessions_df["phase"].isin(selected_phases)
        if start_d is not None and end_d is not None and "date" in sessions_df.columns:
            sess_dates = pd.to_datetime(sessions_df["date"]).dt.date
            sess_mask = sess_mask & (sess_dates >= start_d) & (sess_dates <= end_d)
        sess_filtered = sessions_df[sess_mask].copy()
        if not sess_filtered.empty:
            totals = sess_filtered["total_votes"].where(sess_filtered["total_votes"] > 0)
            sess_filtered["gut_pct"] = (
                ((sess_filtered["gut_count"] / totals) * 100).fillna(0.0).round(1).map(lambda v: f"{v}%")
            )
            sess_filtered["mittel_pct"] = (
                ((sess_filtered["mittel_count"] / totals) * 100).fillna(0.0).round(1).map(lambda v: f"{v}%")
            )
            sess_filtered["schlecht_pct"] = (
                ((sess_filtered["schlecht_count"] / totals) * 100).fillna(0.0).round(1).map(lambda v: f"{v}%")
            )
            display_cols = [
                "class_name",
                "phase",
                "started_at",
                "gut_pct",
                "mittel_pct",
                "schlecht_pct",
            ]
            available = [c for c in display_cols if c in sess_filtered.columns]
            st.dataframe(
                sess_filtered[available].rename(
                    columns={
                        "class_name": "Klasse",
                        "phase": "Phase",
                        "started_at": "Gestartet",
                        "gut_pct": "😃 Gut (%)",
                        "mittel_pct": "😐 Mittel (%)",
                        "schlecht_pct": "☹️ Schlecht (%)",
                    }
                ),
                width="stretch",
                hide_index=True,
            )


# ---------------------------------------------------------------------------
# Tab 3: Alte Daten (Legacy)
# ---------------------------------------------------------------------------


def _draw_legacy_view(legacy_df):
    st.subheader("📂 Alte Daten (vor Klassenstruktur)")

    if legacy_df.empty:
        st.info("Keine alten Session-Logs vorhanden.")
        return

    st.info(
        "Diese Daten stammen aus der alten Version der App (ohne Klassenstruktur). "
        "Sie werden separat angezeigt und fließen in die Gesamtstatistik ein."
    )

    gut_total = int(legacy_df["gut_count"].sum())
    mittel_total = int(legacy_df["mittel_count"].sum())
    schlecht_total = int(legacy_df["schlecht_count"].sum())
    total = gut_total + mittel_total + schlecht_total

    kpi1, kpi2, kpi3, kpi4 = st.columns(4)
    kpi1.metric("Anteil 'Gut' 😃", f"{round(gut_total / total * 100, 1)}%" if total > 0 else "0.0%")
    kpi2.metric("Anteil 'Mittel' 😐", f"{round(mittel_total / total * 100, 1)}%" if total > 0 else "0.0%")
    kpi3.metric("Anteil 'Schlecht' ☹️", f"{round(schlecht_total / total * 100, 1)}%" if total > 0 else "0.0%")
    kpi4.metric("Sessions (alt)", len(legacy_df))

    if total > 0:
        col_pie, _ = st.columns([2, 1])
        with col_pie:
            fig = go.Figure(
                data=[
                    go.Pie(
                        labels=["Gut", "Mittel", "Schlecht"],
                        values=[gut_total, mittel_total, schlecht_total],
                        marker=dict(colors=["#2ecc71", "#f39c12", "#e74c3c"]),
                        hole=0.4,
                        textinfo="label+percent",
                        hovertemplate="%{label}: %{percent}<extra></extra>",
                    )
                ]
            )
            fig.update_layout(margin=dict(t=10, b=10), height=300)
            st.plotly_chart(fig, width="stretch")

    st.markdown("---")

    with st.expander("📋 Rohdaten (alte Session-Logs)"):
        legacy_display = legacy_df.copy()
        raw_totals = legacy_display["gut_count"] + legacy_display["mittel_count"] + legacy_display["schlecht_count"]
        row_totals = raw_totals.where(raw_totals > 0)
        legacy_display["gut_pct"] = (
            ((legacy_display["gut_count"] / row_totals) * 100).fillna(0.0).round(1).map(lambda v: f"{v}%")
        )
        legacy_display["mittel_pct"] = (
            ((legacy_display["mittel_count"] / row_totals) * 100).fillna(0.0).round(1).map(lambda v: f"{v}%")
        )
        legacy_display["schlecht_pct"] = (
            ((legacy_display["schlecht_count"] / row_totals) * 100).fillna(0.0).round(1).map(lambda v: f"{v}%")
        )
        st.dataframe(
            legacy_display[["id", "timestamp", "phase", "gut_pct", "mittel_pct", "schlecht_pct"]].rename(
                columns={
                    "id": "ID",
                    "timestamp": "Zeitpunkt",
                    "phase": "Phase",
                    "gut_pct": "😃 Gut (%)",
                    "mittel_pct": "😐 Mittel (%)",
                    "schlecht_pct": "☹️ Schlecht (%)",
                }
            ),
            width="stretch",
            hide_index=True,
        )
