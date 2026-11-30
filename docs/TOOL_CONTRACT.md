# ALR-TW Tool Contract

> 適用版本：v1.0.1（套件 `1.0.1`）；功能與限制見 [1.0.1 功能與限制](V101_RELEASE.md)。


## v1.0.1 interoperability tools

| Tool | Required input | Contract |
|---|---|---|
| `get_legal_research_capabilities` | none | 回傳 agent-neutral ownership、discovery modes、可驗證材料與限制 |
| `submit_legal_research_plan` | `run_id`, `operation_id`, `plan` | 登錄 immutable untrusted issue／locator proposal；不能產生 evidence |
| `validate_legal_analysis` | `run_id`, `operation_id`, `analysis` | 對 `alr-tw.legal-analysis/v1` 的六種可併用分支做 scope、民法要件／舉證責任、核心 dimensions、server-owned references 與 legal-context 檢查；不授權 final answer |

`research_legal_question.constraints.discovery_mode` 可為
`server_managed`（預設）或 `client_assisted`。後者必須在執行研究前登錄
`alr-tw.research-plan-proposal/v1`；前端 locator 只會成為候選，server 仍負責
official verification、evidence promotion 與 final decision。

`validate_legal_analysis` 只接受 references，不接受 source body、content
hash、`official=true` 或 client trust attestation。整份 analysis 固定為
`untrusted_client_proposal`，並支援 `civil_substantive`、
`civil_procedure`、`criminal_substantive`、`criminal_procedure`、
`administrative` 與 `constitutional_review` 六個可併用分支。行政法分支
再以 `legality`／`remedy` tracks 分流。`complete` 必須涵蓋分支核心 dimensions；
`issue_limited` 固定附帶 scope qualification。每個議題都要有 normative
source，確定的 `met`／`not_met` 結論另須 fact 或 eligible evidence；民法
每個 element 必須有一筆 burden-of-proof record。
v1.0.1 另允許五個 issue-oriented 分支攜帶 issue-level
`burden_of_proof`、`defenses`、branch-specific `procedural_posture` 與
`refusal_constraints`；民法分支沿用 element-level burden／defense schema。
這些仍是 `untrusted_client_proposal`，server 會把其 source、fact、evidence
重新送入既有 trust gate；refusal constraint 不能解除任何 blocker。
公開的 stateless validator 可由部署者傳入 server-owned `server_fact_states`；
內建 managed `ResearchService` 不保存 fact records，capabilities 會回報
`managed_fact_state_store_available=false`，因此 MCP caller 不能用自己提交
的 fact status 取得信任。未接自有 fact provider 時應使用 eligible evidence
IDs。

analysis tool 回傳的 `validated`／`qualified`／`blocked` 都只是
structure and trust decision，不是 final-answer decision，且固定：

- `authorizes_final_answer=false`；
- `semantic_entailment_performed=false`；
- `validation_scope=structural_and_trust_invariants_only`。

法律時點、authority status 與 legal validity 由
`alr-tw.legal-context-result/v1` provider contract 提供。公開套件只內建
explicit-allowlist synthetic fixture provider；live context 未確認時 fail
closed。

## v1.0.1 provider-neutral applicability and source contracts

除 MCP research tools 外，公開套件提供可替換的 provider contracts／facades：

