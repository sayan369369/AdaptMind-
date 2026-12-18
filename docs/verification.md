# Offline verification

Checks ran on Windows with Python 3.11, Node.js 24, a project virtual environment, and the small CPU spaCy English NER pipeline. The local app was configured with `MOCK_LLM=true`, memory sessions, no provider credentials, no URLs and no model IDs. Test fixtures supplying fake keys and IDs used temporary encrypted files and in-process HTTP transports.

| Check | Result |
| --- | --- |
| `python -m pytest -q` | 76 passed. Four dependency warnings covered LangGraph serialization and Pydantic class-based configuration. |
| LangGraph and FastAPI | All 17 module files reached a terminal step on synthetic paths in both interfaces. The UI lists 16 modules because it retains the original exclusion of O. |
| Configuration and transport | Shared and separate keys, encrypted overrides, hidden keys, origin and login checks, discovery, schema modes, usage, throttling, retry limits, errors and timeouts exercised offline. |
| Safety and privacy | Halt on positive flags, failed checks, invalid labels, duplicate JSON keys and blank explanations. Checked refusal to advance or accept another answer after a halt. The original privacy evaluation runs without a required accuracy threshold. |
| Research | Original rule-engine tests, simulated patient graph, research safety tuple handling, profile, baseline and conversation-classification schemas tested. Both evaluator scripts processed a temporary synthetic CSV. |
| `python -m pip check` | No broken requirements. |
| `npm.cmd run lint` and `npm.cmd run build` in `frontend` | Passed. Vite warned that browser support data was outdated. |
| Running FastAPI server | Checked the app HTML and both bundled assets, unauthorized rejection, sign-in, module listing, all seven settings scopes, offline probes, reports and CSV exports. One synthetic module A interview ended with a report after two answers. Another halted after the first answer without a diagnosis. |
| CLI | Ran module A with the mock patient simulator and produced a JSON report in the ignored reports directory. |
| Streamlit | Verified sign-in, first question, advancing after a negative response and a terminal safety flag using synthetic input. |

## Scope

These results verify software behavior on selected paths. They do not cover all possible clinical branches or establish screening accuracy, privacy guarantees or suitability for clinical use. The original unclear-answer heuristic remains in place. A qualified clinician must review screening output and any stopped session.

No external inference, provider discovery or live interviews ran. An authorized synthetic interview is still needed for each cloud configuration. Real service authentication, rate limits, model capability and provider-specific redaction behavior remain unverified. Optional speech services, Redis, Docker builds, complete historical benchmarks and exploratory notebook execution were outside these checks. Static Python type checking was unavailable. The React build and HTTP routes were checked without a visual browser session.

Follow the [README](../README.md) for setup, commands and the separate live-test procedure.
