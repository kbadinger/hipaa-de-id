# hipaa-deid

A command-line tool for HIPAA Safe Harbor de-identification of healthcare data, designed to make PHI safe for use with LLMs.

Takes clinical notes, patient CSVs, or JSON records containing protected health information (PHI), strips or replaces all 18 HIPAA Safe Harbor identifiers, and outputs clean data you can safely send to any LLM. Maintains an encrypted mapping database so you can re-identify LLM outputs when needed.

## Why This Exists

If you work with healthcare data and want to use LLMs for analysis, summarization, or coding assistance, you can't send PHI to cloud APIs without violating HIPAA. This tool sits in front of your LLM workflow:

```
Raw PHI data → deid process → Clean data → LLM → Results → deid reid → Re-identified results
```

## Quick Start

### Install

```bash
# Clone and install
git clone <repo-url>
cd hipaa-de-id
python3 -m venv .venv
source .venv/bin/activate
pip install -e .

# Download the NLP model (required, ~400MB)
python -m spacy download en_core_web_lg
```

### Basic Usage

```bash
# De-identify a clinical note (pseudonymize mode — replaces PHI with realistic fake data)
deid process patient_note.txt

# De-identify with redaction tokens instead
deid process patient_note.txt --mode redact

# Process a CSV of patient records
deid process patients.csv

# Process a JSON file
deid process patient_record.json

# Specify output path
deid process patient_note.txt -o clean_note.txt
```

### Encrypted Mapping (Recommended)

The mapping database stores the link between original and fake PHI. Encrypt it:

```bash
# Generate an encryption key (store this securely)
deid keygen -o data/deid.key

# Process with encrypted mapping
deid process patient_note.txt -k data/deid.key

# Re-identify using the key
deid reid output.deid.txt -m data/mappings.db -k data/deid.key
```

Without the key, the mapping database contains only Fernet-encrypted blobs — the original PHI values are unreadable.

### Re-Identification

After your LLM produces results using de-identified data, map the fake identifiers back to real ones:

```bash
# Without encryption
deid reid llm_output.txt -m data/mappings.db

# With encryption
deid reid llm_output.txt -m data/mappings.db -k data/deid.key
```

### Validation

Scan any file for PHI (useful for checking your own de-identified output or raw files):

```bash
deid validate output.deid.txt
```

### Audit Trail

View processing history:

```bash
# Show mapping sessions
deid audit -m data/mappings.db

# Show full audit log (with timestamps, file hashes)
deid audit --audit-db data/audit.db
```

## Commands

| Command | Description |
|---------|-------------|
| `deid process <file>` | De-identify PHI from a file |
| `deid validate <file>` | Scan a file for residual PHI |
| `deid reid <file> -m <db>` | Re-identify using mapping database |
| `deid keygen` | Generate Fernet encryption key |
| `deid audit` | Show processing history |

## Transformation Modes

### Pseudonymize (default)

Replaces PHI with realistic fake data. Preserves readability and context for LLM processing.

- Names become fake names (consistent — "John Smith" always maps to the same fake name within a session)
- Dates are shifted by a random but consistent offset (preserves time intervals between events)
- Phone numbers, emails, SSNs, etc. become fake but valid-format replacements
- Ages over 90 become "90+" per Safe Harbor rules

```
PATIENT: John Smith          →  PATIENT: Douglas Brown
DOB: 03/15/1978              →  DOB: 12/08/1977
SSN: 123-45-6789             →  SSN: 517-95-7273
Phone: (713) 555-0142        →  Phone: +1-893-894-0472
Email: john.smith@email.com  →  Email: melanie39@example.net
```

### Redact

Replaces PHI with labeled tokens. Cleaner for compliance review, but less natural for LLM context.

```
PATIENT: [REDACTED-PERSON-1]
DOB: [REDACTED-DATE_TIME-1]
SSN: [REDACTED-US_SSN-1]
Phone: [REDACTED-PHONE_NUMBER-1]
Email: [REDACTED-EMAIL_ADDRESS-1]
```

