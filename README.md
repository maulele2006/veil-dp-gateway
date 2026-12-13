# Veil: a differentially private SQL gateway

Analysts need statistics from sensitive data. Exact answers leak individuals. Veil sits between the analyst and the database, accepts a small SQL dialect, and returns **noisy answers with a mathematical privacy guarantee**, while enforcing a per-analyst **privacy budget** that cannot be overspent, even under 50 concurrent requests.

Built from scratch in Python (lexer, parser, query analyzer, noise generator, budget ledger, API server). No privacy library is used.

![Attack results](docs/attacks.png)

## Why exact answers and "obvious" defences fail

I planted one person in a synthetic patient dataset (age 41, zip 560, rare diagnosis) and wrote three attacks that try to learn whether they are in the data. Numbers are the attacker's accuracy (50% = coin flip):

| Attack | Exact answers | Hide counts < 5 | Naive noise | **Veil (total ε = 1)** |
|---|---|---|---|---|
| Direct probe | 100% | 50% | 71% | **64%** |
| Differencing | 100% | **100%** | 63% | **54%** |
| Averaging 200 repeats | 100% | 50% | **100%** | **56%** |

- **Hiding small counts** stops the direct probe but not *differencing*: two harmless-looking big counts, subtracted, isolate one person.
- **Naive noise** looks safe for one query but falls to *averaging*: repeat the query and the noise cancels.
- **Veil** stays under its proven limit. With total ε = 1, no attacker can beat e^ε / (1 + e^ε) = 73% accuracy. Measured numbers are a few points above the true value because the simulated attacker picks its best cutoff on the same samples.

## How it works

```
SQL text
  -> lexer -> parser (strict grammar, hand-written)       reject anything unexpected
  -> analyzer: rules + sensitivity                        reject unsafe columns/operators
  -> cache lookup (analyst, normalized query, epsilon)    repeat questions are free, same answer
  -> ledger: reserve epsilon (atomic, hash-chained log)   refuse if budget is gone
  -> rewriter + executor (read-only DB, values clamped)   true numbers, never returned directly
  -> noise (discrete Laplace, OS randomness)              scaled to sensitivity / epsilon
  -> post-processing (clamp counts >= 0, AVG = sum/count) free, no privacy cost
  -> response   (if anything fails after reserving: refund)
```

**Privacy rules implemented**

| Piece | Rule |
|---|---|
| Contribution bounding | each person keeps at most k = 2 rows (applied when data is loaded) |
| COUNT | sensitivity = k |
| SUM | clamp each value to [lo, hi]; sensitivity = k · max(abs(lo), abs(hi)) |
| AVG | released as noisy SUM / noisy COUNT; ε is split between the two |
| GROUP BY | allowed only on columns with a public list of values; every group is returned, even empty ones |
| Several numbers in one query | ε is divided between them (sequential composition) |
| Noise | discrete Laplace (difference of two geometric variables), drawn with `secrets`, so counts stay whole numbers |
| Repeats | identical queries return the stored answer for free, so noise cannot be averaged away |

**Supported SQL (frozen grammar)**

```
SELECT select_list FROM patients [WHERE cond (AND cond)*] [GROUP BY col]
aggregate := COUNT(*) | SUM(col) | AVG(col)
cond      := col op literal      op: = != < <= > >=     literal: integer | 'string'
```

## Private machine learning

A Naive Bayes classifier that predicts a patient's cost band is trained **using only Veil's noisy counts**. The trainer receives a function `ask(sql, epsilon)` and never sees the database. The model is built from privatized numbers, so it inherits the budget it spent (13 count queries).

![Privacy versus accuracy](docs/ml_tradeoff.png)

- On the full dataset (176k rows) privacy is almost free: 66.1% accuracy at ε ≥ 0.5, the same as the non-private model (always guessing the most common class gives 62.6%).
- Accuracy only drops at very small ε (58.3% at ε = 0.01).
- On small datasets it costs a lot: at ε = 1 the model scores 52.3% on 1,000 rows, which is *worse than guessing*. Noise of a fixed size overwhelms small counts.

## API

