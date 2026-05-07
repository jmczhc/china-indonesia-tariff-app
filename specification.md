# Project: China–Indonesia Automated Tariff Mapping Web App

---

## 1. Project Overview

This project aims to build an AI-first web application that maps product classification codes and tariff information between **China (10-digit)** and **Indonesia (8-digit BTKI/AHTN)**.

The system enables users to input a **product description, HS code, or local tariff code** and retrieve the **top 5 most likely corresponding classifications** in the target country, with **confidence scores, explanations, and tariff references**.

The system prioritizes:
- Explainability over black-box AI
- Hybrid matching (structured + semantic)
- Clear uncertainty signaling

---

## 2. Core Functional Requirements

### 2.1 Search Inputs

The system must support:

- **Product Description**
  - Free-text, vague, or incomplete input
  - Requires semantic understanding

- **HS Code**
  - Standard 6-digit Harmonized System code

- **Local Codes**
  - China: 10-digit customs codes
  - Indonesia: 8-digit BTKI/AHTN codes

---

### 2.2 Result Outputs (Top 5 Matches)

For every query, return **Top 5 ranked candidates** including:

- Matched Code (target country)
- Product Description
- Confidence Score (0–100%)
- Match Label:
  - Exact Match
  - Likely Match
  - Partial Match
  - Manual Review Required
- Explanation (traceable reasoning)
- Tariff Data (rate / type / notes)
- References (public sources)

---

## 3. Business Logic & Matching Strategy

### 3.1 HS Anchor Strategy

All mappings must first resolve to a **6-digit HS anchor**:

Input → HS Anchor (6-digit) → National Code Expansion → Ranking

---

### 3.2 Candidate Retrieval

Candidates are retrieved via:

- HS prefix matching (6-digit / fallback 4-digit)
- Semantic similarity (embedding-based)
- RAG over structured tariff datasets

---

### 3.3 Confidence Scoring Model

Confidence Score (0–100%) is computed as:

- HS Prefix Match Score (0–40)
- Semantic Similarity Score (0–30)
- Tariff Structure Alignment (0–20)
- Heuristic Adjustments (0–10)

#### Component Details

- HS Prefix Match
  - 6-digit match → strong signal
  - 4-digit match → weaker signal

- Semantic Similarity
  - Based on embedding similarity between descriptions

- Tariff Structure Alignment
  - Checks consistency in classification granularity

- Heuristics
  - Penalize ambiguity
  - Boost consistent mappings

---

### 3.4 Match Label Rules

- **Exact Match**
  - HS 6-digit identical AND semantic similarity > 90%

- **Likely Match**
  - HS 6-digit match with minor differences

- **Partial Match**
  - HS 4-digit match OR moderate semantic overlap

- **Manual Review Required**
  - Confidence < 40% OR conflicting signals

---

### 3.5 One-to-Many Mapping

The system must support:

- One source code mapping to multiple target codes
- Each candidate scored independently

---

### 3.6 Divergence Management

The system must detect:

- Differences beyond HS 6-digit level
- Country-specific extensions

Explanations must highlight:
- Where divergence occurs
- Why mappings differ

---

### 3.7 Fallback Mechanism

The system MUST return:

"Manual Review Required" if:

- Confidence score < 40%
- No HS anchor found
- Multiple conflicting candidates

---

## 4. System Architecture

### 4.1 Components

- Frontend
  - Search interface (simple, demo-ready)

- Logic Layer
  - HS anchor detection
  - Retrieval + ranking engine
  - Explanation generator (LLM-assisted)

- Data Layer
  - Structured tariff database
  - RAG over public sources

---

### 4.2 Processing Pipeline

1. Input Parsing  
2. HS Anchor Detection  
3. Candidate Retrieval (RAG + prefix match)  
4. Scoring & Ranking  
5. Explanation Generation  
6. Output Formatting  

---

## 5. Data Layer Specification

### 5.1 Data Sources (Public Only)

- China Customs Tariff Schedule (MOF / GACC)
- Indonesia BTKI Tariff Book
- WTO HS reference tables
- Public classification datasets

---

### 5.2 Data Structure

All data normalized into:

(code, country, hs6, description, tariff_rate, tariff_type, notes, source)

---

### 5.3 Constraints

- No fabricated tariff data
- No non-public databases
- All outputs must be traceable to sources

---

## 6. Explainability Requirements

Each result must include:

- Matching basis:
  - HS prefix
  - Semantic similarity
  - Structural alignment

- Source reference
- Reason for ranking

The system must avoid:
- Black-box outputs
- Unjustified confidence scores

---

## 7. Evaluation & Validation

The system should support:

- Top-1 accuracy (where ground truth exists)
- Top-5 coverage
- Human validation sampling
- Consistency across repeated queries

Optional:
- Small manual benchmark dataset

---

## 8. Development Methodology (AI-First SDD)

### 8.1 Workflow

- Plan Phase
  - Generate plan.md

- Execution Phase
  - Generate unit tests (TDD)
  - Implement logic + UI

- Review Phase
  - Log iterations in development_log.md

---

### 8.2 AI Role

AI handles:
- Code generation
- Tests
- Retrieval logic
- Explanation templates

Human ensures:
- Data correctness
- Logic validity
- Edge case handling

---

## 9. Compliance & Risk Handling

The system MUST NOT:

- Imply legal or binding customs decisions
- Present uncertain matches as definitive
- Use unverifiable data

All outputs must be framed as:

Decision support, not legal advice

---

## 10. Deliverable Alignment

This specification supports:

- Prototype web app
- Demo scenarios
- Documentation
- Reflection analysis

---