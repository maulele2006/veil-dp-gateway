import os
import secrets

from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel, Field

from veil.analyzer import AnalysisError
from veil.executor import open_readonly
from veil.ledger import Ledger, BudgetExceeded, UnknownAnalyst
from veil.lexer import LexError
from veil.parser import ParseError
from veil.cache import QueryCache
from veil.pipeline import answer
from veil.nl2sql import question_to_sql, anthropic_llm, NLError


class QueryRequest(BaseModel):
    sql: str = Field(max_length=500)
    epsilon: float = Field(gt=0, le=5)


class AskRequest(BaseModel):
    question: str = Field(max_length=300)
    epsilon: float = Field(gt=0, le=5)


class AnalystRequest(BaseModel):
    analyst_id: str = Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_.-]+$")
    total_epsilon: float = Field(gt=0, le=100)


def create_app(data_path=None, ledger_path=None, admin_key=None, llm=None):
    data_path = data_path or os.environ.get("VEIL_DATA", "data/data.db")
    ledger_path = ledger_path or os.environ.get("VEIL_LEDGER", "ledger.db")
    admin_key = admin_key or os.environ.get("VEIL_ADMIN_KEY")
    ledger = Ledger(ledger_path)
    cache = QueryCache(ledger_path)
    llm = llm or anthropic_llm
    app = FastAPI(title="Veil: differentially private SQL gateway")

    def need_analyst(x_analyst_id):
        if not x_analyst_id:
            raise HTTPException(401, "missing X-Analyst-Id header")
        return x_analyst_id

    @app.get("/health")
    def health():
        return {"status": "ok"}

    @app.post("/analysts", status_code=201)
    def create_analyst(req: AnalystRequest, x_admin_key: str | None = Header(default=None)):
        ok = (
            admin_key
            and x_admin_key
            and secrets.compare_digest(x_admin_key.encode(), admin_key.encode())
        )
        if not ok:
            raise HTTPException(403, "admin key required")
        try:
            ledger.create_analyst(req.analyst_id, req.total_epsilon)
        except ValueError as e:
            raise HTTPException(409, str(e))
        return {"analyst_id": req.analyst_id, "remaining_epsilon": req.total_epsilon}

    @app.get("/budget")
    def budget(x_analyst_id: str | None = Header(default=None)):
        who = need_analyst(x_analyst_id)
        try:
            return {"analyst_id": who, "remaining_epsilon": ledger.remaining(who)}
        except UnknownAnalyst:
            raise HTTPException(404, "unknown analyst")

    def run_sql(sql, who, epsilon):
        conn = open_readonly(data_path)   # read-only: this code path cannot change the data
        try:
            return answer(sql, who, epsilon, ledger, conn, cache)
        except (LexError, ParseError) as e:
            raise HTTPException(400, {
                "error": "syntax error", "message": str(e), "position": getattr(e, "pos", None),
            })
        except AnalysisError as e:
            raise HTTPException(400, {"error": "query not allowed", "message": str(e)})
        except BudgetExceeded:
            raise HTTPException(429, {"error": "privacy budget exhausted"})
        except UnknownAnalyst:
            raise HTTPException(404, "unknown analyst")
        finally:
            conn.close()

    @app.post("/query")
    def query(req: QueryRequest, x_analyst_id: str | None = Header(default=None)):
        who = need_analyst(x_analyst_id)
        return run_sql(req.sql, who, req.epsilon)

    @app.post("/ask")
    def ask(req: AskRequest, x_analyst_id: str | None = Header(default=None)):
        """Plain-English question -> SQL -> the same private pipeline as /query."""
        who = need_analyst(x_analyst_id)
        try:
            sql = question_to_sql(req.question, llm)
        except NLError as e:
            raise HTTPException(422, {"error": "could not understand question", "message": str(e)})
        result = run_sql(sql, who, req.epsilon)
        return {"sql": sql, **result}

    @app.get("/audit/verify")
    def audit_verify():
        return {"chain_valid": ledger.verify_chain()}

    return app