| Contract | Location | Scope |
|---|---|---|
| `ApplicabilityResolver`／`validate_applicability_resolution` | `src/alr_tw/contracts/applicability.py`、`src/alr_tw/verification/applicability.py` | 以獨立 server-owned `server_source_ids` catalog binding 與 metadata 結構化解析特別／普通、上位／下位與新／舊來源；缺少 binding 或無法唯一確認時 fail closed，不執行 semantic entailment |
| `AuthorityLineageContract`／`validate_server_authority_lineage` | `src/alr_tw/contracts/authority_lineage.py`、`src/alr_tw/verification/authority_lineage.py` | 保存法院層級、程序姿態、上訴／審查鏈與 bounded negative-treatment；不產生 semantic opposition 或 consensus 結論 |
| `PublicLawProviderAdapter`／`GenericPublicLawProviderAdapter` | `src/alr_tw/contracts/public_law.py`、`src/alr_tw/providers/sdk.py` | 行政規則、行政解釋、訴願、立法資料及程序／救濟階段的 provider-neutral adapter；server metadata 缺失或不一致時禁止升格 |
| `TlrSemanticRecallProvider.search_administrative_interpretations`／`read_candidate_fulltext` | `src/alr_tw/providers/tlr/provider.py` | TLR 行政函釋 candidate-only 召回與普通裁判有界全文分頁；命中片段、全文總長及截斷狀態不建立 source／evidence，仍需官方 provider 驗證 |

除可選 TLR candidate adapter 外，這些介面由部署者接入自己的 provider；公開
repo 不附行政函釋 corpus、官方 connector、index 或 production 參數。candidate、
server-owned source 與 evidence 的信任層級仍由既有 verification／finalization
gates 決定。

v1.0.1 另公開 `CandidateRecallProvider` 與 `LineageCandidateProvider` runtime
protocols。`ProviderSet.candidate_recall`／`lineage_candidates` 是主要注入點；
`tlr` 欄位只保留 v0.11 constructor compatibility。無論使用哪一個候選 provider，
其 source、excerpt 或 history 仍不得直接成為 claim evidence。

## v1.0.1 provider contracts

`HistoricalLawQuery`／`HistoricalLawResolution`／
`validate_server_historical_law` 提供立法院／其他官方歷史法規 provider 的
bounded port。查詢必須明示 `as_of_date` 與法規識別碼或名稱；resolution 會把
`HISTORICAL_STATUTE` 法條版本與 `LEGISLATIVE_MATERIAL` 立法資料分開保存。只有
server-owned、官方驗證且與 snapshot metadata 綁定的法條版本可作為
applicability resolver 的輸入；立法理由、委員會報告或議事紀錄不得直接當成法條。

`LegislativeHistoryProviderAdapter` 位於
`src/alr_tw/providers/legislative_history.py`，只定義 backend port 與 bounded
adapter，不內建立法院 endpoint、token、資料庫、索引或 production 參數。沒有
metadata issuer、source promoter、完整時點 scope 或法條版本時，結果維持
blocked／qualified，不能宣稱歷史法規已確認。

## v1.0.1 semantic-verifier plugin contract

公開套件提供 `alr-tw.semantic-verifier-request/v1`、
`alr-tw.semantic-verifier-result/v1` 與
`alr-tw.semantic-verifier-validation/v1`。插件只能針對 server-selected
target 回報 `supports`、`contradicts`、`uncertain` 或 `not_evaluated`；不能
建立 source／evidence、改變 source trust、升格 evidence、授權
`ordinary`／`validated` 或產生 final answer。結果一律標示
`advisory_only=true`，並由 `validate_server_semantic_verifier` 以獨立
server-owned target、source、evidence 與 run binding 重新檢查。

`run_server_semantic_verifier` 只提供 optional sidecar 執行邊界；插件例外、
schema 錯誤、foreign／stale reference 或 authority sentinel 偽造一律
blocked，不會被解讀為 `uncertain` 或 scoped absence。核心 runtime 不依賴
任何模型、prompt、embedding 或 semantic provider。

## v1.0.1 provider conformance and optional sidecar boundary

validate_provider_conformance 對 common ProviderResult 執行同一套
provider-neutral gate：server_source_ids、server_evidence_ids 與對應
server-owned object mapping 必須獨立注入；source 必須為新鮮的
official_verified／evidence_eligible，evidence 必須綁定可支援主張的 source。
candidate_only provider 永遠不能攜帶 source／evidence promotion。ERROR 只會
產生 retry blocker，NOT_FOUND 只有在明示 bounded scope 且完整覆蓋時才可作
scoped absence。

