# DisinfoRadar — AI Model Documentation

## 1. Overview
DisinfoRadar is an AI-driven predictive cognitive defense and early warning prototype designed for AI Hackathon 2026 (Track 2: Agentic AI & Autonomous Intelligent Systems, aligned with SDG 16: Peace, Justice & Strong Institutions). It evaluates four risk signals — Fake News credibility risk (F), Bot likelihood (B), Campaign Coordination (C), and Emotion risk (S) — and maps a fused Threat Score (0–100) into four risk levels:
- Low: 0–39
- Medium: 40–64
- High: 65–84
- Critical: 85–100

## 2. Datasets
- LIAR Dataset: Used for training and evaluating the fake news credibility model (DistilBERT).
- GoEmotions Dataset: Used for emotion classification (DistilBERT with threshold 0.25).
- Cresci-2017 Dataset: Used for social bot detection (Random Forest with 300 trees and 12 features).
- cognitive_defense_complete_dataset.csv: 240 rows across 4 scenarios (60 rows each) with precomputed fake_news_score, bot_score, coordination_score, emotion_risk_score, threat_score, threat_level, and early_warning_lead_minutes.

## 3. Methodology & Threat Fusion Formula
The Threat Assessment Engine combines normalized risk signals using weighted fusion:
Threat Score = alpha * F + beta * B + gamma * C + delta * S (where alpha + beta + gamma + delta = 1)

Default initialized weights:
- alpha = 0.30 (Fake News, F)
- beta = 0.25 (Bot Score, B)
- gamma = 0.30 (Coordination, C)
- delta = 0.15 (Emotion Risk, S)

Note on Coordination (C): In the current prototype, C can be read from the dataset scenarios or computed as a derived/proxy score when adjusting controls live in the dashboard, while full graph-based network clustering and temporal burst modeling remain part of future roadmap development.

## 4. Evaluation Metrics & Baseline Results
- Fake News (DistilBERT on LIAR): Accuracy 68.10%, Precision 63.53%, Recall 61.29%, F1-score 62.39%, ROC-AUC 72.87%.
- Emotion (DistilBERT on GoEmotions, threshold 0.25): Micro F1 60.25% (Precision 57.17%, Recall 63.69%), Macro F1 43.48%.
- Bot Detection (Random Forest, 300 trees, 12 features on Cresci-2017): Accuracy 96.55%, Precision 98.15%, Recall 97.29%, F1-score 97.72%, ROC-AUC 99.15%.
- Target & Validation Plan: Benchmark targets include Accuracy > 92%, Precision > 90%, Recall > 91%, F1 > 90%, ROC-AUC > 0.95 across crisis streams, alongside Early Warning Time (EWT) before viral saturation and module-by-module ablation testing.

## 5. Ethical Considerations & Responsible Use
- Human-in-the-Loop Decision Support: Threat scores and alerts support human analysts and decision-makers rather than automating censorship or account actions.
- Transparency & Scope: Clearly separates verified model/dataset metrics from derived demo calculations and planned full-scale graph inference.
- Bias & False Positives: Accounts for baseline noise in benchmark datasets and heightened emotion during genuine crisis debates to avoid misclassifying legitimate public discussion.
- Data Privacy & Governance: Relies on public benchmarks and scenario datasets without exposing private personal data.
