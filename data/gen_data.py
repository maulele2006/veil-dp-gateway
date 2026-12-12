import argparse
import os
import sqlite3

import numpy as np

from veil.catalog import K, ZIPS, COMMON_DIAGNOSES

DIAG_P = np.array([0.22, 0.18, 0.20, 0.15, 0.08, 0.10, 0.07])   # sums to 1
DIAG_EFFECT = {"asthma": 200, "diabetes": 900, "hypertension": 700, "flu": 0,
               "fracture": 1500, "anxiety": 300, "migraine": 400, "rare_x": 3000}


def age_band(a):
    return "0-17" if a < 18 else "18-34" if a < 35 else "35-49" if a < 50 \
        else "50-64" if a < 65 else "65+"


def cost_band(c):
    return "low" if c < 2000 else "mid" if c < 6000 else "high"


def generate_rows(total_rows, seed):
    rng = np.random.default_rng(seed)
    n_users = max(2, int(total_rows / 1.7))
    per_user = rng.choice([1, 2, 3], size=n_users, p=[0.5, 0.3, 0.2])
    ages = np.clip(np.rint(rng.normal(40, 20, n_users)), 0, 100).astype(int)
    sexes = rng.choice(["F", "M"], n_users)
    zips = rng.choice(ZIPS, n_users)

    # plant the target: user 0 is 41 years old in zip 560
    ages[0], zips[0] = 41, "560"
    clash = (zips == "560") & (ages == 41)
    clash[0] = False
    ages[clash] = 42                       # nobody else is 41 in zip 560

    user_idx = np.repeat(np.arange(n_users), per_user)
    total = len(user_idx)
    diag = rng.choice(COMMON_DIAGNOSES, total, p=DIAG_P).astype(object)
    rare = (rng.random(total) < 0.0005) & (zips[user_idx] != "560")
    diag[rare] = "rare_x"
    diag[user_idx == 0] = "rare_x"         # only the target has it in zip 560

    zip_idx = np.array([ZIPS.index(z) for z in zips])[user_idx]
    age_row = ages[user_idx]
    effect = np.array([DIAG_EFFECT[d] for d in diag])
    base = 500 + 55 * age_row + 30 * zip_idx + effect
    cost = np.clip(np.rint(base * rng.lognormal(0, 0.5, total)), 0, 10000).astype(int)

    rows = []
    for i in range(total):
        u = user_idx[i]
        a, c = int(age_row[i]), int(cost[i])
        rows.append((i + 1, int(u) + 1, a, str(sexes[u]), str(zips[u]),
                     str(diag[i]), c, age_band(a), cost_band(c)))
    return rows


def build_db(path, total_rows=200_000, seed=42):
    if os.path.exists(path):
        os.remove(path)
    rows = generate_rows(total_rows, seed)
    con = sqlite3.connect(path)
    con.execute("""CREATE TABLE raw_patients(
        row_id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL, age INTEGER NOT NULL,
        sex TEXT NOT NULL, zip3 TEXT NOT NULL, diagnosis TEXT NOT NULL,
        cost INTEGER NOT NULL, age_band TEXT NOT NULL, cost_band TEXT NOT NULL)""")
    con.executemany("INSERT INTO raw_patients VALUES (?,?,?,?,?,?,?,?,?)", rows)
    # contribution bounding: keep at most K rows per person
    con.execute(f"""CREATE TABLE patients AS
        SELECT row_id, user_id, age, sex, zip3, diagnosis, cost, age_band, cost_band
        FROM (SELECT *, ROW_NUMBER() OVER (PARTITION BY user_id ORDER BY row_id) AS rn
              FROM raw_patients)
        WHERE rn <= {K}""")
    con.commit()
    return con


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--rows", type=int, default=200_000)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--out", default="data/data.db")
    args = ap.parse_args()
    con = build_db(args.out, args.rows, args.seed)
    q = lambda s: con.execute(s).fetchone()[0]
    print("raw rows:   ", q("SELECT COUNT(*) FROM raw_patients"))
    print("capped rows:", q("SELECT COUNT(*) FROM patients"))
    print("people:     ", q("SELECT COUNT(DISTINCT user_id) FROM patients"))
    print("age 41 in zip 560:", q("SELECT COUNT(DISTINCT user_id) FROM patients WHERE zip3='560' AND age=41"))
    print("rare_x in zip 560:", q("SELECT COUNT(DISTINCT user_id) FROM patients WHERE zip3='560' AND diagnosis='rare_x'"))