ReceiptAwareProviderAdapter 可接受部署者提供的 server receipt issuer，但不會
自行簽發或信任 receipt。只有同一 run 的完整 server-owned receipt set 通過
snapshot consistency，且所有 source／evidence gate 均通過時，才回報
ordinary_eligible；這個欄位仍不取代既有 finalization／answer validation。

`alr-tw verify-provider --input <envelope.json>` 將同一 validator 暴露為唯讀、
caller-supplied 的結構符合性 CLI。輸入最多 4 MiB，可包含 `request`、`result` 與用於
交叉檢查的 source、evidence、receipt arrays；但同一檔案內的 `server_*` 欄位不構成
獨立 server trust。CLI 固定回 `input_trust=caller_supplied_envelope`、
`validation_scope=structural_conformance_only`、`runtime_promotion_authorized=false`，
並清除 ordinary／absence／eligible-ID 授權欄位；原始 validator 的 conforming 結果在
CLI projection 中最高為 `qualified`。`blocked` 回 exit 1，schema／I/O 錯誤回 exit 2，
其餘回 exit 0。此命令不遞迴開啟、信任或推測部署者私有資料庫架構。

SemanticSidecarRegistration 與 DeployerProviderDeclaration 是 optional
boundary contracts。sidecar 只能 shadow／advisory 執行，不能建立 evidence、改變
source trust、授權 finalization 或輸出可呈現答案。部署者 provider 的 corpus、模型、
credentials、private data 與 deployment parameters 均不得 bundled；公開 repo
只提供契約、validator 與 synthetic fixtures。

詳見 [Agent-neutral interoperability contract](INTEROPERABILITY_CONTRACT.md)。

## v1.0.1 MCP tool profiles

MCP tool exposure 與 provider data mode 分開建模，但在沒有明示 override 時使用
安全預設。Session 啟動時只解析一次設定，後續 `tools/list`、`tools/call` 與
`get_legal_research_capabilities` 都使用同一份 catalog 與 profile：

| Profile | 預設使用情境 | 暴露工具 |
|---|---|---|
| `verified` | `official_only`、`hybrid_verified` | server-owned tools |
| `compatibility` | 明示遷移需求 | server-owned + legacy compatibility tools |
| `demo` | `synthetic`、CI、教學 | 全部工具，包括 synthetic fixtures |

部署者可用 `ALR_TW_MCP_TOOL_PROFILE` 明示選擇。未知值會在 session 啟動時
fail closed。工具若不在 active profile，不只從 `tools/list` 隱藏；直接或 client
快取後的 `tools/call` 也會以 `TOOL_NOT_AVAILABLE_IN_PROFILE` 拒絕，且不執行
底層工具。Capabilities 回應的 `active_mcp_tool_profile` 與
`available_mcp_tool_names` 是 machine-readable discovery metadata，不是 evidence
或 trust decision。

## v1.0.1 server-managed tools

