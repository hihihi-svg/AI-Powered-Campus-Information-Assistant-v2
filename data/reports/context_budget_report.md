# Model-Specific Context Budgeting & Assembly Report

**Formula Enforced:**
`available_evidence_tokens = model_context_window - system_prompt_tokens - conversation_tokens - user_query_tokens - reserved_generation_tokens - safety_margin`

## Assembly Simulation Across Model Profiles
| Model Profile | Total Window | Evidence Budget | Tokens Used | Included Chunks | Omitted Chunks | Remaining Tokens |
|---|---|---|---|---|---|---|
| `generic-8k` | 8,192 | 6,877 | 6,855 | 14 | 36 | 22 |
| `claude-3-5-sonnet` | 200,000 | 194,869 | 22,563 | 50 | 0 | 172,306 |
| `mistral-7b-instruct` | 4,096 | 3,421 | 3,421 | 7 | 43 | 0 |

## Assembly Guarantees
- **Strict Budget Enforcement:** Context assembly never overflows the available evidence budget.
- **No Silent Truncation:** Chunks are either included in their entirety or recorded as omitted in the manifest.
- **Header Provenance:** Every evidence block includes document title, source type, and page / department / thread references.
