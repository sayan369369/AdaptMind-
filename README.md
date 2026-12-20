# AdaptMind

AdaptMind is a research app for structured clinical interviews. Choose a screening module, answer questions as a fictional participant, and review the resulting screening report. A React frontend and FastAPI backend share the interview workflow with LangGraph and the research tools. Each agent can use its own compatible cloud model.

**Start in mock mode.** You can try the full web interface without an API key, GPU, local language model, or Redis account. Mock answers are simulated. Use only fictional data, and have a qualified clinician review screening results.

[Run locally](#quick-start-from-github) · [Restart an existing install](#start-the-app-again) · [Publish to GitHub](#publish-to-github)

## Quick start from GitHub

You need internet access for the initial downloads. Once installed, the mock interview runs locally. If you already have the project set up, skip to [starting it again](#start-the-app-again).

### 1. Get the tools

- Install [Python 3.11](https://www.python.org/downloads/). On Windows, enable **Add Python to PATH** in the installer.
- Install [Node.js](https://nodejs.org/en/download) with npm. Use Node.js 22.12+ in the 22.x series or Node.js 24 LTS.
- Install [Git](https://git-scm.com/downloads) if you plan to clone the repository. You can also use the ZIP option below.

Open a new PowerShell window on Windows or a terminal on macOS/Linux after installation.

### 2. Get the project

On **this GitHub repository's page**, click **Code** and copy the **HTTPS** URL. Replace `REPOSITORY_URL` in the first command with the URL you copied. The last argument creates a local folder named `AdaptMind` regardless of the repository name.

```sh
git clone REPOSITORY_URL AdaptMind
cd AdaptMind
```

**Without Git:** Choose **Code → Download ZIP**, extract the archive, and open a terminal inside the extracted folder that contains `README.md`, `.env.example`, `backend`, and `frontend`. Skip the two commands above.

### 3. Install and start the web app

Use **only the instructions for your operating system**. Run each line in order and stop if a command fails. The commands use the virtual environment directly, so you can leave it deactivated.

#### Windows PowerShell

Check that Python reports 3.11.x and Node.js matches the version above.

```powershell
python --version
node --version
npm.cmd --version
```

If Windows points to a different Python version, try `py -3.11 --version`. If that works, use `py -3.11 -m venv .venv` for the first line below.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
.\.venv\Scripts\python.exe scripts\setup_local.py
cd frontend
npm.cmd ci
npm.cmd run build
cd ..
.\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

#### macOS and Linux

```bash
python3.11 --version
node --version
npm --version
```

```bash
python3.11 -m venv .venv
.venv/bin/python -m pip install -r backend/requirements.txt
.venv/bin/python scripts/setup_local.py
(cd frontend && npm ci && npm run build)
.venv/bin/python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

### 4. Sign in and try a mock interview

1. Wait for `Uvicorn running on http://127.0.0.1:8000`. Leave the terminal open. This one server provides both the website and the API.
2. Open [http://127.0.0.1:8000](http://127.0.0.1:8000) in a browser on the same machine.
3. In your editor, open the **`.env`** file in the project folder. Copy the value after `APP_PASSWORD=` without any surrounding quotes and paste it into the sign-in form. The setup script creates this file from `.env.example` and generates a unique password and encryption key on your machine.
4. Confirm that the header says **Offline mock mode**. You can skip **Model Configuration** for this demo.
5. In **Setup**, select **A - Major Depressive Episode** and click **Start / Reset Interview**. For a short fictional example, choose **No**, review the evaluator decision and click **Next Question**. Repeat for the second question. You should see a **Screening report** after these two answers.

**Keep your settings private.** Everyone who downloads the project generates their own login. Never share or commit `.env`, `.private/`, API keys, or interview records. The repository includes the blank settings template `.env.example`.

### Start the app again

Use **Ctrl+C** in the server terminal to stop the app. The default in-memory interview sessions are lost when the server stops. Your saved configuration stays on the machine.

Next time, open a terminal in the project folder and run just the server command.

**Windows PowerShell**

```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

**macOS and Linux**

```bash
.venv/bin/python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

Return to [http://127.0.0.1:8000](http://127.0.0.1:8000) and use the same local password.

If your existing environment is named `venv` on macOS or Linux, run the command below from the project folder. The direct path also works when your shell reports `zsh: command not found: python`.

```bash
venv/bin/python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

### Common setup problems

| What happened | What to check |
| --- | --- |
| Python, Git, or npm is missing | Reopen the terminal after installing the tools. On Windows, use `npm.cmd` in PowerShell. |
| A command cannot find `backend`, `scripts`, or `frontend` | Run it from the project folder containing this README. If `scripts/setup_local.py` is missing, check that you downloaded the AdaptMind version of the project. |
| The browser shows a 404 at `/` | Stop the server, run the frontend install and build commands in step 3, and restart from the project folder. Confirm that `frontend/dist/index.html` exists. |
| The site won't open or port 8000 is busy | Check the server terminal. If the port is occupied, use `--port 8001` and open `http://127.0.0.1:8001`. |
| Login fails | Use the password from your local `.env`. If it is missing, rerun the setup script and restart. The script preserves existing values. |

## Publish to GitHub

From the project folder, run `git status --short --branch` and `git remote -v`. This checkout already has Git history and an `origin`. If `origin` is the repository you intend to update and you have write access, commit your changes and run `git push origin main`.

To publish a separate copy under your own account, create an empty repository such as `ADLCS` on GitHub. Leave GitHub's README, license and ignore-file options unchecked because the project already has those files. Review the tracked data, prompts and historical research outputs for redistribution permissions and private records before publishing, especially before making the repository public. Keep the existing license and research attribution. [GitHub's guide to uploading an existing repository](https://docs.github.com/en/migrations/importing-source-code/using-the-command-line-to-import-source-code/adding-locally-hosted-code-to-github)

For the README and ignore-file changes, run the following from the project folder. Replace `YOUR-USERNAME` with your GitHub username.

```bash
git add README.md .gitignore
git diff --cached --stat
git commit -m "Document local setup and GitHub publishing"
git remote add personal https://github.com/YOUR-USERNAME/ADLCS.git
git push personal main
```

The `personal` remote keeps the existing `origin` available. GitHub displays this README on the repository page. The app runs locally using the quick start above.

## Optional live models

The mock demo needs no further setup. For cloud inference, use **your own provider account**. Live requests send data to the configured service and may incur charges. Use synthetic examples only.

1. While still in mock mode, open **Model Configuration → Shared defaults**. Choose your provider's protocol, enter its API key, versioned HTTPS base URL and exact model ID, then select **Save configuration**. Leave agent overrides empty to inherit these settings. The app appends the operation path, so omit suffixes such as `/chat/completions`.
2. Stop the server with **Ctrl+C**. Install the small CPU-based spaCy pipeline used for privacy redaction. Live inference requires it. Mock mode can use regex redaction alone.

   **Windows PowerShell**

   ```powershell
   .\.venv\Scripts\python.exe -m spacy download en_core_web_sm
   ```

   **macOS and Linux**

   ```bash
   .venv/bin/python -m spacy download en_core_web_sm
   ```

3. In your local `.env`, change `MOCK_LLM=true` to `MOCK_LLM=false`. [Restart the app](#start-the-app-again) and confirm **Live provider mode**.
4. In **Model Configuration**, select each agent you plan to use, including the **Red Flag Detector**. Authorize the synthetic request and click **Save and test connectivity**. Resolve any errors before starting a new fictional interview. A failed safety check halts screening for human review.

To return to mock mode, set `MOCK_LLM=true` and restart. See [Configure agents](#configure-agents) for individual overrides and structured output settings.

## Development and research setup

The quick start installs the web app dependencies. For Streamlit, research scripts, or the Python test suite, also install the full requirements from the project folder.

**Windows PowerShell**

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

**macOS and Linux**

```bash
.venv/bin/python -m pip install -r requirements.txt
```

Optional Redis dependencies are in `requirements-optional.txt`. The web app starts in dark mode. You can switch between **Light** and **Dark** on the sign-in screen or in the app header.

For frontend development, run `npm.cmd run dev` in `frontend` (use `npm` on Unix). Vite proxies API, authentication, model configuration, modules and sessions to port 8000. Use `http://localhost:5173` with the default `FRONTEND_ORIGIN`. Do not mix `localhost` and `127.0.0.1` across cross-origin deployments.

### Streamlit and the CLI

```powershell
.venv\Scripts\python -m streamlit run streamlit_app.py --server.address=127.0.0.1
.venv\Scripts\python run_interview.py --patient_agent true
```

The CLI prompts for a module. The Streamlit UI retains its interview flow and reads the same configuration. Its configuration link opens the React application. Model changes saved in React apply to later calls in all entry points without editing Python or restarting. Changing environment variables requires restarting the running processes.

## Configure agents

Open **Model Configuration** in the React sidebar. Select Shared defaults or Questioner, Evaluator, Navigator, Diagnoser, Patient simulator, or Red flag detector. The available settings include the following.

- API protocol/provider adapter, API key, complete HTTPS API base URL including its version path, and exact model ID.
- Temperature, maximum tokens, timeout per HTTP request, retry count, structured-output mode, and maximum-token parameter.
- Anthropic API-version header when using that adapter.

A custom OpenAI-compatible provider is configured by its base URL. Temperature and token limits are omitted from compatible requests when unset, which accommodates models that reject those parameters. Anthropic requires a maximum-token value. No endpoint, model ID, or key is guessed. The existing Navigator remains deterministic except for its existing BMI inference helper, which uses the Navigator configuration. The deterministic module branches, module H checks, and rule-based research scoring engine remain in place.

Use **Save configuration**, **Save and fetch models**, or **Save and test connectivity**. Discovery is optional. Enter a model ID manually if the service does not provide a compatible models endpoint. The connectivity test exercises text output or the agent's actual structured schema using synthetic input. Passing it does not establish clinical accuracy. The page never receives saved API keys back from the backend. It only shows whether a key is configured.

### Environment variables and inheritance

`.env.example` contains empty `API_KEY`, `BASE_URL`, `MODEL`, `PROVIDER`, `TEMPERATURE`, `MAX_TOKENS`, `TIMEOUT`, `MAX_RETRIES`, `STRUCTURED_OUTPUT`, `TOKEN_PARAMETER`, and `API_VERSION` fields for each prefix.

| Prefix | Role |
| --- | --- |
| `DEFAULT_` | Shared defaults |
| `QUESTIONER_` | Question presentation, clarification and explanations |
| `EVALUATOR_` | Response classification and research judge |
| `NAVIGATOR_` | Existing BMI inference helper only |
| `DIAGNOSER_` | Screening synthesis and single-agent research baseline |
| `PATIENT_` | Patient simulator and synthetic profile generation |
| `SAFETY_` | Red-flag detection |

The factory resolves each field in the following order, with later entries taking priority.

1. Built-in operational defaults
2. Nonempty `DEFAULT_*` environment values
3. Saved shared defaults
4. Nonempty agent environment values
5. Saved agent overrides

Empty agent values inherit. Zero temperature is preserved. The same rules allow one shared key or separate keys for individual agents. **A shared key follows the effective URL. Check the endpoint before enabling live mode and supply a separate key for each unrelated service.**

Blank password input on save preserves the saved key. **Clear the saved key override and inherit** removes that override. It does not delete an environment variable. Clear ordinary saved fields to restore inheritance. Public configuration responses show effective settings and saved overrides, never keys.

Operational defaults include `MOCK_LLM=true`, protocol `openai_compatible`, structured output `prompt_json`, 60-second timeout, two retries, unset temperature/token limit, and empty model/key/base URL. These defaults do not choose an LLM. To leave a parameter omitted for one agent, avoid setting it in Shared defaults and configure it on agents that need it.

### Provider compatibility

The provider field accepts `openai` and `openai-compatible` as aliases for `openai_compatible`. The settings page displays the canonical protocol name. Your base URL, model ID and key stay unchanged.

| Adapter | Protocol | Structured modes |
| --- | --- | --- |
| `openai_compatible` | `POST {base_url}/chat/completions`, `GET {base_url}/models`. Bearer authentication | `prompt_json`, `json_object`, `json_schema` |
| `anthropic` | `POST {base_url}/messages`, paginated `GET {base_url}/models`. `x-api-key` and configurable version header | `prompt_json`, `tools` |

`prompt_json` requests the Pydantic schema in the prompt and validates returned JSON locally. `json_object` additionally requests native JSON mode. `json_schema` sends a strict schema. `tools` forces the Anthropic structured-output tool. All modes reject malformed or schema-invalid responses. Unsupported parameters, missing endpoints, authentication failures, refusals, truncation and incompatible output are reported explicitly. **No model, provider, schema mode, or inference parameter is silently substituted.**

An API advertised as "compatible" can still lack a required field or feature. This implementation supports text Chat Completions and Anthropic Messages. It does not implement every vendor's proprietary protocol, Azure deployment authentication, AWS signing, multimodal inference, Responses-only endpoints, or arbitrary tool execution. Implement and register another adapter in `backend/llm/adapters.py` for such protocols. See the protocol references for [Chat Completions](https://platform.openai.com/docs/api-reference/chat/create) and [Anthropic Messages](https://platform.claude.com/docs/en/api/messages/create).

## Offline and authorized live testing

Keep `MOCK_LLM=true` during development. Mock mode blocks cloud inference, model discovery and cloud voice requests even when keys are configured. Only an explicit `false` enables live mode. Mock fixtures cover all core agents, including the BMI helper. They cannot assess clinical accuracy or reproduce patient personas. Unknown research-specific output schemas fail explicitly if no mock fixture exists.

```powershell
.venv\Scripts\python -m pytest -q
cd frontend
npm.cmd run lint
npm.cmd run build
```

The tests block external network connections. HTTP adapter tests use synthetic in-process transports, including retry, timeout, malformed-output and authentication cases. API tests cover model configuration, authentication, all module paths with synthetic answers, clarification, safety stops and exports. Original rule-engine tests and the original synthetic privacy evaluation are retained. The privacy evaluation writes its generated CSV to a temporary test directory rather than overwriting the archived artifact.

### Authorizing live testing

1. Enter your chosen credentials, model IDs and endpoint settings. Keep mock mode enabled while saving.
2. When you authorize live testing, set `MOCK_LLM=false` in `.env` and restart the backend (and any CLI/Streamlit process).
3. On Model Configuration, explicitly authorize provider requests, then test each configured agent. If a model is incompatible, change its settings yourself. The framework will not select a replacement.
4. Start a synthetic interview or run the simulator. Check the safety-halt path and review the screening report with a clinician before considering any real use.
5. Restore `MOCK_LLM=true` and restart when finished.

The checkbox authorizes discovery/connectivity operations. Live interview calls are governed by `MOCK_LLM`. Enabling live mode can incur provider charges. No live model testing is part of the default test suite.

### Authenticated backend routes

Sign in with `POST /auth/login` and a JSON object containing `password`. Retain the HttpOnly session cookie. Use JSON requests and a trusted origin for writes.

| Method and path | Purpose |
| --- | --- |
| `GET /model-config` | View effective settings and override fields for all agents. |
| `PUT /model-config/{agent}` | Save a partial object using lowercase field names from the environment template without the prefix. Send JSON null to clear a stored override. |
| `POST /model-config/{agent}/models` | List model IDs where supported. |
| `POST /model-config/{agent}/test` | Test the configured text or structured response. |
| `GET /model-config/usage/events` | Read recent execution metadata. |
| `GET /sessions/{thread_id}/report` | Retrieve the screening report and review flags. |

Use the lowercase prefix without the trailing underscore as `{agent}`, including `default` for shared settings. Discovery and testing take `{}` in mock mode. Live calls to these two endpoints require `{"authorize_live": true}` in the body.

## Reliability, privacy and persistence

### Troubleshooting HTTP 404 during an interview

Open the settings for the agent named in the error. **Active configuration** shows each field's source, including inherited environment variables and encrypted overrides. Changing the default base URL leaves existing model and token-parameter overrides in place. When moving providers, check the effective key source, exact ID, protocol, API root, token parameter and output mode together. A provider-specific suffix is part of the ID. To restore inheritance, clear the saved field and save, then clear the matching agent environment variable if needed and restart. Preserve required records before restarting an in-memory server.

Use the versioned API root only. The adapter appends the operation path once. The backend rejects base URLs ending in an operation such as `/chat/completions`, `/messages` or `/models`. An unsupported catalog route can return 404 even when inference is available. A catalog listing alone does not establish access or schema compatibility.

Backend warnings and authenticated `/model-config/usage/events` identify the agent, protocol, host, model, sanitized endpoint, upstream HTTP status and recognized error codes for failed HTTP requests. Unknown body text and nonstandard URL paths are withheld. An upstream 404 is reported through the app's HTTP 502 response with `providerStatus=404`. A failed safety check still stops screening for review.

The Questioner, Red flag detector and Evaluator have separate settings. A successful first question does not verify the Evaluator. If the Evaluator reports HTTP 404, open **Model Configuration** and select **Evaluator**. Verify the base URL and authorize **Save and fetch models**. Compare the entire effective ID, including any suffix, with the returned catalog. Availability and permissions can differ by key. A similar ID may have different pricing.

After selecting an available ID yourself, use **Save and test connectivity**. Check other agents flagged in the catalog before relying on them. Use **Back to interview** to keep your draft and submit again. The server rechecks safety on the new submission. Refreshing the page or starting a new session discards the draft.

### When a safety check stops screening

Treat `humanReviewRequired` as the stop condition. A completed positive detection has `classification=red_flag`. A failed safety or privacy check has `classification=human_review` and unknown risk. In this case `redFlag=false` means no positive decision was produced. It does **not** establish safety. Both paths block advancement and diagnosis until human review. This prototype has no automatic resume.

If a new interface still shows only the old generic “Safety evaluation failed” message, check when the backend was started. Refreshing the browser can load a new frontend while Python continues running the previous code. Preserve any required review records first. Restarting Uvicorn clears in-memory sessions. After changing backend code or `.env`, press Ctrl+C in its terminal and rerun the Uvicorn command above. Sign in again and check the **effective** settings for **Red flag detector**. A saved per-agent override takes priority over `.env`.

To investigate a failed check, open **Model Configuration**, choose **Red flag detector** and use **Save and test connectivity** with authorization. The probe runs the same policy and schema on a synthetic example. It never replays a patient answer. Inference events include a sanitized error category when available. For HTTP 413, check request size and account token limits. For HTTP 429, check provider rate limits. A long safety prompt can consume much of the per-minute allowance. Do not bypass the safety check or shorten the clinical policy to make a request fit.

`SAFETY_MAX_TOKENS` controls the output allowance for the detector. Lowering it can help if a provider counts reserved output toward a request limit. It cannot reduce input size or increase account quotas. A truncated response still stops screening. A successful probe only verifies that request. Keep the original session under review and use a fresh synthetic session for further testing.

If the app reports blocked outbound access or Windows socket error 10013, run the startup command in a network-enabled PowerShell terminal. Check that the backend can reach the configured HTTPS host. A browser can reach the local app even when the backend cannot contact providers. Increasing the timeout will not resolve a permission failure. After restarting, sign in again and retry discovery or a synthetic connectivity check.

Transient transport failures and HTTP 429/500/502/503/504/529 responses receive bounded retries with backoff and `Retry-After` handling. Long requested delays are returned as retry-later errors. Other errors are not retried. The timeout is per attempt. Total time can include retries and backoff. Provider error bodies are never returned to the UI. Pydantic validates structured output. The selected model is never replaced on failure.

Inference events contain agent, configured provider/model, mode, duration, status and provider-reported input/output token counts. Missing usage remains unknown rather than an invented estimate. Mock usage is zero. `GET /model-config/usage/events` exposes the most recent 1,000 events to authenticated administrators. The `interview.inference` logger emits the same metadata without prompts, answers or keys. Event history is in-memory and resets on restart. Configure a logging handler if durable metadata is required. CLI/research tools still print interview output to their terminal. Use synthetic data there too.

The existing regex and spaCy redactor is applied before outgoing model requests, including safety calls and history. It is not a guarantee of anonymization. Human answers persisted by the web backend are redacted. Automated safety failure, missing privacy processing, or a positive red flag halts routine screening and blocks subsequent answers/advances. The graph terminates without diagnosis. The session remains flagged. A human must review it. There is no automatic resume or "safe" fallback. Safety also runs during simulation, so historic runs that skipped it may differ.

Configuration is encrypted with Fernet into `.private/models.enc`. `CONFIG_ENCRYPTION_KEY` must remain outside that file, normally in ignored `.env` or a deployment secret store. Back up the key securely. Losing it makes saved settings unreadable. This protects the configuration file at rest. An attacker with access to both `.env` and the encrypted file can decrypt it. Restrict OS permissions on both. Never put keys in frontend `VITE_*` variables, URLs, Git, screenshots or reports.

The application uses one administrator password and short-lived HttpOnly SameSite cookies, with a basic login-rate limit and origin checks for writes. It supports a single administrator. Default session storage is local process memory with TTL. Restart loses sessions. Run one worker. Optional Redis retains the original session format and requires `SESSION_STORE=redis`, `UPSTASH_REDIS_REST_URL`, `UPSTASH_REDIS_REST_TOKEN`, and `requirements-optional.txt`. Model keys are never stored with interview sessions. Multiworker auth, concurrent edits/session operations, durable audit storage, and production identity/authorization require additional deployment work.

For remote deployment use HTTPS, set `COOKIE_SECURE=true`, an exact `FRONTEND_ORIGIN`, and a strong `APP_PASSWORD`. Do not expose this research prototype directly to patients. The Docker build installs `backend/requirements.txt` and the NER pipeline. Provide `.private` plus encryption/auth environment secrets at runtime. The Docker build does not embed `.env`.

## Research tools and optional audio

Original evaluation, statistical plotting, rule-based baselines, patient simulation and notebooks remain in the repository. Agent calls in those tools use the factory. New prediction filenames are model-neutral (`predictions.csv`, `predictions_single_llm.csv`). Readers can recognize an unambiguous historical model-labelled artifact. They refuse ambiguity instead of choosing silently. Keep separate output directories and configuration records for each experiment. Historical CSVs, figures and reported results are not results of this modified framework. Manual diagnosis evaluations need a configured live model for meaningful accuracy. Mock fixtures are software tests only.

Run research modules from the repository root with module syntax.

```powershell
.venv\Scripts\python -m tests.run_single_llm_baseline --module A
.venv\Scripts\python -m tests.run_three_system_benchmark --help
.venv\Scripts\python run_patient_agent_bootstrap.py --help
```

The manual evaluator dataset is absent from this checkout. Supply a synthetic CSV with `question`, `answer` and `label` columns to `python eval_judge.py --input PATH`. Mock baseline and patient exports go to `reports/mock/`. The three-system benchmark needs existing prediction files and writes aggregate results. In mock mode pass `--skip-single-sim` to analyze archived predictions. Use a separate working copy to avoid overwriting prior analyses. The red-flag dataset generator requires an authorized live patient model.

The dataset clusterer uses its existing CPU TF-IDF method and performs no embedding-model downloads. Notebook code has provider-specific model construction removed. Old saved model-call outputs are cleared. Historical experimental notebooks are retained as exploratory artifacts and are not the production workflow.

### Optional speech features

You can always type an answer. The web app checks playback and dictation independently. With no configured cloud service, the app can use an [installed local English voice](https://developer.mozilla.org/en-US/docs/Web/API/SpeechSynthesisVoice/localService) and [on-device English dictation](https://developer.mozilla.org/en-US/docs/Web/API/SpeechRecognition/available_static) when the browser reports support. Dictation requires an existing US English language pack. The app never installs language packs or requests remote browser recognition. Use localhost or HTTPS and allow the microphone only for synthetic recordings. Review the transcript before submitting.

Cloud speech is optional and uses separate credentials from the interview agents. The backend calls the [ElevenLabs playback](https://elevenlabs.io/docs/api-reference/text-to-speech/convert) and [transcription](https://elevenlabs.io/docs/api-reference/speech-to-text/convert) APIs through HTTPX. No speech SDK is required.

| Feature | Required environment settings |
| --- | --- |
| Cloud playback | `ELEVENLABS_API_KEY`, `ELEVENLABS_VOICE_ID`, `VOICE_TTS_MODEL` |
| Cloud transcription | `ELEVENLABS_API_KEY`, `VOICE_STT_MODEL` |
| Separate CLI audio transcription | `AUDIO_API_KEY`, `AUDIO_BASE_URL`, `AUDIO_MODEL` |

After editing the environment, restart the backend and refresh the page. Mock mode disables all cloud voice requests. In live mode, controls labelled ElevenLabs send text or raw microphone audio to the service when activated. Audio reaches the provider before text redaction. Use synthetic data only. Provider charges may apply.

Authenticated `GET /api/voice/status` checks local settings without contacting the provider. Use `POST /api/voice/tts` with a JSON text field and `POST /api/voice/transcribe` with a multipart WebM file. The web app no longer puts interview text in a URL. Older access logs may still contain previously requested text.

## Architecture and remaining limits

`questioner -> patient/input -> evaluator -> clarification or navigator -> questioner or diagnoser -> END` remains the original graph. Safety adds a terminal halt route. FastAPI and Streamlit continue their existing stepwise use of the same node functions and InterviewState. They do not replace the graph or clinical modules. Prompts and JSON clinical definitions are retained. The original heuristic that assigns "yes" after three consecutive unclear classifications is retained for research compatibility. It needs clinical review and is not evidence of a positive symptom.

Mock tests verify software behavior only. Provider model lists do not prove schema support. Model compatibility must be probed. Redaction can miss identifiers. Screening synthesis remains model-dependent in quality. The original clinical criteria/skip rules are not prospectively validated. Module O remains excluded from the default UI as in the original app. No real credentials, live interviews, or GPU/local LLMs are required for offline verification. See [repository audit](docs/provider_independence_audit.md) for the migration inventory and [verification results](docs/verification.md) for the checks performed.

## Publication and research use

Kamaleddin et al. (2026), *A multi-agent large language model framework for structured clinical interviewing and psychiatric screening: a proof-of-concept*, **Translational Psychiatry**, 16, 589. [Published article](https://doi.org/10.1038/s41398-026-04335-5).

The published evaluation is a technical proof of concept, primarily using simulated interviews. Screening concordance does not establish clinical diagnostic validity, patient benefit, or readiness for autonomous triage or crisis-risk decisions. Use fictional inputs for demonstrations. Any future clinical use requires qualified human oversight and prospective validation. Automated redaction can miss identifiers, and text, audio, and session records may reach external model, voice, and storage services. Do not enter identifiable patient information into this prototype.

When citing results, cite the article above. When reusing code, also record the repository URL and exact Git commit. [Research website](https://kamaleddinlab.github.io/) · [Mohammad Amin Kamaleddin's ORCID](https://orcid.org/0000-0002-1856-503X).
