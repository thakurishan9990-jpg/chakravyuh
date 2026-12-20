# Chakravyuh

**Cross-bank mule network detection. HACKDAY 2.0, problem FIN06.**

A *chakravyuh* is a spiral battle formation: easy to enter, nearly impossible
to leave. Mule networks do the same to stolen money. Chakravyuh follows it
across banks and explains every account it flags.

> **All data is synthetic.** Accounts, banks, transfers and labels come from our
> own generator. The live feed is a **replay** of stored transfers with shifted
> timestamps, not real-time traffic. See [What is simulated](#what-is-simulated).

## The problem

Fraud proceeds rarely stay in the account that receives them. They pass through
a chain of mule accounts, often at different banks, and leave as cash within
hours. Each bank sees only its own hop, and one hop looks like an ordinary
transfer. The pattern shows only when the hops are joined up.

Simple rules also catch the wrong people. A busy merchant receives money from
hundreds of strangers, and a payroll account empties itself in a morning. Both
are legitimate.

## Our approach

1. **Measure behaviour** for each account: how fast money leaves, how much
   stays, and who it comes from and goes to.
2. **Trace the money** from hop to hop across banks to find chains.
3. **Score** each account 0-100 from weighted rules and an anomaly model.
4. **Explain** every verdict with reason codes, the measured value and the
   points it added.
5. **Leave the decision to a person.** The system flags accounts for review. It
   does not block payments.

### Signals and reason codes

| Reason code | Fires when | Weight |
|---|---|---|
| `RAPID_PASSTHROUGH` | 80% of a typical payment in has left within 6 hours, repeatedly | 0.30 |
| `CHAIN_DEPTH_<n>` | The account relays money in a traced chain of 3+ hops, more than once | 0.25 |
| `LOW_BALANCE_RETENTION` | Under 30% of incoming money is still there after 24 hours, repeatedly | 0.20 |
| `CROSS_BANK_CHAIN_DEPTH_<n>` | That chain crosses a bank boundary | 0.15 |
| `FAN_IN_FAN_OUT_SPIKE` | 3+ senders in and 2+ receivers out on one day, with the money passing through | 0.10 |

Supporting codes such as `PASSTHROUGH_RATIO`, `SAME_DAY_TURNOVER` and
`IMPOSSIBLE_TRAVEL` add smaller evidence. Ponzi payout signals from the first
version of this project are still reported, but cannot drive a mule verdict.

"Repeatedly" matters. It separates a mule from a one-off payroll run, and from a
fraud victim who paid into a chain once.

### Score and verdict

```
risk score = 60% weighted rules + 40% Isolation Forest anomaly score
```

| Verdict | Rule |
|---|---|
| **CONFIRMED** | Score of 70 or more, and at least 3 independent signals |
| **REVIEW** | Score of 30-69, or the evidence is thin or conflicting |
| **CLEAR** | Score below 30, or no mule signal fired |

The anomaly model cannot flag an account by itself. Every alert traces back to a
stated rule.

## Results

Measured against the generator's planted labels, which the detector never sees.

| Dataset | Flagged as | Precision | Recall | False positive rate |
|---|---|---|---|---|
| Demo dataset (seed 42, 360 accounts, 36 mules) | CONFIRMED | 100% | 97.2% | 0.0% |
| | CONFIRMED or REVIEW | 90.0% | 100% | 1.2% |
| 20 other generated datasets, pooled | CONFIRMED | 99.9% | 94.9% | 0.02% |
| | CONFIRMED or REVIEW | 91.7% | 100% | 1.1% |

- Across the 20 other datasets, all 120 planted chains were detected and none of
  the 240 merchant and payroll hubs was confirmed as a mule. The lowest recall
  on a single dataset was 85.7%.
- Rule thresholds were set on seed 42, so the second group is the fairer test.
- **These are not real-world accuracy figures.** The same generator made every
  dataset, and the detector was designed for the patterns it plants.

The Performance page opens at a score threshold of 80, where recall is 86.1%.
The table above uses verdicts.

Reproduce: `PYTHONPATH=. venv/bin/python tests/evaluate_seeds.py`

## Architecture

```
generator/        synthetic accounts, banks, hubs and planted mule chains
    |
mock_api/db.py    SQLite: transactions, analyst feedback
    |
detection/        features.py      signals and hop-by-hop tracing
    |             detector.py      rules, anomaly model, verdicts, reason codes
    |             evaluation.py    precision, recall, FPR
    |             investigator.py  case notes (Gemini, or a built-in template)
    |             streaming.py     detection-latency replay
    |             graph.py         account network
    |
mock_api/         app.py           FastAPI, detector endpoints
    |             frontend_api.py  /api/* in the dashboard's format
    |
dashboard/        React + Vite console
```

The case-note agent only writes explanations. It never sets or changes a score.

| Dashboard section | Endpoint |
|---|---|
| Landing case study | `GET /api/case-study` |
| Overview | `GET /api/summary`, `GET /api/alerts` |
| Live feed | `GET /api/feed` |
| Network | `GET /api/graph` |
| Accounts | `GET /api/accounts/{id}` |
| Investigator | `POST /api/investigate` |
| Review lab | `GET /api/false-positives`, `POST /api/feedback` |
| Performance | `GET /api/metrics` |
| Crypto bridge | `GET /api/crypto/flows` |

Interactive API docs are at `/docs` on the running API.

## Run it

Needs Python 3 and Node.js 22.12 or 24.

```bash
./start.sh
```

The dashboard opens at http://localhost:5173 and the API at
http://localhost:8000. If a port is taken, use
`API_PORT=8001 WEB_PORT=3000 ./start.sh`. The API accepts browser requests from
ports 5173 and 3000.

<details>
<summary>Manual setup</summary>

```bash
# Terminal 1: API
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt
PYTHONPATH=. uvicorn mock_api.app:app --port 8000

# Once, if the database is empty (this replaces any stored transactions)
curl -X POST "http://localhost:8000/simulate?mode=mule"

# Terminal 2: dashboard
cd dashboard
cp .env.example .env
npm ci
npm run dev
```

</details>

Optional: set `GEMINI_API_KEY` for AI-written case notes. Without it, a
rule-based template writes them and the report says so.

### Checks

```bash
CHAKRAVYUH_DB=$(mktemp) PYTHONPATH=. venv/bin/python tests/check_fin06.py
PYTHONPATH=. venv/bin/python tests/check_api.py
(cd dashboard && npm test)
```

## What is simulated

- **Transactions, accounts and banks.** The five bank names are fictional.
  Ticket sizes are calibrated to published NPCI and RBI figures, as described in
  [CALIBRATION.md](CALIBRATION.md).
- **Timestamps.** Stored dates are shifted by whole days so the dataset looks
  recent. Gaps between transfers are unchanged.
- **The live feed.** It replays stored transfers, starting at the busiest
  stretch, and stamps each with the time it appears. Flags use verdicts from the
  full dataset, so the feed shows what is flagged, not how early. For detection
  latency, see [tests/streaming_results.md](tests/streaming_results.md).
- **Crypto bridge.** The dataset has no wallets. Each detected chain's cash-out
  is shown as one off-ramp wallet; the address is simulated, while the amounts,
  dates and risk come from the stored transfers.
- **Demo data badge.** Any panel without a backend answer shows sample data with
  a blue "Demo data" badge, and the top bar names the section.

## Limitations

- Joining hops across banks assumes the banks share transaction data or a common
  operator does the analysis. This project does not solve that data sharing.
- Real mules adapt. Holding money for days or moving small amounts would weaken
  the signals above.
- The API has no login. Anyone who can reach it can replace the dataset, so it
  is suitable for demos only.

## Deployment (Vercel + Supabase)

Both halves run on Vercel as two projects from this one repo, and the data
lives in Supabase Postgres. Pushing to `main` redeploys both.

- Dashboard: https://chakravyuh-virid.vercel.app (Vercel project `chakravyuh`,
  Root Directory `dashboard`)
- API: https://chakravyuh-api.vercel.app (Vercel project `chakravyuh-api`,
  Root Directory `./`, region fra1 next to the Supabase project in
  eu-central-1). `/health` reports `"database": "postgres"` when the database
  is linked.

**API**
- Entrypoint: `main.py` re-exports the FastAPI app from `mock_api/app.py`.
  `vercel.json` sets `maxDuration` to 60s; `.python-version` pins 3.12.
- Database: linked through the Supabase <-> Vercel integration, which sets
  `POSTGRES_URL`. A manual `DATABASE_URL` (Supabase's Transaction pooler
  string, port 6543) works too. Tables are created and upgraded on start.
- Optional: `GEMINI_API_KEY` for AI-written case notes.
- To load data: `curl -X POST "https://chakravyuh-api.vercel.app/simulate?mode=mule"`
  (replaces stored transactions; feedback is kept).

**Dashboard**
- Vercel environment variable `VITE_API_URL=https://chakravyuh-api.vercel.app`
  on the `chakravyuh` project. `.env*` files are git-ignored in `dashboard/`.

**Local dev is unchanged**: without `DATABASE_URL`, `mock_api/db.py` uses
`data/transactions.db` (SQLite), so `./start.sh` works as before.
