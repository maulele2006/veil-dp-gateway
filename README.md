# Veil

A small privacy guard for databases.

Say a hospital wants researchers to run statistics on its patient records. Exact answers can give away individual people, so the hospital can't just hand them out. Veil sits in the middle. Researchers send it SQL (a limited version of it), and Veil answers with a little random noise added. It also keeps a "privacy budget" for each researcher and stops answering once the budget is used up. The noise is sized using differential privacy, which puts a mathematical limit on how much any answer can reveal about one person.

I wanted a project that mixed databases, security and a bit of machine learning, and wasn't another web app. Everything is written from scratch in Python, with no privacy library.

**How it was built:** with Claude as a coding assistant, one step at a time. I ran every step, and the project includes attacks written to break it. If something here looks too clean, ask me about it. I can explain it.

![Attack results](docs/attacks.png)

## Does it actually protect anyone?

The test data has one planted person (age 41, zip 560, rare diagnosis). I wrote three attacks that try to work out whether that person is in the data. The numbers are how often the attacker guesses right. 50% is a coin flip, so 50% means the attacker learned nothing.

| Attack | Exact answers | Hide counts under 5 | A little noise | Veil |
|---|---|---|---|---|
| Ask directly | 100% | 50% | 71% | 64% |
| Differencing | 100% | 100% | 63% | 54% |
| Repeat and average | 100% | 50% | 100% | 56% |

What the table shows:
- Hiding small counts stops the direct question, but **differencing** beats it. Ask for two big counts that look harmless, subtract them, and one person falls out.
- A little noise looks safe for one query, but if you repeat the query 200 times and average, the noise cancels out.
- Veil stays near a coin flip. With a total privacy budget of 1, the theory says no attacker can do better than 73%. The measured numbers run a bit high because the simulated attacker picks its best cutoff on the same data it's scored on.

## How a query is handled

1. A hand-written lexer and parser read the SQL. The grammar is tiny, so anything unusual is rejected.
2. The analyzer checks the query makes sense (real columns, no `user_id`) and works out how much one person could change the answer.
3. If the same question was already answered for this researcher, the saved answer is returned for free, so repeating it gives nothing new to average.
4. The budget ledger takes the privacy cost. If there isn't enough left, the answer is a 429 error.
5. The query runs on a read-only database, with each value clamped to a fixed range.
6. Noise is added, sized by how much one person can change the answer, divided by the privacy cost. Counts, sums and averages all work.
7. If anything crashes after the budget was taken, it's refunded.

Each person keeps at most 2 rows in the data, which keeps the "one person can change it by this much" number small and known. The supported SQL is `SELECT` with `COUNT(*)`, `SUM`, `AVG`, simple `WHERE` conditions joined by `AND`, and `GROUP BY` on columns with a fixed list of values.

## Machine learning on noisy answers

A Naive Bayes classifier predicts a patient's cost band using **only** Veil's noisy answers. It never sees the database, so it costs only the budget it spent.

![Privacy versus accuracy](docs/ml_tradeoff.png)

With 176,000 rows, privacy costs almost nothing: 66.1% accuracy, the same as the non-private model. It only drops at very small privacy budgets (58.3% at 0.01). With small datasets, it hurts: on 1,000 rows it scores 52.3%, which is worse than just guessing the most common answer (62.6%). The noise doesn't shrink when the data does.

## What testing found

There are 156 tests. A few that matter:
- For several query types, every person is removed from a small dataset one at a time, to check no answer moves more than the maths says it can.
- 50 threads hit the budget at the same moment, and exactly the affordable number of requests get through.
- A fuzzer throws random text at the parser.
- One test found a real bug: a huge number in a query got past the checks and crashed the database driver after the budget was taken. The analyzer now rejects it, and the test stays.

## Try it

Tested on Python 3.14 (Linux and WSL).

```
git clone https://github.com/maulele2006/veil-dp-gateway.git
cd veil-dp-gateway
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python -m data.gen_data
pytest -q
VEIL_ADMIN_KEY=change-me uvicorn veil.api:create_app --factory --port 8000
```

Then open `http://localhost:8000/docs` to try the API in your browser. Create a researcher with `POST /analysts` (admin key in the `X-Admin-Key` header), then send queries to `POST /query` with an `X-Analyst-Id` header. `GET /budget` shows what's left and `GET /audit/verify` checks that the audit log hasn't been tampered with.

To repeat the experiments: `python -m attacks.run_attacks`, `python -m experiments.ml_curve`, and `python -m experiments.make_plots`.

## What it doesn't do

- The data is made up. It isn't real patient records.
- Researchers are identified only by an ID. A real system would give each one a key.
- Budgets just add up. Smarter accounting would allow more queries for the same protection.
- Rewording a question (`age > 30` versus `age >= 31`) counts as a new question and costs budget again.
- It handles one table and a fixed set of SQL. It runs on one machine.
- The ML accuracy is measured on the same data it learned from. That's fine for a model this small, but it isn't a proper held-out test.

## Where things are

`veil/` has the lexer, parser, analyzer, noise, ledger, cache and API. `data/` makes the fake patients. `attacks/` and `experiments/` hold the attack and ML experiments. `tests/` has all the tests.

Made by Shreya Lele.

## Asking in plain English (optional)

`POST /ask` takes `{"question": "how many people are over 40?", "epsilon": 0.5}`.
A language model turns the question into SQL, and that SQL then goes through the
same parser, checks, privacy budget and noise as a normal `/query`.

- The model only sees the column names and allowed values, never any data.
- Its output is treated as untrusted. If Veil rejects it, nothing is spent.
- The response includes the generated `sql`, so you can see what was actually asked.
- Set `ANTHROPIC_API_KEY` (and optionally `VEIL_LLM_MODEL`) to turn it on. Without a key, `/ask` returns an error and `/query` works as before.
- One thing to know: the question text itself is sent to the model provider.
