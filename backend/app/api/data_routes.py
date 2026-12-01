from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.data import rules_or_404
from app.db import get_db
from app.ingestion import independent, service
from app.lotteries.registry import list_lotteries
from app.models import Draw, DrawRevision, ImportLog, User
from app.ops import pipeline
from app.results import conference
from app.security import require_admin

router = APIRouter(prefix="/api", tags=["dados"])


@router.get("/lotteries")
def lotteries():
    return list_lotteries()


@router.get("/draws/{lottery}")
def draws(lottery: str, limit: int = Query(20, ge=1, le=500), offset: int = Query(0, ge=0), db: Session = Depends(get_db)):
    rules_or_404(lottery)
    total = db.scalar(select(func.count()).select_from(Draw).where(Draw.lottery == lottery))
    rows = db.scalars(select(Draw).where(Draw.lottery == lottery).order_by(Draw.contest.desc()).offset(offset).limit(limit)).all()
    return {
        "total": total,
        "items": [{"contest": d.contest, "date": str(d.draw_date) if d.draw_date else None, "numbers": sorted(d.numbers),
                   "source": d.source, "validation_status": d.validation_status,
                   "validation_label": service.STATUS_LABELS.get(d.validation_status, d.validation_status),
                   "imported_at": d.imported_at.isoformat()} for d in rows],
    }


@router.get("/integrity/{lottery}")
def integrity(lottery: str, db: Session = Depends(get_db)):
    rules_or_404(lottery)
    return service.integrity(db, lottery)


@router.post("/ingestion/{lottery}/sync")
def sync(lottery: str, max_fetch: int = Query(50, ge=1, le=500), force: bool = False,
         db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    """Sincroniza pela fonte independente. Respeita a suspensão após falhas seguidas, salvo ``force=true``."""
    rules_or_404(lottery)
    try:
        lg = independent.sync_independent(db, lottery, max_fetch=max_fetch, force=force, user_id=admin.id)
    except RuntimeError as e:
        raise HTTPException(409, str(e)) from e
    post = pipeline.after_ingest(db, lottery, getattr(lg, "result", None))
    return {"import": service._log_dict(lg), "audit_outcomes_recorded": post["strategy_outcomes"], "post": post}


@router.post("/ingestion/{lottery}/csv")
async def upload_csv(lottery: str, file: UploadFile = File(...), strict: bool = True,
                     db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    rules_or_404(lottery)
    raw = await file.read(5_000_001)
    if len(raw) > 5_000_000:
        raise HTTPException(413, "Arquivo maior que 5 MB")
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("latin-1")
    lg = service.import_csv(db, lottery, text, filename=(file.filename or "upload.csv")[:200], strict=strict, user_id=admin.id)
    post = pipeline.after_ingest(db, lottery, getattr(lg, "result", None))
    return {"import": service._log_dict(lg), "audit_outcomes_recorded": post["strategy_outcomes"], "post": post}


@router.get("/ingestion/{lottery}/providers")
def providers(lottery: str, db: Session = Depends(get_db)):
    """Estado das fontes de dados (identifica o que é oficial e o que é independente)."""
    rules_or_404(lottery)
    return service.providers_overview(db, lottery)


@router.post("/ingestion/{lottery}/test-connection")
def test_connection(lottery: str, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    """Faz UMA requisição à fonte independente e devolve o diagnóstico (nada é gravado em draws)."""
    rules_or_404(lottery)
    try:
        return independent.test_connection(db, lottery, user_id=admin.id)
    except RuntimeError as e:
        raise HTTPException(409, str(e)) from e


@router.post("/ingestion/{lottery}/official-file")
async def official_file(lottery: str, file: UploadFile = File(...), dry_run: bool = True,
                        db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    """Importa o arquivo oficial de resultados (XLSX do portal CAIXA ou CSV no mesmo leiaute).

    ``dry_run=true`` (padrão) só valida e mostra o que mudaria; ``dry_run=false`` consolida.
    """
    rules_or_404(lottery)
    raw = await file.read(20_000_001)
    if len(raw) > 20_000_000:
        raise HTTPException(413, "Arquivo maior que 20 MB")
    name = (file.filename or "resultados").replace("\\", "/").split("/")[-1][:200]
    out = service.import_official_file(db, lottery, raw, name, admin.id, dry_run=dry_run)
    res = out.pop("_result", None)
    if not dry_run and out["import"]["status"] in ("success", "partial"):
        post = pipeline.after_ingest(db, lottery, res, history=len((res or {}).get("inserted", [])) > 3)
        out["audit_outcomes_recorded"] = post["strategy_outcomes"]
        out["post"] = post
    return out


@router.get("/ingestion/{lottery}/validate-history")
def validate_history(lottery: str, db: Session = Depends(get_db), _: User = Depends(require_admin)):
    rules_or_404(lottery)
    return service.validate_history(db, lottery)


@router.get("/ingestion/{lottery}/divergences")
def divergences(lottery: str, db: Session = Depends(get_db), _: User = Depends(require_admin)):
    rules_or_404(lottery)
    return service.divergences(db, lottery)


@router.get("/ingestion/{lottery}/logs")
def logs(lottery: str, db: Session = Depends(get_db), _: User = Depends(require_admin)):
    rows = db.scalars(select(ImportLog).where(ImportLog.lottery == lottery).order_by(ImportLog.id.desc()).limit(50)).all()
    return [service._log_dict(r) for r in rows]


@router.get("/ingestion/{lottery}/revisions")
def revisions(lottery: str, db: Session = Depends(get_db), _: User = Depends(require_admin)):
    rows = db.execute(select(DrawRevision, Draw.contest).join(Draw, Draw.id == DrawRevision.draw_id)
                      .where(Draw.lottery == lottery).order_by(DrawRevision.id.desc()).limit(100)).all()
    return [{"id": r.id, "contest": c, "old": r.old_numbers, "new": r.new_numbers, "source": r.source,
             "status": r.status, "detected_at": r.detected_at.isoformat()} for r, c in rows]


@router.post("/ingestion/revisions/{rid}/{action}")
def resolve(rid: int, action: str, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    if action not in ("apply", "reject"):
        raise HTTPException(422, "Ação deve ser apply ou reject")
    try:
        r = service.apply_revision(db, rid, admin.id, action == "apply")
    except ValueError as e:
        raise HTTPException(404, str(e)) from e
    d = db.get(Draw, r.draw_id)
    rechecked = conference.check_contests(db, d.lottery, [d.contest], reason=f"revisão #{r.id} {r.status}")["created"]
    return {"id": r.id, "status": r.status, "checks_reprocessed": rechecked}