Same-entity consistency is preserved: `[REDACTED-PERSON-1]` refers to the same person everywhere in the document.

## Supported Formats

| Format | Extension | How It Works |
|--------|-----------|-------------|
| Free text | `.txt` | Full NER + regex scan of entire document |
| CSV | `.csv` | Auto-detects PHI columns by header name, processes matching cells |
| JSON | `.json` | Walks nested structure, processes values under PHI-relevant keys |
| FHIR R4 | `.json` (auto-detected) | Schema-aware extraction from Patient, Practitioner, etc. resources |
| HL7v2 | `.hl7` | Segment-aware extraction from PID, NK1, IN1, PV1, OBX, NTE fields |

Format is auto-detected from file extension, or forced with `--format`:

```bash
deid process data.csv --format csv
```

### CSV Column Detection

The CSV parser auto-detects columns likely to contain PHI based on header names. Columns matching any of these patterns are scanned:

`name`, `first_name`, `last_name`, `patient`, `dob`, `date_of_birth`, `ssn`, `phone`, `fax`, `email`, `address`, `street`, `city`, `zip`, `mrn`, `medical_record`, `insurance`, `license`, `account`, `contact`, `provider`, `physician`, and more.

Non-matching columns (like `diagnosis`, `procedure_code`) are left untouched.

### JSON Key Detection

The JSON parser walks the full document tree and processes string values under keys matching PHI patterns. Free-text fields like `notes`, `narrative`, `description`, and `comment` get full NER scanning, so embedded PHI in clinical narratives is also caught.

### FHIR R4

FHIR JSON files are auto-detected by the presence of a `resourceType` field. The parser uses the FHIR R4 schema to know exactly which fields contain PHI:

- **Patient**: name, telecom, birthDate, address, identifier (MRN, SSN), contact info
- **Practitioner**: name, telecom, address, identifier (NPI)
- **RelatedPerson**: name, telecom, address
- **Organization/Location**: telecom, address
- **DiagnosticReport/DocumentReference**: free-text fields scanned with full NER

Structured fields are tagged with their PHI type (e.g., `name.*.family` is always `PERSON`) and transformed directly without relying on NER confidence scores. This eliminates false negatives on short values like a single surname.

### HL7v2

HL7v2 pipe-delimited messages are parsed segment by segment. Known PHI fields are mapped by position:

- **PID**: patient name (5), DOB (7), address (11), phone (13/14), SSN (19)
- **NK1**: next-of-kin name (2), address (4), phone (5/6)
- **IN1**: insurance plan ID (2/3), insured name (16), address (19)
- **PV1**: attending/referring/consulting doctor (7/8/9)
- **OBX**: observation value (5) — scanned with full NER for embedded PHI
- **NTE**: comment text (3) — scanned with full NER

Component separators (`^`) are handled correctly — `Smith^John^Michael` is split into individual components for transformation and reassembled.

## HIPAA Safe Harbor Coverage