| Tool | Required input | Contract |
|---|---|---|
| `research_legal_question` | `query` | 建立 run；optional constraints: `as_of_date`, `research_depth`, `max_judgment_verifications`, `include_counter_authority`, `discovery_mode`, `retention` |
| `execute_legal_research` | `query` | 建立 run，並在同一呼叫中依序執行最多 `max_steps` 個 server-owned obligations；遇 retryable result 或 external-plan gate 即停止，永遠不自動執行 final-answer validation |
| `review_legal_draft` | `run_id`, `answer_text`, `claim_bindings` | 唯讀內部草稿及來源標註；不改變研究狀態或最終答案權限 |
| `complete_legal_research` | `run_id`, `answer_text`, `claim_bindings`, `operation_id` | 接續最多 `max_steps`（1–32）研究步驟後嚴格驗證；修稿須用新操作編號，舊結果不可覆寫 |
| `continue_legal_research` | `run_id`, `operation_id` | 原子執行一個 obligation；相同 operation id 回相同結果 |
| `get_legal_research_state` | `run_id` | 唯讀；無 provider call、無 TTL extension；內含 v2 `research_brief`，分列主列表與關係待核對的已驗證來源定位、義務進度、blocker 與安全下一步，固定 `answer_authorized=false`、`safe_to_present=false` |
| `get_legal_research_finalization` | `run_id` | 回傳 server-owned `research_sufficiency`、Coverage v2、可選 provider snapshot receipts、answer mode、blockers 與 qualifications；這是 pre-draft／`safe_to_draft` 姿態，不授權呈現答案；structured refusal 由答案驗證拒答路徑回傳 |
| `lookup_legal_source` | `text` | 精確來源 lookup；可選 run/operation linkage；`claim_verified=false` |
| `inspect_judgment_lineage` | `run_id`, 六段 `jid`, `operation_id`；可選 `max_related_nodes`（1–20，預設 8） | 對同一 run 已驗證裁判讀取 TLR database-recorded `upper/lower` 歷審 metadata，再由官方 provider 逐節點驗證及分類主文；輸出永遠不以查無上級審證明確定，也不執行前後審見解的語義比較 |
| `lookup_legislative_history` | `law_name` 或 `law_identifier`，以及 `as_of_date`、`bounded_scope`；可選 `bill_no`、`term`、`session`、`max_results` | 僅在 live data mode 對立法院官方資料集執行有界限的 candidate-only locator 查詢；不下載 linked PDF／DOC、不驗證現行法條或正式公布版本；synthetic mode 固定 fail closed |
| `validate_legal_answer` | `run_id`, `answer_text`, `operation_id` | 只用 server-owned evidence；核心主張應提供 optional `claim_bindings`；回 `validated`, `qualified`, `blocked` |
| `purge_research_storage` | `scope`, `confirm` | `scope=run` 需 `run_id`；同步清除 managed records |

`execute_legal_research` 的 `operation_prefix` 只用於同一 run 內的步驟紀錄命名；它不是 request idempotency key。Composite call timeout 後重送可能建立新 run，client 不得把此前綴當成 replay 保證。

`constraints.retention` 接受 `1s..7d` 或 `ephemeral`；
`max_judgment_verifications` 必須是 1–5。Query 開頭的 `/quick`、`/standard`、
`/deep` 或 `快速模式：`、`標準模式：`、`深度模式：`會選擇並從實際研究 query
移除；若與 `constraints.research_depth` 衝突，request fail closed。
`include_counter_authority=true` 與 `research_depth=quick`（含 `/quick`／
`快速模式：`）不相容，同樣 fail closed；quick 預設為 false。
`request_id`／`client_id` 是 correlation metadata，不是 authority 或 idempotency key；
逐步工具仍只有 `operation_id` 控制會改變狀態的重播。

裁判型 quick query 保留 judgment recall 與 exact official verification，但預設不排入
counter-authority，且除非明示「某法第某條」，不排入 law research。這是 breadth
budget，不是 verification bypass。`hybrid_verified` quick 先用 TLR／相容 provider
召回，無候選或候選 provider 失敗才退回司法院關鍵詞搜尋；類案結果固定保留
`QUICK_JUDGMENT_RECALL_BOUNDED` qualification。`execute_legal_research` 到達 `ready_for_draft`
時回傳 `alr-tw.research-evidence-bundle/v1`。預設總量最多十二個
evidence-eligible sources，其中裁判最多五件，法規／憲法材料優先保留；每來源最多
八個 passage 級 spans，並固定 `answer_authorized=false`。

`FinalizationContract.allowed_evidence_ids` 是最多 512 筆的相容預覽，不再代表完整
allowlist。完整可引用 passage 集合由 `evidence_authorization.authorized_count` 與
`evidence_ids_digest` 綁定；答案驗證只讀取 `claim_bindings` 實際使用的 evidence ID，
並逐筆回查同一 run 的 server store。大型裁判全文即使切成超過 512 個 spans，也不得
因序列化上限造成 `get_legal_research_state` 或 `validate_legal_answer` exception。

