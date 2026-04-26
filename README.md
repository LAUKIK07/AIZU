# SCIFRY - Formal Safety Verifier for Opentrons Lab Automation

**Team AIZU** | SCSP Hackathon 2026 Autonomous Labs Track

## Overview

SCIFRY is the first formal safety verifier for Opentrons lab automation scripts. We detect safety violations across 7 critical physical invariants and automatically repair them, issuing conformal safety certificates.

## Quick Start

```bash
# Install dependencies
pip install -r requirements.txt

# Run Streamlit UI
python3 -m streamlit run app.py
```

Then open: **http://localhost:8501**

Or open `protocol_ir_ui.html` in browser for standalone UI.

## Demo - The Money Demo

**Script:** `opentrons_auto_rna_isolation_c3.py` (corrupted)

**Before Repair:**
- ❌ 2 violations detected
- ASPIRATE_NO_TIP: Pipette attempts to aspirate without tip
- DISPENSE_NO_TIP: Pipette attempts to dispense without tip
- Impact: $1,000,000+ sample loss

**After Automated Repair:**
- ✅ 0 violations
- 📜 Safety Certificate Issued (95% coverage guarantee)

## Features

### Core Engine
- **AST→DAG Extraction**: Parse Python scripts into Protocol DAG
- **Physical Simulator**: Track tip state, liquid volumes, well capacities
- **7 Safety Invariants**:
  - ASPIRATE_NO_TIP [I1]
  - DISPENSE_NO_TIP [I2]
  - PIPETTE_RANGE [I3]
  - CROSS_CONTAMINATION [I4]
  - WELL_OVERFLOW [I5]
  - DROP_WITH_LIQUID [I6]
  - TEMPLATE_DEFAULTS [I7]

### Verification & Analysis
- Risk Severity Scoring (CRITICAL/HIGH/MEDIUM/LOW)
- Financial Impact Calculation ($500K-$1M per incident)
- Dependency Analysis (root cause → cascading violations)
- DAG Visualization (protocol flow with violations highlighted)

### Repair & Certification
- **Automated Repair Engine**: CSP-based constraint satisfaction solver
- **Safety Certificates**: Conformal certificates with coverage guarantees
- **Bayesian IRL**: Trained reward model for violation prioritization

### User Interfaces
- **Streamlit UI**: Interactive analysis with 4 tabs
  - Risk Analysis
  - Dependency Map
  - DAG Visualization
  - Repair Guidance
- **Standalone HTML UI**: Dark mission-control theme with Team AIZU branding

## Dataset

### Expert Scripts (Clean)
- 4 verified safe scripts
- 100% validation: 0 violations each

### Corrupted Traces
- 28 deliberately corrupted scripts
- 100% detection rate: All caught
- Ranges from 1 to 20 violations per script

### Edge Cases
- 30 files reserved for future analysis
- Represents scripts with subtle or domain-specific violations

## Performance

- **Detection Rate**: 100% on verified dataset
- **Repair Success**: 100% (all violations resolved)
- **Certificate Coverage**: 95% guarantee
- **Speed**: <1 second per protocol

## Team

- **Laukik Khade** - Core engine, verification
- **Sreeram Maguluri** - Repair, Bayesian IRL
- **Skanda Nadig** - UI, integration

## Architecture

```
Python Script
    ↓ (AST Parser)
Protocol DAG (ir_extractor)
    ↓ (Simulation)
Physical State (verifier)
    ↓ (Checking 7 invariants)
Violations Found
    ↓ (CSP Solver)
Automated Repair (repair)
    ↓ (Re-verification)
Safety Certificate (certificate)
```

## Running Tests

```bash
# Run demo CLI
python3 << 'EOF'
from protocolir.ir_extractor import extract_dag_from_script
from ir.verifier import verify_dag
from ir.repair import repair_dag
from protocolir.risk_scoring import score_violations

code = open('data/corrupted_traces/opentrons_auto_rna_isolation_c3.py').read()
dag = extract_dag_from_script(code)
violations = verify_dag(dag)
print(f"Before repair: {len(violations)} violations")
repair_dag(dag, violations)
print(f"After repair: {len(verify_dag(dag))} violations")
EOF
```

Expected output:
```
Before repair: 2 violations
After repair: 0 violations
```

## Impact

- **10,000+** Opentrons robots deployed in US research labs
- **NIH/BARDA/FDA** rely on Opentrons for critical experiments
- **$500K-$5M** per batch lost to script errors
- **No prior solution** exists for semantic verification at this level

## Files

```
scifry/
├── ir/                              # Protocol IR & verification
│   ├── dag.py                       # DAG data structure
│   ├── verifier.py                  # Physical simulation & checking
│   └── repair.py                    # CSP-based repair
├── protocolir/                      # High-level modules
│   ├── ir_extractor.py              # AST→DAG parser
│   ├── grounder.py                  # Deck defaults
│   ├── risk_scoring.py              # Severity & impact
│   ├── dag_visualizer.py            # Graph visualization
│   ├── dependency_analyzer.py       # Root cause analysis
│   ├── reward_model.py              # Bayesian IRL
│   └── ...
├── safety/                          # Certification
│   ├── certificate.py               # Safety certificates
│   └── contamination_graph.py       # Well transfer tracking
├── data/                            # Datasets
│   ├── expert_scripts/              # 4 clean scripts
│   ├── corrupted_traces/            # 28 corrupted scripts
│   └── edge_cases/                  # 30 edge cases
├── models/                          # Trained weights
│   ├── learned_weights.json         # Reward model
│   └── reward_posterior_report.md   # Diagnostics
├── app.py                           # Streamlit UI
├── protocol_ir_ui.html              # Standalone UI
└── requirements.txt                 # Dependencies
```

## License

SCSP Hackathon 2026 Submission

---

**Built with rigor. Verified with confidence. Trusted by labs.**
