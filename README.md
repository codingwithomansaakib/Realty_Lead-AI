
# RealtyLead AI — Groq LLM Edition

A Streamlit application for the White Collar Realty AI Internship Practical Test.
It reads the `Lead_Data` sheet, uses Groq for structured extraction, validates evidence against source remarks, calculates an explainable Python buying-priority score, and exports CSV/XLSX.

## Features
- Excel / CSV upload and default workbook loading.
- Groq LLM extraction for budget, timeline, purpose, projects, location, site visit, objections, next action and WhatsApp draft.
- Strict JSON Schema output using `openai/gpt-oss-20b` by default.
- Exact evidence quote verification against Previous_Remarks and Latest_Remarks.
- Latest-remark conflict instructions and human-review flags.
- Python heuristic buying score (0–100), separate from extraction confidence.
- Hot / Warm / Cold / Review Required priority view.
- Possible duplicate phone detection.
- Excel and CSV exports.
- API key entered at runtime or loaded from `.env`; never hardcoded.

## Setup (Windows PowerShell)
```powershell
cd RealtyLead_AI_Groq
py -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```
Edit `.env` and set your Groq key:
```env
GROQ_API_KEY=gsk_your_key_here
GROQ_MODEL=openai/gpt-oss-20b
```
Run:
```powershell
streamlit run app.py
```
Open the localhost URL shown by Streamlit (normally http://localhost:8501).

## Setup (macOS/Linux)
```bash
cd RealtyLead_AI_Groq
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# edit .env with your Groq API key
streamlit run app.py
```

## How the system works
1. Pandas reads `Lead_Data`.
2. For each lead, `lead_engine.py` sends the source record (previous and latest remarks, recorded budget/project and basic metadata) to Groq.
3. Groq returns structured JSON under a strict schema. The model is instructed to extract only supported facts and provide exact evidence quotes.
4. The app checks whether every evidence quote is an exact substring of the original remarks. Failed evidence checks set `Review Required`; the result is not silently treated as reliable.
5. Python computes a transparent 0–100 buying-priority heuristic. Groq does not decide the numeric score.
6. The dashboard shows extraction, evidence, confidence, scoring rationale, next action and WhatsApp draft.
7. Results export to Excel/CSV.

## Scoring methodology
This is a heuristic priority score, not a statistically calibrated probability. It starts at 20 and adds/subtracts explainable signals such as:
- stated budget (+8),
- stated purpose (+8),
- defined property/project requirement (+7),
- confirmed site visit (+22) or completed visit (+25),
- tentative visit (+8),
- negotiation (+20),
- near-term timeline (+15) or medium-term timeline (+9),
- delayed timeline (-12),
- explicit no/low current intent (-28),
- material dependency/blocker (-7),
- brochure-only/callback-only engagement (-12).
The score is clamped to 0–100. Temperature is assigned separately using score and explicit intent/visit signals. Review Required overrides temperature when evidence cannot be validated.

## Hallucination controls and limitations
- Strict structured output controls response shape, not truth.
- Exact evidence quote validation checks that the model's evidence exists in the supplied remarks.
- Missing fields should be `Not Available`.
- Latest clear remark is preferred, while meaningful changes should be mentioned in extraction notes.
- Low-confidence / evidence failure becomes Review Required.
- A matching quote does not prove every extracted field is correct; human review is still required for material decisions.
- Never use an LLM-generated rental yield, inventory, legal/RERA status or investment return without independent authoritative verification.
- Do not send WhatsApp messages automatically; they are drafts for human review.
- Never commit `.env` or API keys.

## Test checklist
- App Python syntax compilation.
- Input workbook has `START_HERE`, `Lead_Data`, `Output_Template`, `Definitions`.
- Required input columns `Lead_ID` and `Latest_Remarks` are checked.
- Evidence quote validator accepts only exact source substrings.
- Phone normalization supports possible duplicate matching.
- Groq network call requires a valid API key and cannot be integration-tested without one.
- Test at least five real leads after entering the API key; inspect the original remark beside each extraction.

## 3–5 minute interview explanation
"I built RealtyLead AI to convert unstructured real-estate customer remarks into structured sales intelligence. The app reads Excel data, calls Groq with a strict JSON schema to extract facts, checks evidence quotes against the source remarks, and then uses Python—not the LLM—to calculate an explainable buying-priority score. It distinguishes buying probability from extraction confidence, flags contradictions and possible duplicate phone numbers, and recommends the next action. Unknown facts remain Not Available, and evidence failures go to human review. The score is a business heuristic, not a statistically trained probability model."

## Official Groq references
- Structured Outputs: https://console.groq.com/docs/structured-outputs
- Python SDK: https://console.groq.com/docs/libraries
- Supported Models: https://console.groq.com/docs/models
