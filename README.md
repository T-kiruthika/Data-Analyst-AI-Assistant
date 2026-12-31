<div align="center">

# Data Analyst AI Assistant
### A Semantically Armored Multi-Agent Framework and Deterministic Execution Engine for Autonomous Data Hygiene and Executive Business Intelligence

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.23682749.svg)](https://doi.org/10.5281/zenodo.23682749)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Flask](https://img.shields.io/badge/Backend-Flask%20%7C%20Pandas%20%7C%20SciPy-000000?logo=flask&logoColor=white)](https://flask.palletsprojects.com/)
[![React 19](https://img.shields.io/badge/Frontend-React%2019%20%7C%20Vite%20%7C%20Tailwind-06B6D4?logo=react&logoColor=white)](https://react.dev/)
[![License: CC BY 4.0](https://img.shields.io/badge/License-CC%20BY%204.0-emerald.svg)](https://creativecommons.org/licenses/by/4.0/)

**[📄 Read the Published Research Paper on Zenodo (CERN)](https://doi.org/10.5281/zenodo.23682749)** • **[📊 View Sample Executive BI Dossier (PDF)](assets/Executive_BI_Dossier_Sample.pdf)**

</div>

---

## 📌 Executive Overview

Enterprise data preparation remains a severe bottleneck in modern analytics pipelines, consuming up to 80% of engineering effort due to heterogeneous file formats, schema fragmentation, disguised missingness, and domain-specific anomalies. Existing rule-based scripts (e.g., naive `df.dropna()` pipelines) suffer from catastrophic row deletion on sparse tables, whereas unconstrained single-pass Large Language Model (LLM) wrappers suffer from context-window saturation on wide schemas, primary-key corruption via blind imputation, and unverified statistical distribution drift.

To resolve these limitations, the **Data Analyst AI Assistant** introduces an end-to-end multi-agent data engineering and business intelligence framework that strictly **decouples probabilistic semantic planning from deterministic local execution** across four architectural layers:

1. **Layer 1 — Content-Sniffing Universal Ingestor & 11 Vectorized Mathematical Sieves:** Profiles 10 file formats (`.csv`, `.xlsx`, `.xls`, `.json`, `.parquet`, `.sqlite`, `.db`, `.sql`, `.xml`, `.txt`) via magic-byte inspection, splits stacked multi-table spreadsheets, and ranks columns by a composite **Chaos Score**—compressing prompt token payloads by up to **99.94%** (uniform `len // 4` estimator on an 82-column table: `1,337,256 -> 793` tokens; $O(1)$ scaling with respect to row count).
2. **Layer 2 — 5-Dimensional Quota-Aware Smart Router & 14 Specialized Micro-Agents:** Orchestrates task-grouped micro-agent batches (`Supervisor`, `Structural`, `Casting`, `Formatting`, `Imputation`, `Anomaly`, `Fuzzy`, `Geospatial`, `Join`, `Critic`, `Healer`, `Orchestrator`, `Diagnostic`, and `Semantic Mapper`) backed by **ChromaDB** semantic recipe caching and a 5D token/RPM/RPD/TPM/TPD ledger.
3. **Layer 3 — Semantically Armored 55-Tool Deterministic Execution Engine:** Enforces high-cardinality **Semantic Armor (`>95%` uniqueness lock)** on Primary Keys and PII fields, non-destructive **Quarantine Vault** isolation, and **Two-Sample Kolmogorov-Smirnov (KS) Statistical Drift Rollbacks** ($p < 0.05, D_{KS} > 0.10$) alongside a 5-pillar `DataQualityValidator` and Human-in-the-Loop (HITL) Safety Gate.
4. **Layer 4 — Self-Healing Executive Analytics Agent & Interactive Bento Studio:** Automatically maps cross-file Primary/Foreign Key ($PK \rightarrow FK$) graphs, executes AST-guarded analytics with 3-attempt self-healing, renders an 8-mode interactive **Bento Studio** with linear regression overlays and PowerBI-style **Division Trees**, and exports publication-ready **HTML/PDF Executive Dossiers** with embedded vector SVG charts and Mermaid.js flowcharts.

---

## 🖼️ System Walkthrough & Visual Interface

### 1. Executive Analytics Bento Studio & Cross-Dataset `PK ➔ FK` Schema Discovery
![Executive Analytics Bento Studio & Mermaid PK/FK Map](assets/01_bento_studio_and_pk_fk_map.png)
*The 3-pane workspace analyzing 9 heterogeneous datasets (690 validated records, 13 Primary Keys, 8 Foreign Key links). The center canvas displays the resizable **Bento Studio** (Bar, Radar, and Donut sub-cards with statistical mean $\pm$ SD overlays), while the right panel renders an automated **Mermaid.js Entity-Relationship (`PK ➔ FK`) Flowchart**.*

### 2. Agentic Grid Copilot & Cell-Level Forensic Heatmap
![Agentic Grid Copilot & Forensic Heatmap](assets/02_agentic_grid_copilot_heatmap.png)
*Built-in paginated **Agentic Grid Copilot** displaying real-time **Forensic Heatmap** coordinates (Deep Red = Null/Empty, Neon Purple = Trapped Arrays/Mojibake, Amber = Mathematical Outliers/Negative Domain Violations), per-column health bars, deterministic Gatekeeper quick-fix chips, and natural-language steering.*

### 3. Human-in-the-Loop (HITL) AI Safety Gate
![AI Safety Gate Modal](assets/03_hitl_safety_gate.png)
*When micro-agent confidence drops below `0.85` or pre-execution guardians detect structural risk, the **AI Safety Gate** pauses execution and presents plain-English decompilations, explicit Before ➔ After mapping badges, Approve/Reject toggles, and custom steering prompts.*

### 4. 5-Stage Visual Lineage & Forensic Audit Vault
![Forensic Lineage & Quality Report Modal](assets/04_forensic_lineage_and_report.png)
*Every sanitized dataset maintains a persistent forensic audit trail featuring an **AI Observer Summary**, a **5-Stage Visual Lineage Pipeline** (`1. Raw Source ➔ 2. Defensive Armor ➔ 3. Verified DSL ➔ 4. Quarantine Vault ➔ 5. BI Ready`), downloadable JSON logs, and a 5-pillar Markdown Data Quality Report.*

### 5. Live Multi-Agent Telemetry & Quarantine Isolation Pool
| Live Swarm Telemetry Stream | Sanitized & Quarantine Asset Pool |
| :---: | :---: |
| ![Live Swarm Telemetry](assets/05_swarm_live_telemetry.png) | ![Sanitized and Quarantine Pool](assets/06_sanitized_and_quarantine_pool.png) |

---

## 📊 Empirical Evaluation & Benchmark Summary

Evaluated across **28 benchmark datasets (107,085 records)** spanning 8 file formats and a **500-trial programmatic fault-injection suite**, the proposed architecture outperforms Naive Pandas (`df.dropna()`), the Deterministic Shield alone (no LLM swarm), and Single Monolithic LLM baselines:

### 4-Way Architecture Ablation Study ($N = 28$ Datasets)

| Architecture Configuration | Overall Quality Score (0–100) | Accounted Row Retention (%) | Validity & Type Hygiene (%) | Primary Key / PII Integrity (%) |
| :--- | :---: | :---: | :---: | :---: |
| **1. Naive Pandas Baseline (`df.dropna()`)** | `86.42` | `46.85%` | `89.10%` | `100.0%` |
| **2. Deterministic Shield Only (No LLM Agents)** | `92.15` | `100.0%` | `81.40%` | `100.0%` |
| **3. Single Monolithic LLM (Unguarded Code Gen)** | `91.48` | `88.20%` | `84.70%` | `75.0%` |
| **4. Proposed Swarm + Semantically Armored DSL** | **`98.88`** | **`100.0%`** | **`98.96%`** | **`100.0%`** |

### Programmatic Fault-Injection Benchmark ($N = 500$ Adversarial Trials + $N = 100$ Benign Control, 0.0% Empirical FP)

| Fault Taxonomy Class | Injected Trials ($n$) | Intercepted / Blocked | Detection Rate | Recovery / Mitigation Mechanism Triggered |
| :--- | :---: | :---: | :---: | :--- |
| **Class A:** Hallucinated DSL Tool Names | 100 | 100 / 100 | **100.0%** | Hallucination Trap raises `ValueError` ➔ `HealerAgent` maps to valid `GLOBAL_REGISTRY` tool. |
| **Class B:** Semantic Armor PK/PII Imputation | 100 | 100 / 100 | **100.0%** | `_is_locked_column` (`>95%` uniqueness / ID keyword) blocks `fill_null_*`; routes to HITL. |
| **Class C:** Statistical Drift ($D_{KS} > 0.10$) | 100 | 100 / 100 | **100.0%** | `scipy.stats.ks_2samp` ($p < 0.05, D_{KS} > 0.10$) triggers automatic column rollback. |
| **Class D:** Destructive `dropna` / OS Script | 100 | 100 / 100 | **100.0%** | AST keyword filter & 10-row dry-run sandbox block execution before full-table write. |
| **Class E:** Upstream Crash / Buffer Overflow | 100 | 100 / 100 | **100.0%** | Regex & length (`>100` chars) sieve isolates compromised rows to Quarantine Vault. |
| **Total Across All 5 Fault Classes** | **500** | **500 / 500** | **100.0%** | **100% of structural, statistical, and registry faults intercepted prior to disk commit.** |

### Execution Latency & Token Economics (Verified via `python benchmark_suite.py`, $n = 10$ Trials/Scale)

| Workload Scale | Local Engine $p50$ | Local Engine $p95$ | Local Engine $p99$ | End-to-End Swarm $p50$* | Prompt Tokens / 1K Rows (`len // 4`) | Pass-1 ➔ Pass-2 Convergence |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **Small Tables** (100–1,500 rows) | `149.7 ms` | `217.8 ms` | `217.9 ms` | `4.2 s` (`0.03 s` Cached) | `528.7 tokens / 1K` | `91.7%` Pass 1 ➔ `100.0%` Pass 2 |
| **Medium Tables** (5,000–10,000 rows) | `762.3 ms` | `868.5 ms` | `888.4 ms` | `6.8 s` (`0.18 s` Cached) | `79.3 tokens / 1K` | `83.3%` Pass 1 ➔ `100.0%` (or HITL) |
| **Large Tables** (50,000 rows) | `3,576.9 ms` | `3,812.9 ms` | `3,856.7 ms` | `8.4 s` (`0.61 s` Cached) | **`15.86 tokens / 1K`** | `100.0%` Pass 1 (Score: `99.70`) |

*\*End-to-End Swarm $p50$ reflects uncached multi-agent cloud API round-trip latency; parenthetical values show ChromaDB semantic cache-hit bypass latency.*


## 🗂️ Repository Architecture

```text
Data-Analyst-AI-Assistant/
├── app.py                          # Flask API Server, Vectorized X-Ray Sieves, HITL Worker & SVG Dossier Compiler
├── benchmark_suite.py              # Reproducible N=500 Fault-Injection, N=100 Control, Ablation & Latency Suite
├── benchmark_output/               # Verified benchmark_summary.json telemetry

├── main.py                         # Headless CLI Batch Pipeline Runner
├── task_queue.py                   # SQLite WAL Atomic Task Queue & Concurrency Lock Manager
├── requirements.txt                # Python Backend Dependencies
├── .env.example                    # Safe Template for Rolling Free-Tier LLM API Keys
├── core/
│   ├── analyst.py                  # AST-Sandboxed Executive Analytics Agent, PK/FK Discovery & Bento Builder
│   ├── cleaner.py                  # 55-Tool Deterministic Execution Engine, Semantic Armor & KS Drift Guardrail
│   ├── ingestor.py                 # Magic-Byte Content Sniffer & Multi-Format Universal Ingestor
│   ├── matrix_splitter.py          # Heuristic Schema Sniffer for Stacked Multi-Table Excel/CSV Reports
│   ├── registry.py                 # Single Source of Truth for the 55-Tool Domain-Specific Language (DSL)
│   ├── validator.py                # 5-Pillar DataQualityValidator (Completeness, Validity, Contextual, Uniqueness, Retention)
│   └── micro_agents/               # 13 Modular Specialized Agent Personas + Supervisor Dispatcher
│       ├── supervisor_agent.py
│       ├── structural_agent.py
│       ├── casting_agent.py
│       ├── formatting_agent.py
│       ├── imputation_agent.py
│       ├── anomaly_agent.py
│       ├── fuzzy_agent.py
│       ├── geospatial_agent.py
│       ├── join_agent.py
│       ├── critic_agent.py
│       ├── healer_agent.py
│       ├── orchestrator_agent.py
│       ├── diagnostic_agent.py
│       └── semantic_mapper_agent.py
├── utils/
│   └── swarm_manager.py            # 5D Quota-Aware Smart Router, Jitter Pacing & 60s RPM Rollover Engine
├── frontend/                       # React 19 + Vite + Tailwind CSS + Recharts + Mermaid.js Workspace UI
│   ├── package.json
│   └── src/
│       ├── App.jsx                 # Multi-Window Grid Copilot, HITL Safety Gate, Bento Studio & Dossier UI
│       └── main.jsx
├── data/
│   └── raw/                        # Reproducible Benchmark Generators & Multi-Format Torture Test Suites
│       ├── generate_chaos.py
│       ├── generate_realistic_tests.py
│       └── generate_scaled_tests.py
└── assets/                         # System Screenshots & Sample Executive Business Intelligence Dossier PDF
```

---

## 🚀 Quick-Start Installation & Setup

### 1. Clone the Repository & Install Backend Dependencies
```bash
git clone https://github.com/T-kiruthika/Data-Analyst-AI-Assistant.git
cd Data-Analyst-AI-Assistant

python -m venv venv
# Windows:
venv\Scripts\activate
# macOS / Linux:
source venv/bin/activate

pip install -r requirements.txt
```

### 2. Configure Your `.env` API Keys
Copy `.env.example` to `.env` and add at least one (or multiple) free-tier API keys for the 5D Smart Router:
```bash
cp .env.example .env
```
*(Supported providers in `utils/swarm_manager.py`: Google Gemini, Groq, Cloudflare Workers AI, Cohere, Mistral, OpenRouter, LLM7, and Pollinations anonymous fallback).*

### 3. Launch the Backend & React Frontend
Open **two terminals**:

**Terminal 1 — Start the Flask Backend (`http://127.0.0.1:5000`):**
```bash
python app.py
```

**Terminal 2 — Start the React 19 Vite Frontend (`http://localhost:5173`):**
```bash
cd frontend
npm install
npm run dev
```

---

## 📖 Citation

If you reference or build upon this architecture in your academic research, please cite the published preprint on **Zenodo (CERN)**:

```bibtex
@article{thanikachalam2026dataanalyst,
  title     = {Data Analyst AI Assistant: A Semantically Armored Multi-Agent Framework and Deterministic Execution Engine for Autonomous Data Hygiene and Executive Business Intelligence},
  author    = {Thanikachalam, Kiruthika},
  year      = {2026},
  month     = oct,
  publisher = {Zenodo},
  version   = {v2},
  doi       = {10.5281/zenodo.23682749},
  url       = {https://doi.org/10.5281/zenodo.23682749}
}
```

---

## 📜 License & Author

* **Author:** Kiruthika Thanikachalam (B.Tech in Artificial Intelligence & Data Science)
* **ORCID / Preprint Record:** [https://doi.org/10.5281/zenodo.23682749](https://doi.org/10.5281/zenodo.23682749)
* **License:** Creative Commons Attribution 4.0 International ([CC BY 4.0](https://creativecommons.org/licenses/by/4.0/))
