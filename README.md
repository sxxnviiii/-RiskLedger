# RiskLedger — Project Risk & Decision Log

A risk management platform with a 5×5 probability × impact heat matrix, decision journal with outcome tracking, mitigation plans with audit trails, and risk trend analytics.

## Features

- **5×5 Heat Matrix** — Interactive probability × impact grid highlighting risk concentration zones
- **Risk Register** — Filterable risk log with severity scoring, status tracking, owner assignment
- **Mitigation Planning** — Action items with deadlines, owners, and effectiveness ratings
- **Decision Journal** — Full decision records: context, options considered, rationale, impact, outcome tracking
- **Audit Trail** — Every risk change logged with old/new values, timestamps, and notes
- **Risk Analytics** — Severity distribution, status breakdown, trend analysis, mitigation effectiveness
- **Decision-Risk Linking** — Connect decisions to the risks that triggered them

## Tech Stack

Flask · SQLAlchemy · Chart.js · Jinja2 · SQLite

## Quick Start

```bash
pip install -r requirements.txt
python app.py
```

Open `http://localhost:5004` — Demo: `saanvi` / `password123`

## Design

Crimson/steel brutalist theme: horizontal top-bar navigation, Space Grotesk headings, JetBrains Mono for data, Inter for body. Hard edges, no rounded corners, industrial aesthetic.
