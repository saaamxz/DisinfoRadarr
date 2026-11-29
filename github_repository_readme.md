# DisinfoRadar — AI-Driven Predictive Cognitive Defense & Early Warning System

[![Competition](https://img.shields.io/badge/AI%20Hackathon%202026-Track%202%3A%20Agentic%20AI-0284C7)](#)
[![UN SDG](https://img.shields.io/badge/UN%20SDG%2016-Peace%2C%20Justice%20%26%20Strong%20Institutions-0D9488)](#)
[![Institution](https://img.shields.io/badge/Assiut%20National%20University-Faculty%20of%20CS%20%26%20AI-0F172A)](#)

**DisinfoRadar** is an AI-driven predictive cognitive defense and early warning prototype built for **2026 Hackathon: Artificial Intelligence for Sustainable Innovation** (AI Summit 2026, Cairo, Egypt) under **Track 2: Agentic AI & Autonomous Intelligent Systems** and aligned with **UN SDG 16 (Peace, Justice & Strong Institutions)**.

---

## Team & Academic Supervision

* **Institution:** Faculty of Computer Science & Artificial Intelligence, Assiut National University, Egypt
* **Team Members (Fourth Year):**
  * **Ebtesam Ahmed Ali** (Team Lead)
  * **Mohamed El-Moataz Bellah Mohamed El-Sadek**
  * **Maria Ashraf Halim**
  * **Aisha Osama Mohamed**
* **Academic Supervisor:** **Prof. Dr. Khaled Fathy Hussein**

---

## Core Idea & Differentiation

Conventional fact-checking tools and social monitoring dashboards typically operate reactively—flagging false narratives only after viral saturation—and evaluate isolated signals in silos (text veracity alone, bot metadata alone, or sentiment alone).

**DisinfoRadar** shifts cognitive defense from post-hoc detection to **predictive early warning** by fusing four complementary risk dimensions into a calibrated **0–100 Threat Score**:

1. **Content Credibility Risk ($F$):** Linguistic deception/misinformation likelihood via fine-tuned DistilBERT.
2. **Automated Bot Likelihood ($B$):** Behavioral account automation probability via a 300-tree Random Forest classifier.
3. **Campaign Coordination ($C$):** Synchronized cross-account amplification and narrative coordination cues.
4. **Emotional Escalation Risk ($S$):** High-arousal affective framing via multi-label DistilBERT emotion classification.

### Weighted Threat Fusion Formula

$$\text{Threat Score} = \alpha F + \beta B + \gamma C + \delta S \quad \text{subject to } \alpha + \beta + \gamma + \delta = 1$$

* **Default Initialized Weights:** $\alpha = 0.30$ ($F$), $\beta = 0.25$ ($B$), $\gamma = 0.30$ ($C$), $\delta = 0.15$ ($S$)
* **Operational Triage Tiers:**
  * **Low (`0–39`):** Routine passive monitoring; normal organic discourse.
  * **Medium (`40–64`):** Watchlist elevation; emerging narrative velocity and affective shifts.
  * **High (`65–84`):** Priority analyst triage; elevated bot amplification and coordination cues.
  * **Critical (`85–100`):** Immediate early-warning alert; escalate to human verification teams.

> **Engineering Transparency Note on Coordination ($C$):** In the current hackathon prototype, $C$ is read directly from pre-structured scenario datasets (`cognitive_defense_complete_dataset.csv`) or computed as a derived proxy when exploring interactive slider adjustments in the web console. Full graph-based network clustering, Graph Neural Networks (GNNs), and temporal burst modeling across live social graphs are scoped as the next engineering milestone.

---

## Datasets, Recorded Baseline Results & Roadmap Targets

| Dataset / Evaluation Asset | Role in DisinfoRadar | Recorded Baseline Metrics & Structure |
| :--- | :--- | :--- |
| **LIAR Dataset** | Fake news credibility risk ($F$) via DistilBERT | Accuracy: `68.10%`, Precision: `63.53%`, Recall: `61.29%`, F1: `62.39%`, ROC-AUC: `72.87%` |
| **GoEmotions Dataset** | Emotion risk ($S$) via DistilBERT (`th = 0.25`) | Micro F1: `60.25%` (Precision: `57.17%`, Recall: `63.69%`), Macro F1: `43.48%` |
| **Cresci-2017 Dataset** | Social bot likelihood ($B$) via Random Forest (300 trees, 12 features) | Accuracy: `96.55%`, Precision: `98.15%`, Recall: `97.29%`, F1: `97.72%`, ROC-AUC: `99.15%` |
| **`cognitive_defense_complete_dataset.csv`** | Multi-scenario evaluation & dashboard benchmark | `240` rows across `4` scenarios (`60` each) with $F, B, C, S$, Threat Score, Tier & lead minutes |
| **`crisis_data.csv`** | Chronological escalation & coordination testing | `14` posts (`Normal`, `Emerging`, `Coordinated Attack`) with account metadata |

### Validation Roadmap Targets
* **Target Classification Benchmarks:** Accuracy `> 92%`, Precision `> 90%`, Recall `> 91%`, F1-score `> 90%`, and ROC-AUC `> 0.95` across multi-platform crisis streams.
* **Early Warning & Ablation Protocol:** Quantifying **Early Warning Time (EWT)** lead minutes before viral saturation and conducting single-module **Ablation Studies** removing $F$, $B$, $C$, and $S$ individually.

---

## Repository Structure

```text
DisinfoRadar/
├── README.md                                  # Project overview, team, metrics & usage guide
├── AI_MODEL_DOCUMENTATION.md                  # Detailed model cards, datasets & ethical safeguards
├── dashboard/
│   └── index.html                             # Interactive Cognitive Defense & Early Warning Console
├── data/
│   ├── cognitive_defense_complete_dataset.csv # 240-row multi-scenario evaluation dataset
│   └── crisis_data.csv                        # 14-post chronological escalation dataset
├── models/                                    # Saved classifiers / inference scripts
└── docs/                                      # Technical report, pitch deck & demo script
```

---

## Running the Interactive Console Locally

1. Clone the repository:
   ```bash
   git clone https://github.com/<your-username>/DisinfoRadar.git
   cd DisinfoRadar
   ```
2. Open `dashboard/index.html` directly in any modern browser, or serve locally via Python:
   ```bash
   python -m http.server 8000
   ```
3. Navigate to `http://localhost:8000/dashboard/` to inspect crisis scenarios, chronological escalation states, and live weight sensitivity tuning ($\alpha, \beta, \gamma, \delta$).

---

## Responsible AI & Ethical Safeguards

* **Human-in-the-Loop Triage:** Supports analyst prioritization rather than automated censorship, content takedowns, or account bans.
* **Bias & Civic Debate Awareness:** Accounts for moderate baseline accuracy on noisy benchmarks (LIAR, GoEmotions) and passionate organic public discourse to reduce false positives.
* **Privacy Protection:** Trained and evaluated strictly on public benchmark and synthetic/scenario datasets without exposing private user data.