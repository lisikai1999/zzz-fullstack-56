"""
API routes for privacy analysis (K-anonymity, L-diversity, re-identification risk).
"""

import json
import sqlite3

import numpy as np
import pandas as pd
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session


def _sanitize(obj):
    """Convert numpy types to native Python for JSON serialization."""
    if isinstance(obj, dict):
        return {_sanitize(k): _sanitize(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_sanitize(i) for i in obj]
    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, (np.floating,)):
        return float(obj)
    if isinstance(obj, np.ndarray):
        return obj.tolist()
    if isinstance(obj, (np.bool_,)):
        return bool(obj)
    return obj

from app.core.database import get_db
from app.models.models import DataSource, PrivacyReport
from app.schemas.schemas import PrivacyAnalysisRequest, PrivacyReportOut
from app.services.privacy import (
    apply_k_anonymity,
    check_k_anonymity,
    check_l_diversity,
    compute_reidentification_risk,
)

router = APIRouter(prefix="/api/privacy", tags=["privacy"])


@router.post("/analyze", response_model=PrivacyReportOut)
def analyze_privacy(request: PrivacyAnalysisRequest, db: Session = Depends(get_db)):
    source = db.query(DataSource).filter(DataSource.id == request.source_id).first()
    if not source:
        raise HTTPException(status_code=404, detail="Source not found")

    try:
        conn = sqlite3.connect(source.connection_string)
        df = pd.read_sql(f"SELECT * FROM [{request.table_name}]", conn)
        conn.close()
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

    qi_columns = [qi["column"] for qi in request.quasi_identifiers]
    missing = [c for c in qi_columns if c not in df.columns]
    if missing:
        raise HTTPException(status_code=400, detail=f"Columns not found: {missing}")

    k_result = check_k_anonymity(df, qi_columns)
    risk_result = compute_reidentification_risk(df, qi_columns)

    l_result = {"l": 0}
    if request.sensitive_column and request.sensitive_column in df.columns:
        l_result = check_l_diversity(df, qi_columns, request.sensitive_column)

    report = PrivacyReport(
        task_id=0,
        k_anonymity=k_result["k"],
        l_diversity=l_result.get("l", 0),
        reidentification_risk=risk_result["max_risk"],
        quasi_identifiers=request.quasi_identifiers,
        equivalence_classes=[],
        report_data=_sanitize({
            "k_anonymity": k_result,
            "l_diversity": l_result,
            "reidentification_risk": risk_result,
        }),
    )
    db.add(report)
    db.commit()
    db.refresh(report)
    return report


@router.post("/apply-k-anonymity")
def apply_k_anonymity_endpoint(request: PrivacyAnalysisRequest, db: Session = Depends(get_db)):
    source = db.query(DataSource).filter(DataSource.id == request.source_id).first()
    if not source:
        raise HTTPException(status_code=404, detail="Source not found")

    try:
        conn = sqlite3.connect(source.connection_string)
        df = pd.read_sql(f"SELECT * FROM [{request.table_name}]", conn)
        conn.close()
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

    result = apply_k_anonymity(df, request.quasi_identifiers, target_k=request.target_k)

    anonymized_df = result["data"]
    preview = anonymized_df.head(20).to_dict(orient="records")

    qi_columns = [qi["column"] for qi in request.quasi_identifiers]
    after_k = check_k_anonymity(anonymized_df, qi_columns)

    return {
        "k_achieved": result["k_achieved"],
        "generalization_levels": result["levels"],
        "suppressed_records": result["suppressed"],
        "equivalence_classes": result["equivalence_classes"],
        "preview": preview,
        "k_analysis_after": after_k,
    }


@router.get("/reports", response_model=list[PrivacyReportOut])
def list_reports(db: Session = Depends(get_db)):
    return db.query(PrivacyReport).order_by(PrivacyReport.created_at.desc()).all()


@router.get("/reports/{report_id}", response_model=PrivacyReportOut)
def get_report(report_id: int, db: Session = Depends(get_db)):
    report = db.query(PrivacyReport).filter(PrivacyReport.id == report_id).first()
    if not report:
        raise HTTPException(status_code=404, detail="Report not found")
    return report
