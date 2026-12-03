
import streamlit as st
import pandas as pd
from pathlib import Path
from io import BytesIO
import os
from dotenv import load_dotenv

from lead_engine import (
    process_with_groq,
    score_lead,
    safe_text,
    normalize_phone,
    find_possible_duplicates
)

# ==========================================
# 1. LOAD ENVIRONMENT AND SECURE API KEY
# ==========================================

load_dotenv()

# Streamlit Cloud Secrets first, local .env as fallback
try:
    GROQ_API_KEY = st.secrets["GROQ_API_KEY"]
except Exception:
    GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")

try:
    GROQ_MODEL = st.secrets["GROQ_MODEL"]
except Exception:
    GROQ_MODEL = os.getenv(
        "GROQ_MODEL",
        "openai/gpt-oss-20b"
    )

# ==========================================
# 2. PROJECT PATHS
# ==========================================

ROOT = Path(__file__).parent

DEFAULT_FILE = (
    ROOT / "data" /
    "WCR_AI_Intern_Practical_Candidate_Pack.xlsx"
)

OFFLINE_FILE = (
    ROOT / "outputs" /
    "offline_demo_processed_leads.csv"
)

MODEL_DEFAULT = GROQ_MODEL

# ==========================================
# 3. STREAMLIT PAGE CONFIGURATION
# ==========================================

st.set_page_config(
    page_title="RealtyLead AI",
    page_icon="🏡",
    layout="wide"
)

st.title("🏡 RealtyLead AI")

st.caption(
    "Groq-powered real-estate lead intelligence | "
    "Evidence-backed extraction | "
    "Explainable priority scoring"
)

# ==========================================
# 4. SIDEBAR CONFIGURATION
# ==========================================

with st.sidebar:

    st.header("Configuration")

    # Never display the actual API key
    if GROQ_API_KEY:
        st.success("Groq API: Connected")
    else:
        st.error("Groq API: Not configured")

    st.text_input(
        "Groq Model",
        value=MODEL_DEFAULT,
        disabled=True
    )

    st.caption(
        "API credentials are securely stored "
        "on the server."
    )

    st.divider()

    uploaded = st.file_uploader(
        "Upload Excel or CSV",
        type=["xlsx", "xls", "csv"]
    )

    st.caption(
        "Default workbook loads from data/ "
        "when no upload is selected."
    )

    st.divider()

    market_filter = st.text_input(
        "Filter market contains",
        ""
    )

    temp_filter = st.multiselect(
        "Lead temperature",
        ["Hot", "Warm", "Cold", "Review Required"],
        default=[
            "Hot",
            "Warm",
            "Cold",
            "Review Required"
        ]
    )


# ==========================================
# 5. READ EXCEL OR CSV FILE
# ==========================================

def read_input(file):

    if file is None:

        if not DEFAULT_FILE.exists():
            raise FileNotFoundError(
                "Default Excel workbook not found in data/ folder."
            )

        return pd.read_excel(
            DEFAULT_FILE,
            sheet_name="Lead_Data"
        ).fillna("")

    if file.name.lower().endswith(".csv"):

        return pd.read_csv(file).fillna("")

    xls = pd.ExcelFile(file)

    sheet = (
        "Lead_Data"
        if "Lead_Data" in xls.sheet_names
        else xls.sheet_names[0]
    )

    return pd.read_excel(
        file,
        sheet_name=sheet
    ).fillna("")


# ==========================================
# 6. SESSION STATE
# ==========================================

if "processed" not in st.session_state:
    st.session_state.processed = None

if "raw" not in st.session_state:
    st.session_state.raw = None


# ==========================================
# 7. MAIN APPLICATION
# ==========================================

