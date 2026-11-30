# ALR-TW Trace Schema

> 適用版本：v1.0.1（套件 `1.0.1`）；功能與限制見 [1.0.1 功能與限制](V101_RELEASE.md)。


## v1.0.1 research state records

v1.0.1 流程以持久化 `ResearchRun` 與逐步 result 取代 caller 組裝 authority trace：

- `alr-tw.research-run/v1`：狀態、mode、privacy、obligations、coverage、source/evidence ids、TTL，以及 additive responsibility／registered-plan、workflow completion、research sufficiency、answer mode 與 `max_judgment_verifications` fields；
- Coverage v2 另保存 bounded query/time scope、provider scope、partial／error／timeout reason codes、absence gate 與可選 snapshot receipt reference；
- `alr-tw.finalization/v1`：server-owned sufficiency、pre-draft answer posture、`safe_to_draft`、blockers、qualifications、safe next actions 與 optional snapshot consistency；finalization 不授權 answer presentation，答案驗證拒答路徑另產生 structured refusal；
- 只有既有 `validate_legal_answer` 的 `validated`／`qualified` 結果才可作為答案呈現依據；
- `alr-tw.research-step-result/v1`：本次 obligation、provider calls、warnings、剩餘 obligations；
- `alr-tw.research-execution/v1`：單次 autonomous runner 的 stop reason、step count、
  overall/per-step `elapsed_ms`、精簡 provider calls、目前 state 及 finalization；
- `alr-tw.research-brief/v2`：非答案的來源／進度摘要；`verified_sources` 列具主題線索或
  明確指定的已核對來源，`pending_relevance_sources` 列關係待核對的已核對來源。
  兩組各最多 64 筆，各自保留總數與省略數；`source_verification_passed_count` 是兩組總數。
  `relevance_confirmed=false`、`claim_support_authorized=false`，不因分組提高來源或答案權限；
- `alr-tw.research-evidence-bundle/v1`：到達 draft boundary 後預設最多十二個新鮮、
  evidence-eligible sources，其中裁判最多五件；每來源最多八個 exact spans。固定
  `global_absence_claim_allowed=false`、`answer_authorized=false`；
- `alr-tw.legal-source-lookup/v1`：精確來源結果，固定 `claim_verified=false`；
- `alr-tw.legal-analysis-validation/v1`：profiles、各分支 scope、
  core-dimension coverage、民法逐要件舉證責任、server-owned reference
  findings、qualifications 與 blockers；
  固定 `authorizes_final_answer=false`、`semantic_entailment_performed=false`；
- `alr-tw.answer-validation/v4`：decision、claim support、citations、qualification、issue coverage 或 blockers。

Trace 不得記錄 API secret。TLR privacy metadata 不得包含未遮罩的 sensitive input。Blocked validation 的 `answer_text` 必須是 `null`；ephemeral validation 另回 `storage_purged=true`。

舊 `alr-tw.agentic_trace/v1` 保留 synthetic／externally-driven compatibility，但不得用它把 caller-attested source 注入 v1.0.1 evidence。

The public trace schema version is `alr-tw.agentic_trace/v1`.

This repository does not ship an LLM or agent implementation. Traces emitted by
`agentic_legal_research` and `run_agentic_demo` are deterministic synthetic
harness outputs that an external MCP client or LLM runtime can inspect. The
files under `examples/agentic_runs/*.json` are not recordings of agent
reasoning or live external tool execution.

## Main Objects

- `AgenticRunTrace`: optional trace kind, query, normalized query, steps, tool calls, decision trace, evidence, coverage, trust gate, claim grounding outputs (`answer_claims`, `claim_support`, `semantic_grounding_summary`, `semantic_failure_reasons`), final action, optional answer, and human review notes.
- `ToolCallTrace`: tool name, execution mode, input summary, output summary, status, and optional error code.
- `EvidenceRecord`: citation id, source id, source tier, citation use, title, snippet, official URL, and validation status.
- `TrustGateTrace`: safe flag, failure reasons, validation summary, and recommended action.
- `AnswerClaim`: claim id, claim text, claim type, referenced citation IDs, and importance.
- `ClaimSupport`: per-claim support status, supporting legal segments, risk flags, and review requirement.
- `SemanticGroundingSummary`: claim-support counts by status and semantic safety flag.

## Tool Execution Semantics

`execution_mode` is required to avoid overclaiming what happened inside the
public demo.

| Value | Meaning |
|---|---|
| `harness_recorded` | Deterministic harness step recorded by the public demo graph. |
| `actual_tool` | Server-recorded MCP tool call made by an external client during an open run. |

The public examples use `harness_recorded` and
`output_summary.trace_kind: "deterministic_harness_step"`. They are not live
external tool execution logs.

## Trace Kind

`trace_kind` is optional at the top level.

| Value | When it appears | Meaning |
|---|---|---|
| absent | `agentic_legal_research`, `run_agentic_demo`, and existing example traces | Deterministic harness trace with per-tool `output_summary.trace_kind: "deterministic_harness_step"`. |
| `externally_driven` | `begin_agentic_run` / `finalize_agentic_run` session traces | The server records and gates externally driven tool runs. Tool calls in these traces use `execution_mode: "actual_tool"`. |

Externally driven traces prove tool invocation through the MCP server. They do
not prove answer quality beyond the deterministic validation, claim-support,
coverage, and trust-gate checks represented in the trace.

## Decision Trace

`decision_trace` records the auditable decisions that connect evidence to the
final action. The public harness records citation-validation counts,
claim-support decision trace, and the trust-gate decision.

Clients should render answer content only when both conditions are true:

1. `trust_gate.safe_to_present == true`
2. `final_action == "answer"`

When `final_action != "answer"`, `answer` must be `null`.

Example traces live under `examples/agentic_runs/*.json` and are validated by tests.