`lookup_legal_source` 支援法規名稱＋條號、憲法裁判字號、完整 JID，以及含法院／年度／字別／號次的正式裁判字號。正式字號不唯一時回明確 ambiguity error，不猜測。
`server_managed` 的 law obligation 會先從 query 解析明示的「法規名＋條號」並執行
exact lookup；`client_assisted` 仍以精確 locator 為首選。法規關鍵字搜尋結果本身不會
自動升格為 evidence。

沒有明示法條時，法規探索最多執行六個搜尋面向，每面向最多接收五個條文定位，
去重後輪流選取總計最多八個定位精確查證。可選的
`search_with_context(query, ranking_query=..., limit=...)` 將檢索詞與原問題排序語境分開；
舊提供者仍使用 `search`。錯誤、部分結果、來源不符或研究預算耗盡會停止探索；
上述法規限額不改變 `max_judgment_verifications` 的 1–5 件裁判限制。

`research_brief` v2 兩組來源各最多 64 筆。`verified_source_count` 是主列表總數，
`pending_relevance_source_count` 是待核對組總數；各組另有 `omitted_*_source_count`。
全部來源查證通過的總數應讀 `source_verification_passed_count`，不能沿用 v1 的計數語義。
兩組的 `relevance_confirmed` 與 `claim_support_authorized` 均為 false。

`inspect_judgment_lineage` 只接受該 run 內仍新鮮且已驗證的 root judgment。
TLR 的 `case_history` 不會建立 source 或 evidence；關聯節點須經官方 provider
identity match 後才可持久化。confirmed reversal 需要 TLR 上級審廢棄標記與
官方主文 `vacated_remanded`／`vacated_reversed` 同時成立。所有結果固定
`coverage_status=partial`、`establishes_finality=false`、
`semantic_opinion_comparison_performed=false`。

所有 tool 使用 `alr-tw.mcp_tool_result/v1` envelope。輸入採 `additionalProperties=false`；未知欄位與不支援的 MCP protocol version 都必須拒絕。MCP 保留欄位只相容 `params._meta` 與 direct `arguments._meta`，正規化後不進入業務參數、persistence 或 telemetry。

All MCP tool results are wrapped in:

```json
{
  "ok": true,
  "schema_version": "alr-tw.mcp_tool_result/v1",
  "data": {},
  "error": null
}
```

## v1.0.1 answer validation

`claim_bindings` 是 optional array；每筆包含 `claim_id`、`claim_text`、
`claim_type`、`importance`、至少一個同 run 的 `evidence_ids`，以及 v1.0.1
可選的 `issue_ids` 與 `citation_occurrences`。允許的 `claim_type` 是
`law_rule`、`court_view`、`disposition`、`fact`、`procedure`、`limitation`。

`citation_occurrences` 可提供 `evidence_id`、citation text 及 answer
start／end offsets。Server 會核對文字 occurrence、bound evidence、source
citation／identifier，並要求 citation 與 claim 位於同一 bounded clause。
這是 additive strict mode；未提供時維持 legacy caller 相容。

Server 會核對 evidence 存在、官方 trust status、expiry、claim-support eligibility 與 section role。核心法律 claim 沒有 span-level binding 時回 `CLAIM_CITATION_BINDING_REQUIRED`，不得以 run-wide 最高重疊通過。只傳 `answer_text` 的舊 caller 會取得 `binding_mode=legacy_unbound`。

若 run 已登錄外部研究計畫，所有 `requires_conclusion=true` 的 core issue
都必須出現在至少一筆 binding 的 `issue_ids`。這只證明明示覆蓋，不代表
semantic entailment。

答案驗證輸出為 additive `alr-tw.answer-validation/v4`，並揭露：

- `verification_method=deterministic_grounding_v2`；
- `semantic_entailment_performed=false`；
- `privacy`（local answer-output policy，不使用 outbound 180 字門檻）；
- `coverage_summary`；
- `binding_mode`。

