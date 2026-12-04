"""Gel des plans : le plan du matin est immuable ; chaque mise à jour intraday est une nouvelle version.

`plan_freeze.json` garde, pour chaque version, le fichier, son SHA-256, l'heure UTC et la raison.
Le commit git qui suit donne un horodatage indépendant.
"""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime
from pathlib import Path

from ..schemas.desk import FreezeLog, FreezeRecord
from ..schemas.plan import Plan

LOG = "plan_freeze.json"
MORNING = "plan.json"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_log(run_dir: Path) -> FreezeLog | None:
    p = run_dir / LOG
    return FreezeLog.model_validate_json(p.read_text(encoding="utf-8")) if p.exists() else None


def verify(run_dir: Path) -> list[str]:
    """Liste des versions dont le fichier a changé ou disparu depuis le gel (vide = intact)."""
    log = load_log(run_dir)
    if log is None:
        return []
    errs = []
    for v in log.versions:
        p = run_dir / v.file
        if not p.exists():
            errs.append(f"v{v.version} {v.file} : fichier disparu")
        elif sha256(p) != v.sha256:
            errs.append(f"v{v.version} {v.file} : modifié après gel")
    return errs


def freeze(
    run_dir: Path, plan_file: str = MORNING, reason: str = "plan du matin", now: datetime | None = None
) -> FreezeRecord:
    path = run_dir / plan_file
    plan = Plan.model_validate_json(path.read_text(encoding="utf-8"))  # un plan invalide n'est jamais gelé
    errs = verify(run_dir)
    if errs:
        raise RuntimeError("plan gelé modifié : " + " ; ".join(errs))
    log = load_log(run_dir)
    if log is not None:
        for v in log.versions:
            if v.file == plan_file:
                raise RuntimeError(f"{plan_file} est déjà gelé (v{v.version}) ; une mise à jour = un nouveau fichier")
    elif plan_file != MORNING:
        raise RuntimeError(f"la version 1 doit être {MORNING}")
    rec = FreezeRecord(
        file=plan_file,
        version=1 if log is None else len(log.versions) + 1,
        sha256=sha256(path),
        frozen_at=now or datetime.now(UTC),
        reason=reason,
    )
    new = (
        FreezeLog(run_id=plan.run_id, versions=[rec])
        if log is None
        else log.model_copy(update={"versions": [*log.versions, rec]})
    )
    (run_dir / LOG).write_text(new.model_dump_json(indent=2) + "\n", encoding="utf-8")
    return rec


def latest(run_dir: Path) -> FreezeRecord | None:
    log = load_log(run_dir)
    return log.versions[-1] if log else None
