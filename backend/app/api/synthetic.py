"""
API routes for synthetic data generation and distribution comparison.
"""

import sqlite3
from datetime import datetime

import pandas as pd
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.models import DataSource, SyntheticTask
from app.schemas.schemas import SyntheticRequest, SyntheticResult
from app.services.synthetic import compare_distributions, generate_synthetic_table, profile_table

router = APIRouter(prefix="/api/synthetic", tags=["synthetic"])


@router.post("/generate", response_model=SyntheticResult)
def generate_synthetic(request: SyntheticRequest, db: Session = Depends(get_db)):
    source = db.query(DataSource).filter(DataSource.id == request.source_id).first()
    if not source:
        raise HTTPException(status_code=404, detail="Source not found")

    try:
        conn = sqlite3.connect(source.connection_string)
        df = pd.read_sql(f"SELECT * FROM [{request.table_name}]", conn)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

    if df.empty:
        raise HTTPException(status_code=400, detail="Source table is empty")

    task = SyntheticTask(
        source_id=request.source_id,
        table_name=request.table_name,
        status="running",
        row_count=request.row_count,
        config={"seed": request.seed, "constraints": request.constraints},
    )
    db.add(task)
    db.commit()
    db.refresh(task)

    try:
        synthetic_df = generate_synthetic_table(
            df, n=request.row_count, seed=request.seed, constraints=request.constraints
        )

        output_table = f"synthetic_{request.table_name}"
        synthetic_df.to_sql(output_table, conn, if_exists="replace", index=False)
        conn.close()

        comparison = compare_distributions(df, synthetic_df)

        task.status = "completed"
        task.completed_at = datetime.now()
        task.statistics = comparison
        db.commit()

        preview = synthetic_df.head(20).to_dict(orient="records")
        for row in preview:
            for k, v in row.items():
                if pd.isna(v):
                    row[k] = None
                elif hasattr(v, "isoformat"):
                    row[k] = v.isoformat()

        return SyntheticResult(
            task_id=task.id,
            row_count=len(synthetic_df),
            preview=preview,
            statistics=comparison,
        )

    except Exception as e:
        task.status = "failed"
        task.statistics = {"error": str(e)}
        db.commit()
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/profile")
def profile_source_table(source_id: int, table_name: str, db: Session = Depends(get_db)):
    source = db.query(DataSource).filter(DataSource.id == source_id).first()
    if not source:
        raise HTTPException(status_code=404, detail="Source not found")

    try:
        conn = sqlite3.connect(source.connection_string)
        df = pd.read_sql(f"SELECT * FROM [{table_name}]", conn)
        conn.close()
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

    return profile_table(df)


@router.get("/tasks")
def list_synthetic_tasks(source_id: int = None, db: Session = Depends(get_db)):
    query = db.query(SyntheticTask)
    if source_id:
        query = query.filter(SyntheticTask.source_id == source_id)
    return query.order_by(SyntheticTask.created_at.desc()).all()


@router.get("/tasks/{task_id}")
def get_synthetic_task(task_id: int, db: Session = Depends(get_db)):
    task = db.query(SyntheticTask).filter(SyntheticTask.id == task_id).first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    return task


@router.post("/compare")
def compare_tables(source_id: int, original_table: str, synthetic_table: str,
                   db: Session = Depends(get_db)):
    source = db.query(DataSource).filter(DataSource.id == source_id).first()
    if not source:
        raise HTTPException(status_code=404, detail="Source not found")

    try:
        conn = sqlite3.connect(source.connection_string)
        orig_df = pd.read_sql(f"SELECT * FROM [{original_table}]", conn)
        syn_df = pd.read_sql(f"SELECT * FROM [{synthetic_table}]", conn)
        conn.close()
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

    return compare_distributions(orig_df, syn_df)
