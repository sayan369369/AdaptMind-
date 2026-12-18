# Provider independence audit

This inventory describes the original checkout. The identifiers in the middle column document historical dependencies only. The executable configuration has no model ID, provider URL or provider key selected.

| Original integration | Previous identifiers | Current path |
| --- | --- | --- |
| Questioner, simulated patient and safety classifier | `gpt-4o-mini` | Independent questioner, patient and safety settings |
| Evaluator, BMI helper and older diagnosis getter | `gpt-5-mini` | Evaluator, navigator and diagnoser settings |
| Diagnostic criteria groups and manual diagnosis tests | `gpt-4.1-mini` | Diagnoser with local schema validation |
| Simulation runners, response judges, single-model baseline, profile generator and conversation classifier | `gpt-4o-mini` | Patient, evaluator or diagnoser according to role |
| Red-flag dataset generation | `gpt-4o` | Patient settings, live generation only |
| Exploratory interview notebooks | `gpt-4o-mini`, `gpt-4.1-mini` | Shared factory in place of provider constructors and interactive key prompts |
| CLI transcription | `gpt-4o-mini-transcribe` | Separately configured compatible audio endpoint |
| Optional ElevenLabs speech | `eleven_flash_v2_5`, `scribe_v1` | Explicit voice, TTS and STT settings over HTTPX, with on-device browser options |
| Sentence clustering | `all-MiniLM-L6-v2` plus an obsolete comment naming `GPT-3.5-turbo` | Existing CPU TF-IDF path. Clusters can differ from prior neural embeddings. |
| Aggregation, bootstrap inputs and benchmark paths | Filenames containing `gpt-4o-mini` | Model-neutral names and unambiguous historical file lookup |

## Credentials and storage

The original CLI, server, Streamlit UI, simulation scripts and notebooks depended on OpenAI-specific constructors or `OPENAI_API_KEY`. The application accepted a session API key, cached clients and stored the session key in the session payload. The exploratory notebooks prompted for a key and displayed part of it. Those paths were removed. Review and expire any historical session data before a deployment upgrade. No migration reads old keys into the new configuration.

The original Upstash REST URL and token and ElevenLabs credentials are optional. App authentication uses `APP_PASSWORD`. Encrypted overrides use a separate `CONFIG_ENCRYPTION_KEY`. The [environment template](../.env.example) contains empty credential fields. The source scan found no recognizable literal OpenAI secret in the reviewed tracked source. This was a pattern and code review of the checkout, not a guarantee about historical commits or external credentials.

Only a trusted operator should administer the application. Shared keys are inherited independently of the endpoint. Changing a URL can send a saved or inherited key to a different destination. Check every effective URL and override the key when crossing providers. Do not expose the settings interface to untrusted users.

## Execution and evaluation

The active call path is `backend/llm/config.py` for resolution, `factory.py` for LangChain invocation, privacy filtering, validation and usage events, and `adapters.py` for HTTP transport. FastAPI protects configuration, sessions and reports with the same authenticated cookie. The React configuration page writes overrides to the backend. Streamlit, CLI, notebooks and evaluation programs resolve the same settings.

LangGraph still uses InterviewState, existing question definitions and prompts, clarification and explanation loops, module-specific navigation and per-group synthesis. Safety runs before direct classification. A failure or positive result ends routine screening without generating a diagnosis. The standalone safety experiment now unpacks the detector's boolean result and excludes missing decisions from negative labels.

The clinical JSON modules, deterministic scoring engine and archived metrics remain in place. The mock simulator exercises program flow only. Mock patient and single-agent baseline runs write under `reports/mock/`. The multi-system script requires explicit reuse of existing single-agent predictions in offline mode. Reproducing published results requires the corresponding inputs, inference settings and experiment design. Run analysis in a separate working copy if existing aggregate outputs need to be preserved.
