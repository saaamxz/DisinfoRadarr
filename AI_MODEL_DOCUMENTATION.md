# AI Model Documentation — DisinfoRadar

This document provides technical model cards, dataset specifications, fusion rules, evaluation metrics, and ethical safeguards for **DisinfoRadar** (**AI-Driven Predictive Cognitive Defense & Early Warning System**), developed for **2026 Hackathon: Artificial Intelligence for Sustainable Innovation** (**Track 2: Agentic AI & Autonomous Intelligent Systems**, aligned with **UN SDG 16: Peace, Justice & Strong Institutions**).

## Team & Academic Supervision

- **Institution:** Faculty of Computer Science & Artificial Intelligence, Assiut National University, Egypt
- **Team Members (Fourth Year):** Ebtesam Ahmed Ali (Lead), Mohamed El-Moataz Bellah Mohamed El-Sadek, Maria Ashraf Halim, Aisha Osama Mohamed
- **Academic Supervisor:** Prof. Dr. Khaled Fathy Hussein

---

## 1. Overview of the Multi-Signal Risk Pipeline

Traditional misinformation tools typically evaluate a single isolated signal—such as textual veracity alone or standalone account features—and often trigger only after a narrative has already reached viral saturation. **DisinfoRadar** shifts from post-hoc detection to **predictive cognitive defense and early warning** by combining four complementary risk signals into a continuous `0–100` **Threat Score**:

$$
\text{Threat Score} = \alpha F + \beta B + \gamma C + \delta S \quad \text{where } \alpha + \beta + \gamma + \delta = 1
$$

- **Signal Definitions (`0–100` scale):**
  - **$F$ (Content Credibility / Fake News Risk):** Estimates the likelihood that a claim or statement is misleading or false.
  - **$B$ (Automated Bot Likelihood):** Estimates whether an account exhibits automated or bot-like behavioral patterns.
  - **$C$ (Campaign Coordination):** Captures synchronized timing, shared narrative push, or multi-account amplification cues.
  - **$S$ (Emotional Escalation Risk):** Captures high-arousal affective patterns (e.g., fear, anger, outrage) that accelerate crisis amplification.
- **Default Initialized Weights:** $\alpha = 0.30$ ($F$), $\beta = 0.25$ ($B$), $\gamma = 0.30$ ($C$), $\delta = 0.15$ ($S$). When users adjust weights interactively in the dashboard, weights are kept normalized so they sum to `1` (`100%`) before computing the updated score.
- **Operational Triage Tiers:**
  - **Low (`0–39`):** Routine passive monitoring; baseline organic discourse with no immediate escalation signs.
  - **Medium (`40–64`):** Elevated watch list; emerging narrative velocity or early behavioral/affective shifts.
  - **High (`65–84`):** Priority analyst triage; elevated bot likelihood or coordination cues requiring inspection.
  - **Critical (`85–100`):** Immediate early-warning alert; high-severity convergence escalated for rapid human verification and institutional response.
- **Alignment with Track 2 (Agentic AI & Autonomous Intelligent Systems):** Orchestrates specialized models and scenario evaluators to reason across multiple signals, track escalation trajectories for early warning, and assist human analysts via transparent decision support.

---

## 2. Model Cards & Signal Specifications

### 2.1 Content Credibility Risk ($F$) — DistilBERT on LIAR

- **Purpose:** Estimates textual credibility and deception risk from claims or posts before widespread viral spread.
- **Architecture:** Fine-tuned **DistilBERT** sequence classification model (a distilled, lighter transformer architecture retaining strong contextual language representations with faster inference than full BERT).
- **Training & Evaluation Benchmark:** **LIAR** dataset (political statements benchmark with fine-grained truthfulness labels mapped to credibility/risk scoring).
- **Recorded Baseline Performance:**
  - **Accuracy:** `68.10%`
  - **Precision:** `63.53%`
  - **Recall:** `61.29%`
  - **F1-Score:** `62.39%`
  - **ROC-AUC:** `72.87%`
- **Key Limitations & Notes:** Short political statements and claims in **LIAR** often carry implicit context, nuance, or ambiguity, leading to moderate baseline metrics. This reinforces why DisinfoRadar fuses $F$ with bot, coordination, and emotional signals rather than relying on text classification alone.

### 2.2 Emotional Escalation Risk ($S$) — DistilBERT on GoEmotions