All 18 identifier categories required by the [HIPAA Safe Harbor method](https://www.hhs.gov/hipaa/for-professionals/privacy/special-topics/de-identification/index.html) (45 CFR 164.514(b)(2)):

| # | Identifier | Detection | Transformation |
|---|-----------|-----------|---------------|
| 1 | Names | NER (SpaCy) + Presidio | Consistent fake name |
| 2 | Geographic data (< state) | NER + regex | Fake city/state |
| 3 | Dates (except year) | Regex + NER | Consistent date shift |
| 4 | Phone numbers | Regex | Fake phone |
| 5 | Fax numbers | Labeled regex | Fake phone |
| 6 | Email addresses | Regex | Fake email |
| 7 | Social Security numbers | Pattern regex | Fake SSN |
| 8 | Medical record numbers | Custom recognizer | Random MRN |
| 9 | Health plan beneficiary numbers | Custom recognizer | Random ID |
| 10 | Account numbers | Labeled regex | Random account |
| 11 | Certificate/license numbers | Custom recognizer | Random ID |
| 12 | Vehicle identifiers | Regex | [REDACTED] |
| 13 | Device identifiers/serials | Custom recognizer | Fake serial |
| 14 | Web URLs | Regex | [REDACTED-URL] |
| 15 | IP addresses | Regex | Fake IP |
| 16 | Biometric identifiers | Custom recognizer | [REDACTED] |
| 17 | Full-face photographs | File detection | Strip/replace |
| 18 | Any other unique identifier | Catch-all | [REDACTED] |

Detection uses [Microsoft Presidio](https://github.com/microsoft/presidio) as the backbone, augmented with 8 custom recognizers for healthcare-specific patterns (MRNs, health plan IDs, device serials, etc.) that Presidio's defaults miss.

## Architecture

```
src/deid/
├── cli.py                    # Click CLI (process, validate, reid, keygen, audit)
├── pipeline.py               # Orchestrator — ties everything together
├── config.py                 # Pydantic configuration model
├── detector/
│   ├── engine.py             # Presidio wrapper + overlap resolution
│   └── recognizers/
│       └── healthcare.py     # 8 custom PHI recognizers
├── transformer/
│   ├── engine.py             # Applies strategies to detected entities
│   └── strategies.py         # Pseudonymize vs Redact strategies
├── parsers/
│   ├── base.py               # Parser interface (TextSegment model)
│   ├── text.py               # Free text parser
│   ├── csv_parser.py         # CSV with column-aware detection
│   ├── json_parser.py        # JSON with nested key walking
│   ├── fhir.py               # FHIR R4 Bundle/Resource parser
│   └── hl7.py                # HL7v2 segment-aware parser
├── mapping/
│   └── store.py              # SQLite + Fernet encryption for re-id
├── validator/
│   └── scanner.py            # Rescan output for residual PHI
└── audit/
    └── logger.py             # SQLite audit trail with file hashes
```

### Pipeline Flow

```
Input file
  → Format parser extracts text segments (per-cell for CSV, per-key for JSON/FHIR, per-field for HL7)
  → PHI detector runs NER + regex + custom recognizers on each segment
  → Overlap resolver keeps highest-confidence match when entities overlap
  → Transformer replaces PHI with fake data or redaction tokens
  → Parser reconstructs the file in its original format
  → Mapping store saves original↔replacement pairs (optionally encrypted)
  → Audit logger records the operation with file hashes
  → Output file written
```

## Security Considerations

- **Mapping database is the crown jewel.** It contains the link between de-identified and original data. Always use `--key-file` encryption and store the key separately from the mapping DB.
- **The `.key` file and `data/` directory are in `.gitignore`** — they should never be committed.
- **Key files are created with 0600 permissions** (owner read/write only).
- **Audit log records SHA-256 hashes** of input and output files for tamper detection.
- **This tool implements Safe Harbor, not Expert Determination.** It's a technical control, not a complete compliance program. Consult your compliance team.

## Known Limitations

- **False positives on clinical terms:** Low-confidence threshold (0.35) catches more PHI but occasionally flags non-PHI (e.g., "45-year-old" matched as a date, state abbreviations matched as locations). Err on the side of over-redaction.
- **Facility names are preserved:** Hospital and clinic names aren't PHI per Safe Harbor, but combined with other context could be identifying. Consider manual review for sensitive cases.
- **Date shifting vs. year preservation:** Safe Harbor allows keeping the year for dates. The current date shift changes the full date including year. For research datasets where year matters, use a fixed `--date-shift-days` value.
- **HL7v2 field positions are fixed.** Custom HL7 implementations with non-standard field positions may need the segment definitions updated in `parsers/hl7.py`.
- **No streaming/large file support.** Files are loaded entirely into memory.

## Development

```bash
# Install with dev dependencies
pip install -e ".[dev]"

# Run tests
pytest

# Run with verbose output
deid --version
```

## License

Private — internal use only.