`get_legal_research_finalization` 的結果是 server-owned
`alr-tw.finalization/v1`。`ready_for_draft` 只表示 workflow completion；
finalization 會依 sufficiency、Coverage v2、required evidence、counter
authority scope、snapshot consistency 與 privacy 結果計算答案姿態。`ordinary`
必須是 sufficient 且具完整必要證據；`conditional` 必須帶不可省略的
qualification；`refusal_only` 只允許答案驗證拒答路徑回 structured refusal，不回草稿。synthetic
fixture 不能支撐法律答案，counter `not_found_in_scope` 不能證明全球不存在
反面見解或實務一致。

v1.0.1 內建 `ResearchService` 會為同一 run 中通過官方／可信快取閘門的精確
source／evidence 集合簽發並持久化 provider-neutral snapshot receipt；finalization
從 server-owned store 讀取並重算 binding，不接受 caller 自我認證。receipt 完整、
未過期且其餘閘門均通過時才可回 `ordinary`；缺失最高為 `conditional`，跨 run、
過期或材料不一致則 fail closed。

## Tools

| Tool | Purpose | Final citation effect |
|---|---|---|
| `agentic_legal_research` | Synthetic agentic RAG loop returning `alr-tw.agentic_trace/v1` | Reports final citations |
| `run_agentic_demo` | Deterministic ALR-TW scenario trace | Reports final action |
| `begin_agentic_run` | Begin recording an externally driven tool run | Opens a server-side run state |
| `finalize_agentic_run` | Assemble and gate a recorded externally driven tool run | Computes final action |
| `get_claim_grounding_policy` | Returns the current claim-grounding contract | No direct citation effect |
| `extract_answer_claims` | Split an answer into deterministic public claim units | No direct citation effect |
| `check_claim_support` | Check answer claims against evidence segments and return semantic grounding summary | No direct citation effect |
| `build_validation_report` | Markdown validation report | No direct citation effect |
| `get_trust_model` | Source tiers and trust policy | No direct citation effect |
| `legal_search` | Synthetic search demo | Candidate retrieval only |
| `validate_citation` | Validate citation tier and use | Determines final eligibility |
| `exact_law_lookup` | Synthetic exact law lookup | Demo only |
| `exact_judgment_lookup` | Synthetic exact judgment lookup | Demo only |
| `exact_constitutional_lookup` | Synthetic exact constitutional lookup | Demo only |

Invalid JSON-RPC params use protocol errors. Tool outputs use stable schema
versions and fixed error codes when an ALR-TW trust decision fails.

## Trace Output

`agentic_legal_research` and `run_agentic_demo` return the canonical public trace
schema: `alr-tw.agentic_trace/v1`.

Public example tool calls are deterministic harness records. Their
`execution_mode` is `harness_recorded`; they are not live external tool logs.

## Externally Driven Run Recording

The legacy externally-driven flow uses Design A: session-recorded run state. `McpSession` already owns the
stdio request lifecycle, so the server can keep one open run per session without
invasive changes. This design records and gates externally driven tool runs
because the server observes the actual MCP `tools/call` requests before it
assembles the trace. Design B was not used because a submitted transcript would
prove less about tool invocation.

Flow:

1. `begin_agentic_run` accepts only `query` and returns `run_id`.
2. While the run is open, the server records successful calls to
   `legal_search`, `validate_citation`, `exact_law_lookup`,
   `exact_judgment_lookup`, `exact_constitutional_lookup`,
   `extract_answer_claims`, and `check_claim_support`.
3. Recorded calls become `ToolCallTrace` entries with `execution_mode:
   "actual_tool"`.
4. `finalize_agentic_run` accepts only `run_id` and `answer`, assembles
   evidence from recorded `validate_citation` outputs, computes coverage from
   server-observed validation inputs, reuses the deterministic trust-gate path,
   and returns `alr-tw.agentic_trace/v1` with `trace_kind:
   "externally_driven"`.

An externally driven run reaches `answer` only if the client recorded a
`check_claim_support` step whose result is safe; a run with a final citation
but no claim-support step routes to `human_review_required` because claim
grounding is not optional for a presentable answer.

