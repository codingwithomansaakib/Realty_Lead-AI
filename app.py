
import streamlit as st
import pandas as pd
from pathlib import Path
from io import BytesIO
import os
from dotenv import load_dotenv
from lead_engine import process_with_groq, score_lead, safe_text, normalize_phone, find_possible_duplicates

load_dotenv()
ROOT = Path(__file__).parent
DEFAULT_FILE = ROOT / "data" / "WCR_AI_Intern_Practical_Candidate_Pack.xlsx"
OFFLINE_FILE = ROOT / "outputs" / "offline_demo_processed_leads.csv"
MODEL_DEFAULT = os.getenv("GROQ_MODEL", "openai/gpt-oss-20b")

st.set_page_config(page_title="RealtyLead AI", page_icon="🏡", layout="wide")
st.title("🏡 RealtyLead AI")
st.caption("Groq-powered real-estate lead intelligence | Evidence-backed extraction | Explainable priority scoring")

with st.sidebar:
    st.header("Configuration")
    api_key = st.text_input("Groq API key", value=os.getenv("GROQ_API_KEY", ""), type="password",
                            help="Key is used only for this app session. Prefer setting GROQ_API_KEY in .env.")
    model = st.text_input("Groq model", value=MODEL_DEFAULT)
    st.caption("Recommended starter model: openai/gpt-oss-20b")
    st.divider()
    uploaded = st.file_uploader("Upload Excel or CSV", type=["xlsx", "xls", "csv"])
    st.caption("Default workbook loads from data/ when no upload is selected.")
    st.divider()
    market_filter = st.text_input("Filter market contains", "")
    temp_filter = st.multiselect("Lead temperature", ["Hot", "Warm", "Cold", "Review Required"],
                                 default=["Hot", "Warm", "Cold", "Review Required"])

def read_input(file):
    if file is None:
        return pd.read_excel(DEFAULT_FILE, sheet_name="Lead_Data").fillna("")
    if file.name.lower().endswith(".csv"):
        return pd.read_csv(file).fillna("")
    xls = pd.ExcelFile(file)
    sheet = "Lead_Data" if "Lead_Data" in xls.sheet_names else xls.sheet_names[0]
    return pd.read_excel(file, sheet_name=sheet).fillna("")

if "processed" not in st.session_state:
    st.session_state.processed = None
if "raw" not in st.session_state:
    st.session_state.raw = None

