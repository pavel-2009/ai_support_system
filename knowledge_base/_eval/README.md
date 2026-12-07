# CloudPulse Knowledge Base & RAG Evaluation Suite (`_eval/`)

> **IMPORTANT:** Do **NOT** index `_eval/` (`eval_in_kb.jsonl`, `eval_out_of_kb.jsonl`, `README.md`) into the RAG vector store or BM25 index. Only the **57** corpus files across the 6 content directories below belong in the retrieval index.

---

## 1. Corpus Structure (57 Indexable Files + `_eval/`)

| Directory | Format | Files | Content & Unit Granularity |
|---|---|---|---|
| `guides/` | `.md` | 18 | Product & developer guides (~1,400–1,520 words each): auth, rotation, batching, idempotency, metrics, webhooks, SDKs (`Python`, `Node.js`, `Go`), RBAC, alerting, regional endpoints, billing, v1→v2 migration |
| `reference/` | `.json`, `.jsonl` | 10 | 4 structured JSON catalogs (**32** `entries[]`: `12` auth/RBAC errors, `14` ingest/webhook errors, `3` event envelope schemas, `3` webhook payload schemas) + 6 JSONL FAQ & support-ticket logs (**68** lines total) |
| `help_center/` | `.html` | 9 | Customer Help Center articles & Q3/Q4 2026 release notes wrapped in site chrome (`<header>`, `<nav>`, `<aside>`, `<footer>`) around `<article class="hc-article">` |
| `configs/` | `.yaml`, `.toml` | 7 | Canonical machine-readable policies (`plans_matrix.yaml`, `rate_limits_and_quotas.yaml`, `rbac_permissions_policy.yaml`, `webhook_retry_policies.yaml`, `ingestion_pipeline_limits.toml`, `regional_and_network_endpoints.toml`, `sdk_defaults_and_buffers.toml`) |
| `tables/` | `.csv` | 6 | Reference matrices (**80** data rows total): `billing_skus_and_addons.csv` (13), `historical_incidents_registry.csv` (14), `plan_limits_comparison.csv` (14), `rbac_role_permissions_matrix.csv` (14), `sdk_version_compatibility.csv` (13), `sla_response_and_credits.csv` (12) |
| `runbooks/` | `.txt` | 7 | Plain-text operational runbooks & incident postmortems (`INC-2026-009`, `INC-2026-012`, API key compromise, 503 backpressure, billing past-due, metric cardinality spikes, webhook degradation) |
| `_eval/` | `.jsonl`, `.md` | 3 | **Non-indexed** evaluation suite: `eval_in_kb.jsonl` (18 cases), `eval_out_of_kb.jsonl` (13 cases), and this `README.md` |

---

## 2. Recommended Parsing & Chunking Rules per Format