This repository still ships no LLM and no agent implementation. The external
MCP client supplies the agent role; ALR-TW records and gates externally driven
tool runs.

## Non-Bypass Rules

The following fields are always computed server-side:

- `final_action`
- `trust_gate.safe_to_present`
- `citation_use`
- `identifier_resolution`

If a client supplies any of these fields in tool arguments where the schema does
not allow them, the server returns JSON-RPC `-32602` for unexpected or invalid
arguments.

Client-supplied `answer` text is retained in the trace only when the trust gate
passes with `final_action == "answer"` and `safe_to_present == true`. Otherwise
the trace contains `answer: null`.

Source tier semantics are unchanged. `synthetic` remains demo-only,
`external_semantic_recall` remains candidate-only, and `verified_cache` keeps
the existing opt-in identifier-backed rules. Identifier resolution is recomputed by
the server-side synthetic resolver when the opt-in is enabled.

## Citation Validation Metadata

`validate_citation` accepts:

- `citation_id`
- `source_tier`
- optional `official_url`
- optional `official_identifier`
- optional `official_hash`
- optional `verified_at`
- optional `source_label`
- optional `legal_material_type` (`judgment`, `law`, or `constitutional`)

`verified_cache` becomes final-eligible when it has an official URL, an
official content hash, and a verification time. Otherwise it fails closed.

Identifier-backed verified cache is a separate, opt-in capability
(`ALR_TW_IDENTIFIER_BACKED_VERIFIED_CACHE`, default off). When enabled, an
`official_identifier` may substitute for the official URL only for
judgment-type records, and only after the server-side resolver maps the
identifier to a locally stored official original record and the recomputed
content hash matches `official_hash`. The resolution status is computed by the
server; callers cannot declare it, and a bare identifier with a fabricated
hash is rejected with `IDENTIFIER_UNRESOLVED` or `IDENTIFIER_HASH_MISMATCH`.
The public server carries only a synthetic demo resolver.

That server-side rule is scoped to the MCP surface. At the Python library level,
`identifier_resolution` is part of the adapter/verifier trust boundary and must
only be set by the deployer's resolver layer, such as
`resolve_identifier_citation`; setting it by hand is vouching for the record.

`citation_eligibility` still describes source-tier eligibility only.
`check_claim_support` provides explicit claim-grounding status with
`supported` / `partially_supported` / `overstated` / `unsupported` / `contradicted`
and can be used by clients to decide whether human review is needed.

## 命令列與顧問

命令列新增 `review-draft`、`complete-research`、`import-pack`、`advise-draft`。顧問命令設定只能由受信任操作者提供，不接受 MCP 呼叫端指定可執行程式；顧問結果不會進入來源升格或最終答案核准路徑。

## 0.14 起草投影

`get_legal_research_capabilities.workflow_guidance.drafting` 提供完整規則，
`execute_legal_research` 到起草階段及 `review_legal_draft` 同步提供；研究狀態只附規則參照。
`review_legal_draft.citation_preparation` 提供唯讀位置提案，詳見 [1.0 功能與限制](V1_RELEASE.md)。
所有指引與位置提案維持 `answer_authorized=false`，原輸入不會靜默修正。

## 來源核對與字面相關性

研究摘要 v2 的 verified_sources 只列來源查證通過且具標題／案由主題線索或明確指定的材料；
pending_relevance_sources 保留僅正文命中或未知關係的已核對來源。兩組都不表示法律相關性已確認。
source_verification_passed_count 是兩組總數，個別計數及省略數各自計算；source_tier 顯示來源層級。
relevance_status 的 lexical_match 僅表示有限字面線索匹配；unconfirmed 不代表已證明無關。
relevance_score 為排序序位，不是機率。relevance_confirmed 與 claim_support_authorized 均為 false；
主張支持與正式答案仍需同次研究的嚴格驗證。新增欄位不能作為提高來源信任的輸入。