try:

    raw = read_input(uploaded)

    required = {
        "Lead_ID",
        "Latest_Remarks"
    }

    missing = required - set(raw.columns)

    if missing:

        st.error(
            f"Missing required columns: "
            f"{', '.join(sorted(missing))}"
        )

        st.stop()

    st.session_state.raw = raw

    # --------------------------------------
    # Dashboard header
    # --------------------------------------

    c1, c2 = st.columns([2, 1])

    with c1:

        st.info(
            f"Loaded **{len(raw)} leads** "
            "from the input workbook."
        )

    with c2:

        run = st.button(
            "🚀 Analyze leads with Groq",
            type="primary",
            use_container_width=True,
            disabled=not bool(GROQ_API_KEY.strip())
        )

    if not GROQ_API_KEY.strip():

        st.warning(
            "Groq API key is not configured. "
            "The application owner must add GROQ_API_KEY "
            "in Streamlit Cloud Secrets or local .env."
        )

    # ======================================
    # 8. GROQ AI ANALYSIS
    # ======================================

    if run:

        results = []

        progress = st.progress(
            0,
            text="Starting Groq analysis..."
        )

        status = st.empty()

        for i, (_, lead) in enumerate(
            raw.iterrows(),
            start=1
        ):

            status.write(
                f"Analyzing {lead.get('Lead_ID', i)} "
                f"({i}/{len(raw)})..."
            )

            try:

                item = process_with_groq(
                    lead.to_dict(),
                    api_key=GROQ_API_KEY,
                    model=MODEL_DEFAULT
                )

                results.append(item)

            except Exception as e:

                # Failed API calls must never create fake results
                item = {

                    "Lead_ID": safe_text(
                        lead.get("Lead_ID")
                    ),

                    "Budget": "Not Available",
                    "Timeline": "Not Available",
                    "Purpose": "Not Available",

                    "Projects_Discussed": "Not Available",
                    "Location_Preference": "Not Available",

                    "Site_Visit_Status": "Not Available",
                    "Objection_or_Dependency": "Not Available",

                    "Next_Action":
                        "Manual review required because Groq analysis failed.",

                    "Lead_Temperature": "Review Required",

                    "Buying_Probability_0_100": None,
                    "Confidence_0_100": 0,

                    "Evidence": "Not Available",
                    "Suggested_WhatsApp": "Not Available",

                    "Probability_Rationale":
                        "Not scored: extraction failed.",

                    "Extraction_Status":
                        f"Error: {str(e)[:240]}",

                    "Needs_Human_Review": "Yes"
                }

                results.append(item)

            progress.progress(
                i / len(raw),
                text=f"Processed {i}/{len(raw)}"
            )

        st.session_state.processed = pd.DataFrame(
            results
        )

        status.success(
            "Analysis finished. Review rows flagged "
            "for human verification."
        )

    # ======================================
    # 9. DISPLAY OFFLINE SAMPLE
    # ======================================

    result = st.session_state.processed

    if result is None:

        st.subheader("How it works")

        st.markdown("""
        1. Upload or read the Lead_Data worksheet.
        2. Groq extracts structured facts from customer remarks.
        3. Evidence quotes are checked against original remarks.
        4. Python calculates an explainable buying-priority score.
        5. Missing information and conflicts are flagged.
        6. Export processed results to Excel or CSV.
        """)

        if OFFLINE_FILE.exists():

            st.subheader("Offline Sample Output")

            demo = pd.read_csv(
                OFFLINE_FILE
            ).fillna("")

            st.caption(
                "This is a sample output, not a live Groq run."
            )

            st.dataframe(
                demo.head(8),
                use_container_width=True,
                hide_index=True
            )

            st.download_button(
                "Download offline sample CSV",
                demo.to_csv(
                    index=False
                ).encode("utf-8-sig"),
                "offline_demo_processed_leads.csv",
                "text/csv"
            )

        st.stop()

    # ======================================
    # 10. MERGE ORIGINAL LEAD INFORMATION
    # ======================================

    meta_cols = [
        c for c in [
            "Lead_ID",
            "Client_Name",
            "Phone",
            "Market",
            "Last_Contact_Date",
            "Current_Status",
            "Recorded_Project",
            "Recorded_Budget",
            "Previous_Remarks",
            "Latest_Remarks"
        ]
        if c in raw.columns
    ]

    meta = raw[meta_cols].copy()

    result = meta.merge(
        result,
        on="Lead_ID",
        how="left",
        suffixes=("_source", "")
    )

    # Duplicate detection

    if "Phone" in result.columns:

        result["Possible_Duplicate"] = (
            find_possible_duplicates(result)
        )

    else:

        result["Possible_Duplicate"] = "No phone field"

    # ======================================
    # 11. DATA CLEANING AND FILTERING
    # ======================================

    result["Buying_Probability_0_100"] = (
        pd.to_numeric(
            result["Buying_Probability_0_100"],
            errors="coerce"
        )
    )

    result["Confidence_0_100"] = (
        pd.to_numeric(
            result["Confidence_0_100"],
            errors="coerce"
        )
    )

    filtered = result[
        result["Lead_Temperature"].isin(temp_filter)
    ].copy()

    if market_filter and "Market" in filtered.columns:

        filtered = filtered[
            filtered["Market"].astype(str).str.contains(
                market_filter,
                case=False,
                na=False
            )
        ]

    filtered = filtered.sort_values(
        "Buying_Probability_0_100",
        ascending=False,
        na_position="last"
    )

    # ======================================
    # 12. DASHBOARD METRICS
    # ======================================

    total = len(result)

    hot = (
        result["Lead_Temperature"] == "Hot"
    ).sum()

    warm = (
        result["Lead_Temperature"] == "Warm"
    ).sum()

    cold = (
        result["Lead_Temperature"] == "Cold"
    ).sum()

    review = (
        result["Lead_Temperature"] == "Review Required"
    ).sum()

    avg = result[
        "Buying_Probability_0_100"
    ].mean()

    a, b, c, d, e = st.columns(5)

    a.metric("Total Leads", total)
    b.metric("Hot Leads", int(hot))
    c.metric("Warm Leads", int(warm))
    d.metric("Cold Leads", int(cold))

    e.metric(
        "Average Score",
        f"{avg:.1f}/100"
        if pd.notna(avg)
        else "N/A"
    )

    if review:

        st.warning(
            f"{review} rows need human review. "
            "Do not use unverified records for outreach."
        )

    # ======================================
    # 13. PRIORITY VIEW
    # ======================================

    st.subheader("Priority View")

    cols = [
        c for c in [
            "Lead_ID",
            "Client_Name",
            "Market",
            "Budget",
            "Timeline",
            "Lead_Temperature",
            "Buying_Probability_0_100",
            "Confidence_0_100",
            "Next_Action",
            "Needs_Human_Review"
        ]
        if c in filtered.columns
    ]

    st.dataframe(
        filtered[cols],
        use_container_width=True,
        hide_index=True
    )

    # ======================================
    # 14. INDIVIDUAL LEAD DETAILS
    # ======================================

    st.subheader("Lead Detail")

    choices = (
        filtered["Lead_ID"].astype(str).tolist()
    )

    if choices:

        selected = st.selectbox(
            "Choose a lead",
            choices
        )

        row = result[
            result["Lead_ID"].astype(str) == selected
        ].iloc[0]

        left, right = st.columns(2)

        with left:

            for label, field in [

                ("Budget", "Budget"),
                ("Timeline", "Timeline"),
                ("Purpose", "Purpose"),

                ("Projects", "Projects_Discussed"),
                ("Location", "Location_Preference"),

                ("Site Visit", "Site_Visit_Status"),

                (
                    "Objection / Dependency",
                    "Objection_or_Dependency"
                )

            ]:

                st.write(
                    f"**{label}:** "
                    f"{row.get(field, 'Not Available')}"
                )

        with right:

            st.metric(
                "Buying Priority Score",
                "N/A"
                if pd.isna(
                    row["Buying_Probability_0_100"]
                )
                else (
                    f"{row['Buying_Probability_0_100']:.0f}/100"
                )
            )

            st.metric(
                "Extraction Confidence",
                f"{row['Confidence_0_100']:.0f}/100"
                if pd.notna(row["Confidence_0_100"])
                else "N/A"
            )

            st.write(
                "**Temperature:**",
                row["Lead_Temperature"]
            )

            st.write(
                "**Extraction Status:**",
                row.get("Extraction_Status", "")
            )

            st.write(
                "**Needs Human Review:**",
                row.get("Needs_Human_Review", "Yes")
            )

            st.write(
                "**Conflict Flag:**",
                row.get("Conflict_Flag", "Not Available")
            )

            st.write(
                "**Extraction Notes:**",
                row.get("Extraction_Notes", "Not Available")
            )

        st.markdown(
            "**Evidence (must be traceable to source remarks)**"
        )

        st.info(
            row.get("Evidence", "Not Available")
        )

        st.markdown("**Scoring Explanation**")

        st.write(
            row.get(
                "Probability_Rationale",
                "Not Available"
            )
        )

        st.markdown("**Recommended Next Action**")

        st.success(
            row.get("Next_Action", "Manual review")
        )

        st.markdown("**Suggested WhatsApp**")

        st.code(
            row.get(
                "Suggested_WhatsApp",
                "Not Available"
            ),
            language=None
        )

        st.markdown("**Original Latest Remark**")

        st.write(
            row.get(
                "Latest_Remarks_source",
                row.get("Latest_Remarks", "Not Available")
            )
        )

        if row.get("Possible_Duplicate", "No") != "No":

            st.warning(
                f"Possible duplicate: "
                f"{row['Possible_Duplicate']}"
            )

    # ======================================
    # 15. COMPLETE PROCESSED OUTPUT
    # ======================================

    st.subheader("Complete Processed Output")

    st.dataframe(
        result,
        use_container_width=True,
        hide_index=True
    )

    # ======================================
    # 16. CSV EXPORT
    # ======================================

    csv_bytes = result.to_csv(
        index=False
    ).encode("utf-8-sig")

    st.download_button(
        "⬇️ Download Processed CSV",
        csv_bytes,
        "realtylead_groq_processed.csv",
        "text/csv"
    )

    # ======================================
    # 17. EXCEL EXPORT
    # ======================================

    buffer = BytesIO()

    with pd.ExcelWriter(
        buffer,
        engine="openpyxl"
    ) as writer:

        result.to_excel(
            writer,
            index=False,
            sheet_name="Processed_Leads"
        )

        filtered.to_excel(
            writer,
            index=False,
            sheet_name="Priority_View"
        )

        raw.to_excel(
            writer,
            index=False,
            sheet_name="Original_Lead_Data"
        )

    st.download_button(
        "⬇️ Download Processed Excel",
        buffer.getvalue(),
        "realtylead_groq_processed.xlsx",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )

    # ======================================
    # 18. SCORING AND RELIABILITY
    # ======================================

    with st.expander(
        "Scoring Methodology and Reliability"
    ):

        st.markdown("""
        **Buying probability is a heuristic priority
        score, not a calibrated statistical probability.**

        Python scores extracted signals such as:

        - Near-term buying timeline
        - Confirmed or completed site visit
        - Negotiation signals
        - Clear budget and property requirement
        - Explicit customer interest

        It subtracts points for delayed timelines,
        no-current-interest, do-not-contact requests
        and major blockers.

        **Hallucination controls:**

        - Strict structured JSON output
        - Evidence quotes checked against original remarks
        - Unsupported fields become Not Available
        - Conflicts are flagged
        - Low-confidence records require human review

        Schema compliance alone does not prove factual
        correctness. Human verification remains necessary.
        """)

# ==========================================
# 19. GLOBAL ERROR HANDLING
# ==========================================

except Exception as exc:

    st.error(
        f"Unable to process workbook: {exc}"
    )

    st.exception(exc)