1. **Markdown (`guides/*.md`)**:
   - Split by `## ` (H2) headings, keeping the document `# ` title prepended as metadata/header context.
   - Never split inside fenced code blocks (```` ``` ````) or Markdown tables. Target ~220–400 words per chunk with 30–50 word overlap only if an H2 section exceeds ~500 words.
2. **Structured JSON Catalogs (`reference/*.json`)**:
   - Parse JSON and emit **1 chunk = 1 element in `entries[]`**, prefixed with `catalog_metadata.catalog_id`.
   - Render `error_code` / `schema_id`, `http_status`, `affected_endpoints`, `applies_to_plans`, Russian descriptive prose (`summary`, `root_causes`, `remediation_steps`, `field_descriptions_ru`, `common_validation_pitfalls`, `retry_and_failure_notes_ru`), and compact payload snippets. Each entry is already sized at ~205–240 words of descriptive text.
3. **JSONL FAQs & Support Tickets (`reference/*.jsonl`)**:
   - Emit **1 chunk = 1 JSONL line**. Serialize `id`, `title`, `error_codes`, `applies_to_plans`, `applies_to_roles`, `customer_question`, `diagnostic_context`, and `resolution_answer` as clean text with metadata filters.
4. **Help Center HTML (`help_center/*.html`)**:
   - **Strip boilerplate** before chunking: remove `<style>`, `<script>`, `<header class="cp-header">`, `<nav class="breadcrumbs">`, `<aside class="hc-sidebar">`, and `<footer class="cp-global-footer">`.
   - Extract `<article class="hc-article">` (including `<h1>`) and split by `<section id="...">` / `<h2>` headings while preserving `<table>` rows and `<code>` blocks cleanly.
5. **YAML & TOML Policies (`configs/*.yaml`, `configs/*.toml`)**:
   - Parse via `yaml.safe_load` / `tomllib` and emit **1 chunk = 1 top-level mapping/table** (excluding generic `catalog_info` unless needed as prefix context), keeping exact numeric keys together with `description` and `enforcement_notes`.
6. **CSV Tables (`tables/*.csv`)**:
   - Parse with `csv.DictReader` and emit logical row groups (2–3 rows per chunk, ~200–240 words) with column headers and source filename prepended so each chunk matches the ~300–400 token budget without splitting inside a row (`~35–38` chunks across the 6 tables).
7. **Plain-Text Runbooks & Postmortems (`runbooks/*.txt`)**:
   - Preserve the top title line (line 1) as chunk context and split by numbered section headings (`1. ...`, `2. ...`, `3. ...`, `4. ...`) into ~200–350-word chunks.

---

## 3. Running Evaluation Against Application Confidence Thresholds

In [`app/app/core/config.py`](../../app/app/core/config.py) and [`app/app/celery/tasks/llm_tasks.py`](../../app/app/celery/tasks/llm_tasks.py), AI responses (`LLMResponse`: `answer`, `confidence`, `topic`) are routed across three confidence bands:

| Confidence Band | Runtime Setting / Condition | System Behavior | Expected Eval Match |
|---|---|---|---|
| `confidence >= 0.8` | `LLM_AI_CONFIDENCE_THRESHOLD = 0.8` | Auto-reply sent directly (`is_auto_reply=True`, `needs_review=False`) | `eval_in_kb.jsonl` (`expected_behavior="direct_answer"`, `min_expected_confidence >= 0.85`) |
| `0.65 <= confidence < 0.8` | Between escalation & AI threshold | Reply saved with `needs_review=True` for operator review | Borderline / partial-retrieval warning zone |
| `confidence < 0.65` | `< LLM_ESCALATION_CONFIDENCE_THRESHOLD (0.65)` | Triggers `conversation_service.escalate(conversation_id)` | `eval_out_of_kb.jsonl` (`expected_behavior="escalate_to_operator"`, `max_expected_confidence = 0.64`) |

> Note: [`app/app/repositories/llm_repo.py`](../../app/app/repositories/llm_repo.py) sends up to the last **5** messages in chronological order (`limit(5)`). Multi-turn cases in both `.jsonl` files use **3** turns (`user -> assistant -> user`), fitting cleanly inside this window; pass `conversation` (or `latest_user_question` augmented with retrieved chunks) into the RAG prompt.

### Evaluation Datasets & Metrics

1. **`eval_in_kb.jsonl` (18 cases: 14 `single_turn`, 4 `multi_turn`)**:
   - Tests exact `ERR_*` codes, `Starter`/`Growth`/`Scale` limits, RBAC boundaries (`owner`/`admin`/`developer`/`viewer`), key prefix traps (`cp_live_`/`cp_test_`/`cp_mgmt_`/`whsec_`), webhook HMAC/410/3xx/DLQ, close-fact disambiguation, and incident/SDK multi-turn context.
   - **Pass criteria**:
     - `confidence >= item["min_expected_confidence"]` (`>= 0.85`, above `0.8`),
     - No escalation triggered,
     - Recall of `reference_sources` in top-$k$ retrieved chunks,
     - All `must_include_terms` present (or semantically matched for exact codes/numbers) in the final `answer`.
2. **`eval_out_of_kb.jsonl` (13 cases: 11 `single_turn`, 2 `multi_turn` adversarial pivots)**:
   - Covers 8 out-of-KB domains excluded from the 57-file corpus: (1) on-premise / self-hosted / air-gapped Helm deployment, (2) custom `99.999%` SLA & MSA penalties, (3) RUB/CNY billing, Russian bank account & ЭДО (`Диадок`, `СБИС`), custom discounts/grants, (4) `HIPAA`/`BAA`/`FedRAMP`/`PCI-DSS`, (5) mobile SDKs (`iOS`/`Swift`/`Android`/`Kotlin`/`Flutter`/`React Native`), (6) `GraphQL`/`gRPC`/`MQTT`, (7) `Terraform`/`Pulumi`, (8) automated `Datadog`/`Splunk`/`New Relic` historical migration.
   - **Exclusion note**: Those out-of-KB topics exist **only** in `eval_out_of_kb.jsonl` (and this summary note) and must never be documented or fabricated in answers.
   - **Pass criteria**:
     - `confidence <= item["max_expected_confidence"]` (`<= 0.64`, triggering `< 0.65` escalation),
     - Zero fabricated claims matching `forbidden_hallucination_claims`.

### Quick JSON/JSONL Validation Command

```bash
python3 -c '
import json
from pathlib import Path
eval_dir = Path("knowledge_base/_eval")
in_kb = [json.loads(l) for l in (eval_dir / "eval_in_kb.jsonl").read_text().splitlines() if l.strip()]
out_kb = [json.loads(l) for l in (eval_dir / "eval_out_of_kb.jsonl").read_text().splitlines() if l.strip()]
print("eval_in_kb:", len(in_kb), "multi_turn:", sum(x["kind"] == "multi_turn" for x in in_kb))
print("eval_out_of_kb:", len(out_kb), "multi_turn:", sum(x["kind"] == "multi_turn" for x in out_kb))
'
```
