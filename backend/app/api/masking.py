"""
API routes for masking rules and execution.
"""

import sqlite3
from datetime import datetime
from typing import Any

import pandas as pd
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.models import DataSource, MaskingRule, MaskingTask
from app.schemas.schemas import MaskingPreview, MaskingRuleCreate, MaskingRuleOut, MaskingTaskCreate
from app.services.masking import clear_all_maps, mask_value

router = APIRouter(prefix="/api/masking", tags=["masking"])


@router.post("/rules", response_model=MaskingRuleOut)
def create_rule(rule: MaskingRuleCreate, db: Session = Depends(get_db)):
    db_rule = MaskingRule(**rule.model_dump())
    db.add(db_rule)
    db.commit()
    db.refresh(db_rule)
    return db_rule


@router.get("/rules", response_model=list[MaskingRuleOut])
def list_rules(source_id: int = None, db: Session = Depends(get_db)):
    query = db.query(MaskingRule)
    if source_id:
        query = query.filter(MaskingRule.source_id == source_id)
    return query.all()


@router.get("/rules/{rule_id}", response_model=MaskingRuleOut)
def get_rule(rule_id: int, db: Session = Depends(get_db)):
    rule = db.query(MaskingRule).filter(MaskingRule.id == rule_id).first()
    if not rule:
        raise HTTPException(status_code=404, detail="Rule not found")
    return rule


@router.put("/rules/{rule_id}", response_model=MaskingRuleOut)
def update_rule(rule_id: int, rule: MaskingRuleCreate, db: Session = Depends(get_db)):
    db_rule = db.query(MaskingRule).filter(MaskingRule.id == rule_id).first()
    if not db_rule:
        raise HTTPException(status_code=404, detail="Rule not found")
    for key, val in rule.model_dump().items():
        setattr(db_rule, key, val)
    db.commit()
    db.refresh(db_rule)
    return db_rule


@router.delete("/rules/{rule_id}")
def delete_rule(rule_id: int, db: Session = Depends(get_db)):
    db_rule = db.query(MaskingRule).filter(MaskingRule.id == rule_id).first()
    if not db_rule:
        raise HTTPException(status_code=404, detail="Rule not found")
    db.delete(db_rule)
    db.commit()
    return {"status": "deleted"}


@router.post("/preview", response_model=MaskingPreview)
def preview_masking(source_id: int, table_name: str, limit: int = 10,
                    db: Session = Depends(get_db)):
    source = db.query(DataSource).filter(DataSource.id == source_id).first()
    if not source:
        raise HTTPException(status_code=404, detail="Source not found")

    rules = db.query(MaskingRule).filter(
        MaskingRule.source_id == source_id,
        MaskingRule.table_name == table_name,
    ).all()

    if not rules:
        raise HTTPException(status_code=400, detail="No rules configured for this table")

    try:
        conn = sqlite3.connect(source.connection_string)
        df = pd.read_sql(f"SELECT * FROM [{table_name}] LIMIT {limit}", conn)
        conn.close()
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

    original = df.to_dict(orient="records")
    masked_df = df.copy()

    for rule in rules:
        col = rule.column_name
        if col not in masked_df.columns:
            continue
        reversible = rule.method == "reversible"
        group = rule.referential_group

        masked_df[col] = masked_df[col].apply(
            lambda v, st=rule.sensitive_type, rev=reversible, grp=group:
                mask_value(str(v), st, reversible=rev, consistency_group=grp) if pd.notna(v) else v
        )

    return MaskingPreview(
        original=original,
        masked=masked_df.to_dict(orient="records"),
        rules_applied=[f"{r.column_name}:{r.sensitive_type}:{r.method}" for r in rules],
    )


@router.post("/execute")
def execute_masking(task: MaskingTaskCreate, db: Session = Depends(get_db)):
    source = db.query(DataSource).filter(DataSource.id == task.source_id).first()
    if not source:
        raise HTTPException(status_code=404, detail="Source not found")

    rules = db.query(MaskingRule).filter(MaskingRule.source_id == task.source_id).all()
    if task.rule_ids:
        rules = [r for r in rules if r.id in task.rule_ids]

    if not rules:
        raise HTTPException(status_code=400, detail="No rules to execute")

    clear_all_maps()

    db_task = MaskingTask(
        source_id=task.source_id,
        status="running",
        config={"rule_ids": [r.id for r in rules], "output_prefix": task.output_prefix},
    )
    db.add(db_task)
    db.commit()
    db.refresh(db_task)

    try:
        conn = sqlite3.connect(source.connection_string)
        tables_processed = 0
        rows_processed = 0
        rules_by_table: dict[str, list[MaskingRule]] = {}
        for r in rules:
            rules_by_table.setdefault(r.table_name, []).append(r)

        for table_name, table_rules in rules_by_table.items():
            df = pd.read_sql(f"SELECT * FROM [{table_name}]", conn)

            for rule in table_rules:
                col = rule.column_name
                if col not in df.columns:
                    continue
                reversible = rule.method == "reversible"
                group = rule.referential_group

                df[col] = df[col].apply(
                    lambda v, st=rule.sensitive_type, rev=reversible, grp=group:
                        mask_value(str(v), st, reversible=rev, consistency_group=grp)
                        if pd.notna(v) else v
                )

            output_table = f"{task.output_prefix}{table_name}"
            df.to_sql(output_table, conn, if_exists="replace", index=False)
            tables_processed += 1
            rows_processed += len(df)

        conn.close()

        db_task.status = "completed"
        db_task.completed_at = datetime.now()
        db_task.result_summary = {
            "tables_processed": tables_processed,
            "rows_processed": rows_processed,
            "rules_applied": len(rules),
        }
        db.commit()

        return {
            "task_id": db_task.id,
            "status": "completed",
            "summary": db_task.result_summary,
        }

    except Exception as e:
        db_task.status = "failed"
        db_task.result_summary = {"error": str(e)}
        db.commit()
        raise HTTPException(status_code=500, detail=str(e))
