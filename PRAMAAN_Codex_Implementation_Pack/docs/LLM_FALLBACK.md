# Multi-provider LLM fallback
## Routing policy (proposed, configurable)
Text extraction and short worker guidance: Groq -> Gemini -> OpenAI. Image understanding: Gemini -> OpenAI -> Groq ONLY when configured model supports image input plus needed structured output. For PDFs use PyMuPDF/OCR first; send minimal relevant text, or permitted page image using vision route. Sarvam STT/TTS is separate; LLM fallback is not speech fallback. If STT fails allow repeat or typed notes; if TTS fails show text. OpenAI API is separate from ChatGPT subscription/billing. No fixed model IDs assumed; validate current models and capability support before enabling.
```mermaid
flowchart TD
 A[Typed request + capability + schema] --> B[Filter consent, capabilities, configured keys, budgets, health]
 B --> C[Attempt first eligible provider]
 C --> D{Valid response?}
 D -->|Yes| E[Return candidates to deterministic validation]
 D -->|Transient failure / invalid schema| F{Budget and next provider?}
 F -->|Yes| C
 F -->|No| G[Recoverable failure; preserve evidence]
 D -->|Safety refusal or invalid request| H[Stop; clarify or escalate]
```
## Adapter interface
`Provider.extract(request: ExtractionRequest, schema: type[BaseModel]) -> ExtractionResult` and `Provider.generate_guidance(request) -> GuidanceResult`. Request contains request ID, task/session ID, permitted modality, minimal content, schema version, deadline and data-sharing classification. Result contains candidates, source refs, provider/model, usage, latency, status. Router validates Pydantic schema and evidence refs, bounds strings/values, checks no unknown fields; semantic truth remains domain engine responsibility. Use LangChain provider wrappers where supported, otherwise native SDK adapter behind same interface. Disable hidden SDK retries or count them in global budget. Never silently downgrade image input to text-only without OCR evidence and explicit indication.
## Failure handling
| Condition | Behavior |
|---|---|
| Timeout, connection error, 429, 5xx | Bounded retry if deadline allows; honor Retry-After within deadline, else next eligible provider |
| 401/403 credentials or model access | Mark provider misconfigured/unavailable; alert admin; skip to eligible alternate only if policy permits |
| Unsupported modality/model | Skip before call or mark capability mismatch; do not retry same invalid request |
| Invalid schema | One repair/retry if budget allows, then next eligible provider; no guessed fields |
| Invalid client input, policy refusal, unauthorized action | Stop; do not bypass refusal through another provider |
| All eligible providers fail | Return provider_unavailable, keep raw evidence and session, show retry/manual evidence entry or escalation |

Default limits: max 3 provider calls per logical request (including retries); text total deadline 12s, vision 25s as provisional hard caps, tune against latency metrics; ordinary voice p95 target 5s not a guarantee. Per-task token/cost limits configurable; paid fallback disabled until opted in. Circuit breaker after 3 transient failures in rolling 60s, cool down 60s, one half-open probe; concurrency-safe, local for single instance MVP. Separate provider health from user-facing service status. Track attempts, model, latency, token usage and estimated cost (unknown if unavailable), never secret or raw content. Deduplicate persistence by logical request ID; no repeat side effects on retries. Only send evidence to providers authorized by data policy/consent. Never use fallback to bypass safety refusals.
## Configuration (example names, no credentials)
```dotenv
GROQ_API_KEY=
GROQ_TEXT_MODEL=
GROQ_VISION_MODEL=
GOOGLE_API_KEY=
GEMINI_TEXT_MODEL=
GEMINI_VISION_MODEL=
OPENAI_API_KEY=
OPENAI_TEXT_MODEL=
OPENAI_VISION_MODEL=
LLM_TEXT_ORDER=groq,gemini,openai
LLM_VISION_ORDER=gemini,openai,groq
LLM_MAX_CALLS=3
LLM_TEXT_DEADLINE_SECONDS=12
LLM_VISION_DEADLINE_SECONDS=25
ENABLE_PAID_LLM=false
AI_MODE=mock
SARVAM_API_KEY=
```
## Tests
Use fake adapters: Groq 429 -> Gemini success; Groq timeout -> Gemini schema error -> OpenAI success (3 calls, no extra retry); all fail; vision skips text-only provider; refusal stops; expired deadline stops; circuit opens and recovers; malformed citations rejected; no duplicate observation on retry; missing consent blocks provider; cost cap blocks paid fallback. Optional live smoke test after explicit approval, report actual models and usage. Provider docs: https://console.groq.com/docs/models ; https://console.groq.com/docs/structured-outputs ; https://console.groq.com/docs/vision ; https://ai.google.dev/gemini-api/docs ; https://platform.openai.com/docs/ ; https://platform.openai.com/pricing/ .