| Endpoint | Purpose |
|---|---|
| `POST /analysts` | create an analyst with a total ε budget (needs `X-Admin-Key`) |
| `POST /query` | `{"sql": "...", "epsilon": 0.5}` with header `X-Analyst-Id` |
| `GET /budget` | remaining ε for the analyst |
| `GET /audit/verify` | checks the hash-chained audit log was not altered |
| `GET /health` | liveness check |

Errors: 400 bad or disallowed SQL, 401 missing analyst header, 403 bad admin key, 404 unknown analyst, 409 duplicate analyst, 422 invalid epsilon, 429 budget exhausted.

```
curl -s -X POST localhost:8000/query -H "X-Analyst-Id: shreya" -H "Content-Type: application/json" \
  -d '{"sql":"SELECT COUNT(*) FROM patients WHERE age > 40","epsilon":0.5}'
# {"epsilon_charged":0.5,"rows":[{"group":null,"values":{"count":86983}}],"cached":false}
```

## Testing (136 tests)

- **Brute-force sensitivity oracle:** for 8 query shapes, remove each person from a small dataset one at a time and check no answer changes by more than the computed sensitivity.
- **Statistical noise tests:** mean, variance against the exact formula, P(noise = 0), and the neighbour-ratio test (output probabilities differ by at most e^ε).
- **Concurrency:** 50 threads hit the ledger and the HTTP API at once; exactly the affordable number succeed, the rest get 429, the audit chain still verifies.
- **Fuzzing:** Hypothesis feeds random text and shuffled tokens to the parser; only clean errors are allowed.
- **Security behaviour:** injection attempts are rejected without spending budget, failed queries are refunded, tampering with the audit log is detected, the database itself refuses overspending (CHECK constraint).
- **Attacks and ML** are tests too, so the headline numbers above cannot silently regress.

## Run it

Tested on Python 3.14 (Linux / WSL).

```
git clone https://github.com/maulele2006/veil-dp-gateway.git
cd veil-dp-gateway
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python -m data.gen_data            # builds the synthetic patient database
pytest -q                          # 136 tests
python -m attacks.run_attacks      # reproduces the attack table
python -m experiments.ml_curve     # reproduces the ML sweeps
python -m experiments.make_plots   # redraws the charts in docs/
VEIL_ADMIN_KEY=change-me uvicorn veil.api:create_app --factory --port 8000
```

## Project layout

```
veil/lexer.py, parser.py, ast_nodes.py   SQL front end
veil/catalog.py                          columns, roles, ranges, public value lists
veil/analyzer.py                         validation and sensitivity
veil/rewriter.py, executor.py            clamped queries on a read-only database
veil/noise.py                            discrete Laplace noise
veil/ledger.py, cache.py                 privacy budget, audit chain, query cache
veil/pipeline.py, api.py                 end-to-end flow and FastAPI server
veil/private_nb.py                       Naive Bayes trained through Veil
data/gen_data.py                         synthetic patients with one planted target
attacks/, experiments/, docs/            attack harness, ML sweeps, charts
tests/                                   136 tests
```

## Limitations (honest list)

- **Synthetic data.** Results come from generated patients, not real records.
- **Identity is just an analyst ID.** There are no per-analyst API keys. Creating analysts needs an admin key, but anyone who knows an ID can spend that analyst's budget.
- **Basic composition only.** Budgets add up linearly. Tighter accounting (advanced composition, zCDP) would allow more queries for the same guarantee.
- **Rephrased queries pay again.** `age > 30` and `age >= 31` are different cache keys. This is correct (each costs budget) but means the cache only protects exact repeats.
- **One table, fixed grammar, public column ranges.** The clamping bounds and group lists are assumed to be public knowledge.
- **No side-channel defence.** Timing and error-message differences are not analysed.
- **Single node.** The ledger is SQLite; scaling out needs a different store.
- **ML accuracy is measured on the training data.** Acceptable here (about 100 parameters against about 170,000 rows) but not a held-out evaluation.
- **Attacker accuracy is slightly optimistic for the attacker**, since it picks the best cutoff on the same samples it is scored on.

Built by Shreya Lele.
