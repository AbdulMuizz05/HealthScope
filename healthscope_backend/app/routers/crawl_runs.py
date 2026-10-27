from fastapi import APIRouter, Depends, HTTPException, Path
from pymongo.database import Database

from ..database import get_db
from ..schemas import PageOut
from ..utils import NO_ID, Pagination, paginate_find, serialize

router = APIRouter(prefix="/crawl-runs", tags=["Crawl runs"])


@router.get("", response_model=PageOut, summary="Data-collection runs (snapshots), newest first")
def list_crawl_runs(p: Pagination = Depends(), db: Database = Depends(get_db)):
    return paginate_find(db.crawl_runs, {}, p, sort=[("started_at", -1)])


@router.get("/{snapshot_id}", summary="One crawl run with observation / change counts")
def get_crawl_run(
    snapshot_id: str = Path(pattern=r"^[A-Za-z0-9_\-:.]{1,100}$"),
    db: Database = Depends(get_db),
):
    run = db.crawl_runs.find_one({"snapshot_id": snapshot_id}, NO_ID)
    if run is None:
        raise HTTPException(404, f"No crawl run '{snapshot_id}'.")
    run["observation_count"] = db.price_observations.count_documents({"snapshot_id": snapshot_id})
    run["price_change_count"] = db.price_changes.count_documents({"detected_in_snapshot": snapshot_id})
    stored = run["observation_count"]
    reported = run.get("unique_packs")
    if isinstance(reported, int) and stored != reported:
        run["discrepancy_note"] = (
            f"The crawl reported {reported} unique packs but {stored} observations are stored "
            f"(difference: {abs(reported - stored)}). This should be investigated (PDF section 13)."
        )
    return serialize(run)
