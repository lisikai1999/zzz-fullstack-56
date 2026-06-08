"""
API routes for data source management and sensitive field scanning.
"""

import sqlite3
from datetime import datetime

import pandas as pd
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.models import DataSource, ScanResult
from app.schemas.schemas import DataSourceCreate, DataSourceOut, ScanRequest, ScanResultOut
from app.services.identifier import scan_column

router = APIRouter(prefix="/api/sources", tags=["sources"])


@router.post("/", response_model=DataSourceOut)
def create_source(source: DataSourceCreate, db: Session = Depends(get_db)):
    db_source = DataSource(**source.model_dump())
    db.add(db_source)
    db.commit()
    db.refresh(db_source)
    return db_source


@router.get("/", response_model=list[DataSourceOut])
def list_sources(db: Session = Depends(get_db)):
    return db.query(DataSource).all()


@router.get("/{source_id}", response_model=DataSourceOut)
def get_source(source_id: int, db: Session = Depends(get_db)):
    source = db.query(DataSource).filter(DataSource.id == source_id).first()
    if not source:
        raise HTTPException(status_code=404, detail="Source not found")
    return source


@router.delete("/{source_id}")
def delete_source(source_id: int, db: Session = Depends(get_db)):
    source = db.query(DataSource).filter(DataSource.id == source_id).first()
    if not source:
        raise HTTPException(status_code=404, detail="Source not found")
    db.delete(source)
    db.commit()
    return {"status": "deleted"}


@router.get("/{source_id}/tables")
def list_tables(source_id: int, db: Session = Depends(get_db)):
    source = db.query(DataSource).filter(DataSource.id == source_id).first()
    if not source:
        raise HTTPException(status_code=404, detail="Source not found")
    try:
        conn = sqlite3.connect(source.connection_string)
        cursor = conn.execute("SELECT name FROM sqlite_master WHERE type='table'")
        tables = [row[0] for row in cursor.fetchall()]
        conn.close()
        return {"tables": tables}
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Connection error: {str(e)}")


@router.post("/{source_id}/scan", response_model=list[ScanResultOut])
def scan_source(source_id: int, request: ScanRequest, db: Session = Depends(get_db)):
    source = db.query(DataSource).filter(DataSource.id == source_id).first()
    if not source:
        raise HTTPException(status_code=404, detail="Source not found")

    try:
        conn = sqlite3.connect(source.connection_string)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Connection error: {str(e)}")

    if request.tables:
        tables = request.tables
    else:
        cursor = conn.execute("SELECT name FROM sqlite_master WHERE type='table'")
        tables = [row[0] for row in cursor.fetchall()]

    results = []
    for table in tables:
        try:
            df = pd.read_sql(f"SELECT * FROM [{table}] LIMIT {request.sample_size}", conn)
        except Exception:
            continue

        for col in df.columns:
            values = df[col].dropna().astype(str).tolist()
            if not values:
                continue
            scan_result = scan_column(values, col)
            if scan_result["type"]:
                db_result = ScanResult(
                    source_id=source_id,
                    table_name=table,
                    column_name=col,
                    sensitive_type=scan_result["type"],
                    confidence=scan_result["confidence"],
                    sample_values=scan_result["samples"],
                    scanned_at=datetime.now(),
                )
                db.add(db_result)
                results.append(db_result)

    conn.close()
    db.commit()
    for r in results:
        db.refresh(r)
    return results


@router.get("/{source_id}/scan-results", response_model=list[ScanResultOut])
def get_scan_results(source_id: int, db: Session = Depends(get_db)):
    return db.query(ScanResult).filter(ScanResult.source_id == source_id).all()