- **Purpose:** Detects affective patterns and high-arousal emotional triggers (such as fear, anger, outrage, or urgency) that frequently amplify crisis rumors and polarization.
- **Architecture:** Multi-label **DistilBERT** emotion classification model.
- **Training & Evaluation Benchmark:** **GoEmotions** fine-grained emotion dataset, evaluated using a classification threshold of **`0.25`**.
- **Recorded Baseline Performance (at threshold `0.25`):**
  - **Micro F1-Score:** `60.25%` (Precision: `57.17%`, Recall: `63.69%`)
  - **Macro F1-Score:** `43.48%`
- **Key Limitations & Notes:** Multi-label emotion benchmarks include class imbalance across less frequent emotions (explaining why Macro F1 is lower than Micro F1). Moreover, strong emotional expression is common in genuine public or crisis reactions and must not be equated on its own with coordinated disinformation.

### 2.3 Automated Bot Likelihood ($B$) — Random Forest on Cresci-2017

- **Purpose:** Estimates the probability that an account exhibits automated or bot-like behavioral patterns rather than organic human activity.
- **Architecture:** **Random Forest** ensemble classifier configured with **`300` decision trees** and **`12` account/behavioral features** (capturing account age, posting frequency/rate, follower-to-following ratios, and activity/profile characteristics).
- **Training & Evaluation Benchmark:** **Cresci-2017** annotated social account benchmark.
- **Recorded Baseline Performance:**
  - **Accuracy:** `96.55%`
  - **Precision:** `98.15%`
  - **Recall:** `97.29%`
  - **F1-Score:** `97.72%`
  - **ROC-AUC:** `99.15%`
- **Key Limitations & Notes:** Strong behavioral bot detection indicates automation rather than malicious intent by itself (for example, legitimate automated news or alert feeds). Pairing $B$ with credibility ($F$), coordination ($C$), and emotional risk ($S$) helps distinguish coordinated influence campaigns from benign automation.

### 2.4 Campaign Coordination ($C$) — Current Prototype Scope & Roadmap

- **Purpose:** Captures synchronized posting patterns, shared narrative momentum, and coordinated multi-account amplification.
- **Current Prototype Behavior (Strict Provenance):** In the current hackathon prototype, coordination scores ($C$) are read from pre-structured scenario datasets (`cognitive_defense_complete_dataset.csv`) or computed as a derived proxy when exploring interactive slider adjustments in the live console.
- **Planned Engineering Expansion:** Full social network graph clustering, Graph Neural Networks (GNNs), and temporal burst modeling across live multi-account interaction graphs are explicitly scoped as the next engineering milestone.

---

## 3. Scenario & Benchmark Evaluation Datasets

1. **`cognitive_defense_complete_dataset.csv`**
   - **Structure:** `240` rows distributed across `4` distinct scenarios (`60` rows per scenario).
   - **Fields & Role:** Contains precomputed signal scores ($F, B, C, S$), overall `threat_score`, operational `threat_level` (`Low`, `Medium`, `High`, `Critical`), and `early_warning_lead_minutes` to evaluate multi-scenario risk scoring and triage tiers.

2. **Additional Benchmark Context:** Research and validation planning also reference broader misinformation, rumor, and bot benchmarks (such as **FakeNewsNet**, **PHEME**, and **Botometer**) alongside crisis social streams as the framework scales.

---

## 4. Validation Targets, Early Warning Time (EWT) & Ablation Plan

To keep reporting transparent, **recorded baseline metrics** from the current trained models (Section 2) are clearly separated from **target evaluation objectives** for full multi-platform crisis validation:

- **Target Performance Objectives:** Across multi-platform crisis evaluation streams, the validation roadmap targets **Accuracy `> 92%`**, **Precision `> 90%`**, **Recall `> 91%`**, **F1-Score `> 90%`**, and **ROC-AUC `> 0.95`**.
- **Early Warning Time (EWT):** Measures the lead time (in minutes) between an early-warning alert and widespread viral dissemination so analysts and institutions can intervene proactively before peak saturation.
- **Single-Module Ablation Studies:** Systematically removes one signal component at a time ($F$, $B$, $C$, or $S$) and measures performance or early-warning degradation to quantify the individual and combined contribution of each signal.

---

## 5. Responsible AI, Transparency & Governance

- **Human-in-the-Loop Only:** DisinfoRadar serves strictly as an analytical triage and decision-support system; it does not perform automated content takedowns, censorship, or account suspensions.
- **Civic Debate & False-Positive Safeguards:** Accounts for moderate baseline performance on noisy datasets (**LIAR** and **GoEmotions**) and high-emotion organic civic discussions so legitimate public expression is not misclassified as coordinated disinformation.
- **Strict Provenance & Privacy:** Clearly separates verified model metrics and scenario records from interactive slider simulations and planned graph/GNN modules, while relying on public benchmark and structured scenario datasets without exposing private user data.
