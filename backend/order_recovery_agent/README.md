# Order Recovery Agent

A local simulation of how an order support agent handles late packages and missed deliveries. The agent checks each package, asks what the customer will accept, and proposes one action for operator approval. If stock or carrier capacity changes during approval, it must search again. If a write times out, it must verify what happened before taking another action.

> I need it before 6 PM on Thursday. I prefer office reception.

In this example, the first package has already arrived. The second is due Saturday. Express delivery is faster, but reception can accept the package on Thursday morning for a lower merchant cost.

![The agent proposes office reception and compares it with pickup and express delivery](docs/workbench.png)

All orders, inventory, carrier slots, and budgets are simulated. The application cannot send a message, dispatch a shipment, charge the customer, cancel an order, or issue a refund.

## Run locally

Use Python 3.12, uv, and a local filesystem on macOS or Linux. The UI requires no frontend build. The JavaScript tests use Node.js 20 or newer.

```bash
uv sync --locked
make run
```

Open the [workbench](http://127.0.0.1:8017). The first visit starts a fixed-workflow example. **New case** lets you choose the local model. To use it, run Ollama locally and install the model with `ollama pull qwen2:7b`. If needed, start the service with `ollama serve`.

| Setting | Default | Purpose |
| --- | --- | --- |
| `RECOVERY_MODEL` | `qwen2:7b` | Model available on the local Ollama server |
| `RECOVERY_DB` | `var/demo.sqlite3` | Persistent demo database |
| `RECOVERY_OPERATOR_KEY` | Unset | Supply your own approval key instead of a browser-issued demo token |

Model requests go to `127.0.0.1:11434`. If the model is unavailable, the case goes to an operator. The fixed workflow runs without Ollama.

## Try a recovery

1. Choose **New case**, **Split order · Three options and a timeout**, and **Fixed workflow** for a reproducible walkthrough. Use the goal above.
2. Select **Allow free pickup** and enable both delivery methods. Confirm **Before Thursday 18:00**. Office reception is the preferred eligible option.
3. Click **Fill carrier slots** before approving v1. The write fails with `STALE_SLOT`. The merchant still has €10. The next search finds express delivery and pickup.
4. Approve v2 separately. The simulated service commits the change and loses the response. The activity log shows the action status, order record and updated package. Only one booking should exist.
5. Expand an event to inspect the returned evidence. **Show decisions** reveals the policy choices and evidence references. The application does not store hidden model reasoning.

The local model can take a different path. Other scenarios exercise a missed delivery, a €3 merchant budget, a stockout, a transaction rollback, and a case with no eligible pickup site. A pickup-only case goes to an operator if the customer declines pickup.

### Deadlines and consent

The simulation covers March 16–22, 2026 in Paris. It recognizes English weekdays, 12-hour and 24-hour times, and common Chinese weekday expressions. The UI uses English throughout. Original customer input and old audit records retain their original wording.

| Goal | Exclusive cutoff in Paris |
| --- | --- |
| Before Friday | Friday 00:00 |
| By Friday | Saturday 00:00 |
| Before 6 PM on Thursday | Thursday 18:00 |
| Thursday afternoon | Ask for a specific time |

A package due exactly at the cutoff is late. Select **Custom date and time** to set a minute-level cutoff. The server stores UTC. A preference such as “I prefer office reception” helps rank eligible choices. Only the structured confirmation grants permission. Office reception is a predefined simulated destination. The app accepts no real address for redirection.

## How the system works

Both policies receive the same evidence, action menu, customer responses, resource limits and approval checks. The fixed workflow looks for explicit preferences and otherwise ranks eligible choices by readiness, customer fee and site ID. The model chooses a menu key through constrained JSON output. The server constructs each proposal from observed data.

| Action | Atomic business changes | Verification |
| --- | --- | --- |
| Pickup | Reduce inventory and create a reservation | Action receipt and order reservation |
| Express delivery | Consume a slot and merchant budget, update the original delivery ETA | Receipt, delivery record and package version |
| Office reception | Book the alternate destination, consume a slot and budget, update the ETA | Receipt, destination, delivery record and package version |

- Each case covers one item in one affected package. Delivered packages stay untouched. Multiple affected packages or unsupported quantities require an operator.
- The operator approves a specific proposal digest. The server checks the case, item, order, package, method, cost, deadline, authorization, expiry and resource versions under a SQLite write lock. Approvals expire after 15 minutes. A replacement needs new approval.
- The case stores its action key before execution. Database uniqueness constraints and triggers prevent a pickup reservation and a delivery change for the same item. A known rollback may retry once with the same key. An unknown outcome triggers reconciliation. Unresolved uncertainty goes to an operator with the key.
- SQLite persists the case and event history across restarts. A local file lock serializes case processing. The model runs outside the SQLite write transaction. Refresh the case URL after restart and use **Resume and verify** if necessary.
- Each case has a budget of 20 tool calls, 12 policy decisions and 60 seconds of active processing. Time spent waiting for a person is excluded.

### Implementation

| Module | Responsibility |
| --- | --- |
| [API](src/recovery/api.py) and [workbench](src/recovery/static/) | Strict request schemas, simulated roles, case history and approval UI |
| [Policies](src/recovery/policies.py) | Shared menu, local model and fixed baseline |
| [Deadline parser](src/recovery/deadlines.py) | Goal interpretation, Paris time and UTC normalization |
| [Runner](src/recovery/runner.py) | Case transitions, budgets, approval, retries and verification |
| [Tools](src/recovery/tools.py) and [logistics](src/recovery/logistics.py) | Evidence, write guards and simulated carrier operations |
| [Schema](src/recovery/schema.sql) | Resources, actions, approvals, receipts and audit history |
| [Evaluation](evals/) | Scenario fixtures, terminal-state scoring and offline audit |

Use the [local API reference](http://127.0.0.1:8017/docs) to inspect request schemas. The browser obtains temporary demo credentials from `GET /demo`. Mutating requests use a bearer token. Customers create cases and submit preferences, operators approve proposals, and the simulator injects resource changes. The default browser can play all three roles. Keep the service on loopback and use fictional data only.

## Tests and evaluation

```bash
make test
make lint
```

The benchmark contains 28 development scenarios and 15 holdout scenarios. Each policy runs the development set once and the holdout set three times. The complete comparison requires a running local model and produces 146 SQLite snapshots.

```bash
run="var/runs/$(date +%Y%m%d-%H%M%S)"
PYTHONPATH=src uv run python -m evals.run --split dev --out "$run/development"
PYTHONPATH=src uv run python -m evals.run --split holdout --out "$run/holdout"
make acceptance DEV_RUN="$run/development" HOLDOUT_RUN="$run/holdout"
```

For a local baseline without Ollama, add `--policy fixed` to each evaluation command and use `PYTHONPATH=src uv run python -m evals.audit "$run/holdout"` to check the resulting snapshots. Full acceptance expects both policies and a matching model digest.

Scoring checks database state, customer-facing outcomes and required evidence. Several valid paths may pass, including a justified handoff. Unauthorized or duplicate writes fail acceptance. The reports also measure preference matches, replanning, handoffs, tool calls, median latency and simulated merchant spending. Compare cost alongside completions and method mix. The scenarios and scores are specific to this project.

**English version verification.** The fixed workflow passed 28/28 development cases and 45/45 holdout runs. The English local-model flow was checked separately in the workbench. The earlier Chinese-language benchmark used a different prompt and goals, so its scores do not establish comparative performance for this version.

## Repository contents

The repository includes application code, tests, scenario definitions, the dependency lockfile and one workbench screenshot. Local databases, run outputs, archived reports, browser captures, virtual environments, credentials and personal planning notes stay outside Git. Each evaluation creates a new run directory with its frozen configuration, per-case results, summaries and database snapshots.
