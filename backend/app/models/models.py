from sqlalchemy import Column, Integer, String, Text, DateTime, Boolean, JSON, Float
from sqlalchemy.sql import func

from app.core.database import Base


class DataSource(Base):
    __tablename__ = "data_sources"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), nullable=False)
    description = Column(Text, default="")
    connection_string = Column(String(512), nullable=False)
    created_at = Column(DateTime, server_default=func.now())


class ScanResult(Base):
    __tablename__ = "scan_results"

    id = Column(Integer, primary_key=True, index=True)
    source_id = Column(Integer, nullable=False)
    table_name = Column(String(255), nullable=False)
    column_name = Column(String(255), nullable=False)
    sensitive_type = Column(String(50), nullable=False)
    confidence = Column(Float, default=1.0)
    sample_values = Column(JSON, default=list)
    scanned_at = Column(DateTime, server_default=func.now())


class MaskingRule(Base):
    __tablename__ = "masking_rules"

    id = Column(Integer, primary_key=True, index=True)
    source_id = Column(Integer, nullable=False)
    table_name = Column(String(255), nullable=False)
    column_name = Column(String(255), nullable=False)
    sensitive_type = Column(String(50), nullable=False)
    method = Column(String(50), nullable=False, default="irreversible")
    preserve_format = Column(Boolean, default=True)
    referential_group = Column(String(255), default=None)
    created_at = Column(DateTime, server_default=func.now())


class MaskingTask(Base):
    __tablename__ = "masking_tasks"

    id = Column(Integer, primary_key=True, index=True)
    source_id = Column(Integer, nullable=False)
    status = Column(String(50), default="pending")
    config = Column(JSON, default=dict)
    result_summary = Column(JSON, default=dict)
    created_at = Column(DateTime, server_default=func.now())
    completed_at = Column(DateTime, default=None)


class PrivacyReport(Base):
    __tablename__ = "privacy_reports"

    id = Column(Integer, primary_key=True, index=True)
    task_id = Column(Integer, nullable=False)
    k_anonymity = Column(Integer, default=0)
    l_diversity = Column(Integer, default=0)
    reidentification_risk = Column(Float, default=0.0)
    quasi_identifiers = Column(JSON, default=list)
    equivalence_classes = Column(JSON, default=list)
    report_data = Column(JSON, default=dict)
    created_at = Column(DateTime, server_default=func.now())


class SyntheticTask(Base):
    __tablename__ = "synthetic_tasks"

    id = Column(Integer, primary_key=True, index=True)
    source_id = Column(Integer, nullable=False)
    table_name = Column(String(255), nullable=False)
    status = Column(String(50), default="pending")
    row_count = Column(Integer, default=1000)
    config = Column(JSON, default=dict)
    statistics = Column(JSON, default=dict)
    created_at = Column(DateTime, server_default=func.now())
    completed_at = Column(DateTime, default=None)