try:
    raw = read_input(uploaded)
    required = {"Lead_ID", "Latest_Remarks"}
    missing = required - set(raw.columns)
    if missing:
        st.error(f"Missing required columns: {', '.join(sorted(missing))}")
        st.stop()
    st.session_state.raw = raw

    c1, c2 = st.columns([2,1])
    with c1:
        st.info(f"Loaded **{len(raw)} leads** from the input workbook.")
    with c2:
        run = st.button("🚀 Analyze leads with Groq", type="primary", use_container_width=True,
                        disabled=not bool(api_key.strip()))

    if not api_key.strip():
        st.warning("Groq API key missing. Add it in the sidebar or create a .env file. The offline demo output remains available below.")
    if run:
        results = []
        progress = st.progress(0, text="Starting Groq analysis...")
        status = st.empty()
        for i, (_, lead) in enumerate(raw.iterrows(), start=1):
            status.write(f"Analyzing {lead.get('Lead_ID', i)} ({i}/{len(raw)})...")
            try:
                item = process_with_groq(lead.to_dict(), api_key=api_key.strip(), model=model.strip())
                results.append(item)
            except Exception as e:
                # Keep the row, mark it for review; never fabricate an AI result.
                item = {
                    "Lead_ID": safe_text(lead.get("Lead_ID")),
                    "Budget":"Not Available","Timeline":"Not Available","Purpose":"Not Available",
                    "Projects_Discussed":"Not Available","Location_Preference":"Not Available",
                    "Site_Visit_Status":"Not Available","Objection_or_Dependency":"Not Available",
                    "Next_Action":"Manual review required because Groq analysis failed.",
                    "Lead_Temperature":"Review Required","Buying_Probability_0_100":None,
                    "Confidence_0_100":0,"Evidence":"Not Available",
                    "Suggested_WhatsApp":"Not Available","Probability_Rationale":"Not scored: extraction failed.",
                    "Extraction_Status":f"Error: {str(e)[:240]}","Needs_Human_Review":"Yes"
                }
                results.append(item)
            progress.progress(i/len(raw), text=f"Processed {i}/{len(raw)}")
        st.session_state.processed = pd.DataFrame(results)
        status.success("Analysis finished. Review rows flagged for human verification.")

    result = st.session_state.processed
    if result is None:
        st.subheader("How it works")
        st.markdown("""
        1. Upload/read the `Lead_Data` worksheet.
        2. Groq extracts structured facts from previous and latest remarks.
        3. The app checks that the model's evidence quotes actually occur in the source remarks.
        4. Python calculates a transparent buying-priority score; the LLM does not invent the numeric score.
        5. Conflicts, missing fields, possible duplicates and low-confidence rows are flagged.
        6. Export the reviewed results to Excel or CSV.
        """)
        if OFFLINE_FILE.exists():
            st.subheader("Offline sample output")
            demo = pd.read_csv(OFFLINE_FILE).fillna("")
            st.caption("This is a reviewed sample output for the supplied 24 leads. It is not a live Groq run.")
            st.dataframe(demo.head(8), use_container_width=True, hide_index=True)
            st.download_button("Download offline sample CSV", demo.to_csv(index=False).encode("utf-8-sig"),
                               "offline_demo_processed_leads.csv", "text/csv")
        st.stop()

    # Attach source identity / market / phone for audit and duplicate flags.
    meta_cols = [c for c in ["Lead_ID","Client_Name","Phone","Market","Last_Contact_Date","Current_Status",
                             "Recorded_Project","Recorded_Budget","Previous_Remarks","Latest_Remarks"] if c in raw.columns]
    meta = raw[meta_cols].copy()
    result = meta.merge(result, on="Lead_ID", how="left", suffixes=("_source",""))
    if "Phone" in result.columns:
        result["Possible_Duplicate"] = find_possible_duplicates(result)
    else:
        result["Possible_Duplicate"] = "No phone field"

    result["Buying_Probability_0_100"] = pd.to_numeric(result["Buying_Probability_0_100"], errors="coerce")
    result["Confidence_0_100"] = pd.to_numeric(result["Confidence_0_100"], errors="coerce")
    filtered = result[result["Lead_Temperature"].isin(temp_filter)].copy()
    if market_filter and "Market" in filtered.columns:
        filtered = filtered[filtered["Market"].astype(str).str.contains(market_filter, case=False, na=False)]
    filtered = filtered.sort_values("Buying_Probability_0_100", ascending=False, na_position="last")

    total = len(result)
    hot = (result["Lead_Temperature"] == "Hot").sum()
    warm = (result["Lead_Temperature"] == "Warm").sum()
    cold = (result["Lead_Temperature"] == "Cold").sum()
    review = (result["Lead_Temperature"] == "Review Required").sum()
    avg = result["Buying_Probability_0_100"].mean()
    a,b,c,d,e = st.columns(5)
    a.metric("Total leads", total)
    b.metric("Hot", int(hot))
    c.metric("Warm", int(warm))
    d.metric("Cold", int(cold))
    e.metric("Average score", f"{avg:.1f}/100" if pd.notna(avg) else "N/A")
    if review:
        st.warning(f"{review} rows need human review. Do not use unverified records for outreach.")

    st.subheader("Priority View")
    cols = [c for c in ["Lead_ID","Client_Name","Market","Budget","Timeline","Lead_Temperature",
                        "Buying_Probability_0_100","Confidence_0_100","Next_Action","Needs_Human_Review"] if c in filtered]
    st.dataframe(filtered[cols], use_container_width=True, hide_index=True)

    st.subheader("Lead detail")
    choices = filtered["Lead_ID"].astype(str).tolist()
    if choices:
        selected = st.selectbox("Choose a lead", choices)
        row = result[result["Lead_ID"].astype(str) == selected].iloc[0]
        left,right = st.columns(2)
        with left:
            for label, field in [
                ("Budget","Budget"),("Timeline","Timeline"),("Purpose","Purpose"),
                ("Projects","Projects_Discussed"),("Location","Location_Preference"),
                ("Site visit","Site_Visit_Status"),("Objection / dependency","Objection_or_Dependency")]:
                st.write(f"**{label}:** {row.get(field, 'Not Available')}")
        with right:
            st.metric("Buying priority score", "N/A" if pd.isna(row["Buying_Probability_0_100"]) else f"{row['Buying_Probability_0_100']:.0f}/100")
            st.metric("Extraction confidence", f"{row['Confidence_0_100']:.0f}/100" if pd.notna(row["Confidence_0_100"]) else "N/A")
            st.write("**Temperature:**", row["Lead_Temperature"])
            st.write("**Extraction status:**", row.get("Extraction_Status",""))
            st.write("**Needs human review:**", row.get("Needs_Human_Review","Yes"))
            st.write("**Conflict flag:**", row.get("Conflict_Flag","Not Available"))
            st.write("**Extraction notes:**", row.get("Extraction_Notes","Not Available"))
        st.markdown("**Evidence (must be traceable to source remarks)**")
        st.info(row.get("Evidence","Not Available"))
        st.markdown("**Scoring explanation**")
        st.write(row.get("Probability_Rationale","Not Available"))
        st.markdown("**Recommended next action**")
        st.success(row.get("Next_Action","Manual review"))
        st.markdown("**Suggested WhatsApp**")
        st.code(row.get("Suggested_WhatsApp","Not Available"), language=None)
        st.markdown("**Original latest remark**")
        st.write(row.get("Latest_Remarks_source", row.get("Latest_Remarks","Not Available")))
        if row.get("Possible_Duplicate","No") != "No":
            st.warning(f"Possible duplicate: {row['Possible_Duplicate']}")

    st.subheader("Complete processed output")
    st.dataframe(result, use_container_width=True, hide_index=True)
    csv_bytes = result.to_csv(index=False).encode("utf-8-sig")
    st.download_button("⬇️ Download processed CSV", csv_bytes, "realtylead_groq_processed.csv", "text/csv")
    buffer = BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        result.to_excel(writer, index=False, sheet_name="Processed_Leads")
        filtered.to_excel(writer, index=False, sheet_name="Priority_View")
        raw.to_excel(writer, index=False, sheet_name="Original_Lead_Data")
    st.download_button("⬇️ Download processed Excel", buffer.getvalue(), "realtylead_groq_processed.xlsx",
                       "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

    with st.expander("Scoring methodology and reliability"):
        st.markdown("""
        **Buying probability is a heuristic priority score, not a calibrated statistical probability.**
        Python scores extracted signals: near-term timeline, confirmed/completed visit, negotiation,
        clear budget/requirement and explicit interest. It subtracts points for long delays,
        no-current-interest, do-not-contact requests and major blockers. The rationale is shown per lead.

        **Hallucination controls:** strict structured output; evidence quotes checked against the original
        remarks; unsupported fields become `Not Available`; latest clear remark wins while conflicts
        are flagged; low-confidence or failed calls require human review. Schema compliance alone
        does not prove factual correctness, so evidence checks and human review remain necessary.
        """)
except Exception as exc:
    st.error(f"Unable to process workbook: {exc}")
    st.exception(exc)
