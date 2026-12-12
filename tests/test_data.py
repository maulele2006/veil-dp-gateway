    import sqlite3
from data.gen_data import build_db
from veil import catalog


def test_dataset_properties(tmp_path):
    con = build_db(str(tmp_path / "t.db"), total_rows=5000, seed=1)
    q = lambda s: con.execute(s).fetchone()[0]
    assert q("SELECT MAX(c) FROM (SELECT COUNT(*) c FROM patients GROUP BY user_id)") <= catalog.K
    assert q("SELECT COUNT(*) FROM raw_patients") > q("SELECT COUNT(*) FROM patients")
    assert q("SELECT COUNT(DISTINCT user_id) FROM patients WHERE zip3='560' AND age=41") == 1
    assert q("SELECT COUNT(DISTINCT user_id) FROM patients WHERE zip3='560' AND diagnosis='rare_x'") == 1
    for col in ("sex", "zip3", "diagnosis", "age_band", "cost_band"):
        vals = {r[0] for r in con.execute(f"SELECT DISTINCT {col} FROM patients")}
        assert vals <= set(catalog.COLUMNS[col].domain)
    assert q("SELECT MIN(cost) FROM patients") >= 0
    assert q("SELECT MAX(cost) FROM patients") <= 10000