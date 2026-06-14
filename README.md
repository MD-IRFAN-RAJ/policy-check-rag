# Policy Compliance Checker

A small Python project that checks text against a policy PDF.

It has three parts:

- Rule-based checker for quick keyword rules.
- Gemini RAG checker that reads a policy PDF and evaluates text with Gemini.
- Streamlit UI for uploading a PDF and checking text in the browser.

## Files

- `src/policy_checker.py` - simple rule-based checker
- `src/rag_compliance_checker.py` - Gemini RAG checker
- `src/streamlit_app.py` - Streamlit web app
- `scripts/generate_sample_policy_pdf.py` - creates the sample policy PDF
- `policies/sample_policy.pdf` - sample policy document
- `policies/sample_policy_rules.json` - sample rules for the simple checker
- `samples/sample_input.txt` - sample text to test

## Requirements

- Python 3.13+
- `GEMINI_API_KEY` in `.env`

Set it like this:

```text
GEMINI_API_KEY=your_real_key_here
```

You can copy `.env.example` to `.env` first.

## One-command run

Use PowerShell from the project root.

### Start the Streamlit app

```powershell
.\run.ps1
```

This will:

- generate the sample policy PDF
- start the Streamlit app

### Run the sample RAG check

```powershell
.\run-check.ps1
```

This will:

- generate the sample policy PDF
- run the Gemini RAG checker on the sample text

## Manual run

If you want to run the steps yourself:

### 1. Install dependencies

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

### 2. Generate the sample policy PDF

```powershell
.\.venv\Scripts\python.exe scripts\generate_sample_policy_pdf.py
```

### 3. Start the Streamlit UI

```powershell
.\.venv\Scripts\python.exe -m streamlit run src\streamlit_app.py
```

### 4. Run the CLI RAG checker

```powershell
.\.venv\Scripts\python.exe src\rag_compliance_checker.py --policy-pdf policies\sample_policy.pdf --text-file samples\sample_input.txt
```

## Notes

- The app uses a local embedding cache in `.cache/` to reduce Gemini usage.
- If embedding quota is exhausted, the checker falls back to keyword retrieval.
- You can lower retrieval cost with `--max-embedding-candidates`.

## What the output means

- `compliant`: `true` or `false`
- `risk_level`: `low`, `medium`, or `high`
- `violations`: policy issues found by Gemini
- `supporting_policy_quotes`: policy lines used for the decision
- `retrieval_method`: `embedding` or `keyword_fallback`

## Sample policy rules

The sample JSON rules are for the simple checker only. They are not required for the Streamlit app.

Example:

```json
{
  "forbidden_phrases": ["password", "api key"],
  "required_any": [
    ["approved systems", "internal systems"],
    ["respectful language", "professional language"]
  ]
}
```
