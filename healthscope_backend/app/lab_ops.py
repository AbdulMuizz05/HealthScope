"""MongoDB operations that need a real server (sessions, transactions, explain, server commands).

These are isolated here because mongomock, used by the automated tests, cannot run them. The router
(`routers/lab_manual.py`) calls these functions, tests replace them with fakes, and
`scripts/smoke_test.py --lab` exercises the real versions against Atlas.
"""

from typing import Any, Callable

from pymongo.database import Database
from pymongo.errors import OperationFailure, PyMongoError

ACCOUNTS = "lab_transaction_practice"


class LabError(Exception):
    """A business-rule failure that maps to an HTTP status."""

    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


# ------------------------------------------------------------------ Lab 10: transactions
def transfer_funds(db: Database, source: str, target: str, amount: float, simulate_failure: bool = False) -> dict:
    """Move `amount` between two practice accounts inside ONE multi-document transaction.

    Debit and credit commit together or not at all. With simulate_failure=True the function fails after
    the debit, so the transaction aborts and the debit is rolled back (the classic Lab 10 demonstration).
    Needs a replica set / Atlas cluster.
    """
    coll = db[ACCOUNTS]
    before = {a: coll.find_one({"account_name": a}, {"_id": 0, "account_name": 1, "balance": 1}) for a in (source, target)}
    for name, doc in before.items():
        if doc is None:
            raise LabError(404, f"No account '{name}'.")

    def body(session: Any) -> None:
        debit = coll.update_one({"account_name": source, "balance": {"$gte": amount}}, {"$inc": {"balance": -amount}}, session=session)
        if debit.modified_count != 1:
            raise LabError(409, f"Insufficient funds in '{source}'.")
        if simulate_failure:
            raise LabError(500, "Simulated failure after the debit; the transaction was rolled back.")
        credit = coll.update_one({"account_name": target}, {"$inc": {"balance": amount}}, session=session)
        if credit.modified_count != 1:
            raise LabError(404, f"Account '{target}' disappeared during the transfer.")

    try:
        with db.client.start_session() as session:
            session.with_transaction(body)
    except LabError as exc:
        if exc.status == 500:  # the deliberate failure: report the rollback instead of an error
            after = {a: coll.find_one({"account_name": a}, {"_id": 0, "account_name": 1, "balance": 1}) for a in (source, target)}
            return {"committed": False, "rolled_back": True, "reason": exc.message, "before": before, "after": after,
                    "balances_unchanged": before == after}
        raise
    after = {a: coll.find_one({"account_name": a}, {"_id": 0, "account_name": 1, "balance": 1}) for a in (source, target)}
    return {"committed": True, "rolled_back": False, "amount": amount, "before": before, "after": after}


# ------------------------------------------------------------------ Labs 7 and 8: explain
def explain_find(db: Database, collection: str, flt: dict, hint: Any = None) -> dict:
    cmd: dict[str, Any] = {"find": collection, "filter": flt}
    if hint is not None:
        cmd["hint"] = hint
    return db.command("explain", cmd, verbosity="executionStats")


def _stages(plan: dict | None) -> list[dict]:
    """Flatten a winningPlan tree into its stages, root first."""
    out: list[dict] = []
    stack = [plan] if plan else []
    while stack:
        node = stack.pop(0)
        if not isinstance(node, dict):
            continue
        out.append(node)
        for key in ("inputStage", "queryPlan"):
            if key in node:
                stack.append(node[key])
        stack.extend(node.get("inputStages", []))
        if "shards" in node:
            stack.extend(s.get("winningPlan") for s in node["shards"])
    return out


def summarise_explain(doc: dict) -> dict:
    """Reduce an explain('executionStats') document to the numbers a lab report needs."""
    plan = (doc.get("queryPlanner") or {}).get("winningPlan") or {}
    stages = _stages(plan)
    names = [s.get("stage") for s in stages if s.get("stage")]
    index_names = [s["indexName"] for s in stages if s.get("indexName")]
    stats = doc.get("executionStats") or {}
    scanned = stats.get("totalDocsExamined")
    returned = stats.get("nReturned")
    return {
        "stages": names,
        "uses_index": any(n in ("IXSCAN", "TEXT_MATCH", "GEO_NEAR_2DSPHERE") or n.endswith("IXSCAN") for n in names) or bool(index_names),
        "collection_scan": "COLLSCAN" in names,
        "index_names": sorted(set(index_names)),
        "keys_examined": stats.get("totalKeysExamined"),
        "docs_examined": scanned,
        "docs_returned": returned,
        "execution_time_ms": stats.get("executionTimeMillis"),
        "selectivity": round(returned / scanned, 4) if scanned and returned is not None else None,
    }


# ------------------------------------------------------------------ Lab 13: views
def collection_types(db: Database) -> dict[str, dict]:
    """name -> {type: 'collection'|'view', viewOn, pipeline_stages}."""
    out: dict[str, dict] = {}
    for c in db.list_collections():
        opts = c.get("options") or {}
        out[c["name"]] = {
            "type": c.get("type", "collection"),
            "view_on": opts.get("viewOn"),
            "pipeline_stages": [next(iter(s)) for s in opts.get("pipeline", []) if isinstance(s, dict) and s],
        }
    return out


# ------------------------------------------------------------------ Lab 12 and security
def cluster_info(client: Any) -> dict:
    """Topology facts from the `hello` command. Host names and credentials are never returned."""
    hello = client.admin.command("hello")
    info = {
        "replica_set": bool(hello.get("setName")),
        "writable_primary": bool(hello.get("isWritablePrimary")),
        "members": len(hello.get("hosts", [])) or None,
        "sharded_cluster": hello.get("msg") == "isdbgrid",
        "max_wire_version": hello.get("maxWireVersion"),
        "shards": None,
    }
    try:  # needs privileges that many Atlas users do not have; that is not an error
        info["shards"] = [s["_id"] for s in client["config"]["shards"].find({}, {"_id": 1})]
    except (OperationFailure, PyMongoError):
        info["shards"] = "not visible to this database user"
    return info


def connection_roles(client: Any) -> list[dict]:
    """Roles of the database user this API connects as (user names are not returned)."""
    status = client.admin.command("connectionStatus", showPrivileges=False)
    return [{"role": r.get("role"), "db": r.get("db")} for r in status.get("authInfo", {}).get("authenticatedUserRoles", [])]


def safe(fn: Callable[[], Any], fallback: Any = None) -> Any:
    try:
        return fn()
    except (PyMongoError, NotImplementedError, RuntimeError):
        return fallback
