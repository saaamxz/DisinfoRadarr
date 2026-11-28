# DisinfoRadar — AI-Driven Predictive Cognitive Defense & Early Warning System

AI Hackathon 2026 | Track 2: Agentic AI & Autonomous Intelligent Systems | SDG 16: Peace, Justice & Strong Institutions

- Live Demo Console: https://aihack-five.vercel.app/
- Repository: https://github.com/saaamxz/AI-HACK

## Overview
DisinfoRadar is an AI-driven predictive cognitive defense and early warning prototype designed to detect and monitor coordinated disinformation signals during crises. It combines multi-signal indicators — Fake News credibility risk (F), Bot likelihood (B), Campaign Coordination (C), and Emotion risk (S) — into a unified Threat Score (0–100) mapped across four risk levels:
- Low: 0–39
- Medium: 40–64
- High: 65–84
- Critical: 85–100

## Threat Fusion Formula
Threat Score = alpha * F + beta * B + gamma * C + delta * S (where alpha + beta + gamma + delta = 1)

Default initialized weights:
- alpha = 0.30 (Fake News, F)
- beta = 0.25 (Bot Score, B)
- gamma = 0.30 (Coordination, C)
- delta = 0.15 (Emotion Risk, S)

## Trained Models & Datasets
- Fake News Module: DistilBERT on LIAR (Accuracy 68.10%, Precision 63.53%, Recall 61.29%, F1 62.39%, ROC-AUC 72.87%).
- Emotion Module: DistilBERT on GoEmotions with threshold 0.25 (Micro F1 60.25%, Precision 57.17%, Recall 63.69%, Macro F1 43.48%).
- Bot Detection Module: Random Forest with 300 trees and 12 features on Cresci-2017 (Accuracy 96.55%, Precision 98.15%, Recall 97.29%, F1 97.72%, ROC-AUC 99.15%).
- Datasets Included:
  - cognitive_defense_complete_dataset.csv (240 rows across 4 scenarios).

## How to Run the Demo
1. Open the live deployment at https://aihack-five.vercel.app/ or open the dashboard HTML file locally in any modern browser.
2. Optionally click "Load Dataset CSV" to load cognitive_defense_complete_dataset.csv.
3. Switch between LOW, MEDIUM, HIGH, and CRITICAL presets, inspect scenarios or posts, adjust live signal sliders, and export results via "Export CSV".

## Documentation & Ethics
See AI_MODEL_DOCUMENTATION.md for full dataset details, methodology, coordination transparency notes, evaluation metrics, and human-in-the-loop ethical considerations.
