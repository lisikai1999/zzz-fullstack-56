"""
Synthetic data generator.
Learns column distributions and inter-column correlations from original data,
generates statistically similar synthetic records while preserving:
- Column distributions (numeric: mean/std, categorical: frequency)
- Column correlations (via copula-like approach)
- Foreign key relationships
- Business constraints (e.g., order_date > register_date)
"""

import random
from datetime import datetime, timedelta
from typing import Any, Optional

import numpy as np
import pandas as pd
from scipy import stats


class ColumnProfile:
    def __init__(self, name: str, dtype: str):
        self.name = name
        self.dtype = dtype
        self.null_ratio = 0.0
        self.unique_count = 0
        self.stats: dict[str, Any] = {}

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "dtype": self.dtype,
            "null_ratio": self.null_ratio,
            "unique_count": self.unique_count,
            "stats": self.stats,
        }


def profile_column(series: pd.Series) -> ColumnProfile:
    name = series.name or "unknown"
    profile = ColumnProfile(name, str(series.dtype))
    profile.null_ratio = float(series.isna().mean())
    profile.unique_count = int(series.nunique())

    non_null = series.dropna()
    if len(non_null) == 0:
        return profile

    if pd.api.types.is_numeric_dtype(series):
        profile.dtype = "numeric"
        profile.stats = {
            "mean": float(non_null.mean()),
            "std": float(non_null.std()) if len(non_null) > 1 else 0,
            "min": float(non_null.min()),
            "max": float(non_null.max()),
            "median": float(non_null.median()),
            "q25": float(non_null.quantile(0.25)),
            "q75": float(non_null.quantile(0.75)),
        }
    elif pd.api.types.is_datetime64_any_dtype(series):
        profile.dtype = "datetime"
        ts = non_null.astype(np.int64) / 1e9
        profile.stats = {
            "min_ts": float(ts.min()),
            "max_ts": float(ts.max()),
            "mean_ts": float(ts.mean()),
            "std_ts": float(ts.std()) if len(ts) > 1 else 0,
        }
    else:
        profile.dtype = "categorical"
        value_counts = non_null.value_counts(normalize=True)
        top_n = min(100, len(value_counts))
        profile.stats = {
            "categories": value_counts.head(top_n).to_dict(),
            "cardinality": profile.unique_count,
        }

    return profile


def profile_table(df: pd.DataFrame) -> dict:
    profiles = {}
    for col in df.columns:
        profiles[col] = profile_column(df[col])

    numeric_cols = [c for c, p in profiles.items() if p.dtype == "numeric"]
    correlation_matrix = None
    if len(numeric_cols) >= 2:
        corr = df[numeric_cols].corr(method="spearman")
        correlation_matrix = corr.to_dict()

    return {
        "columns": {name: p.to_dict() for name, p in profiles.items()},
        "correlation": correlation_matrix,
        "row_count": len(df),
    }


def _generate_numeric(profile: ColumnProfile, n: int, rng: np.random.Generator) -> np.ndarray:
    s = profile.stats
    mean = s.get("mean", 0)
    std = s.get("std", 1)
    min_val = s.get("min", mean - 3 * std)
    max_val = s.get("max", mean + 3 * std)

    if std < 1e-10:
        values = np.full(n, mean)
    else:
        values = rng.normal(mean, std, size=n)
        values = np.clip(values, min_val, max_val)

    if all(float(v).is_integer() for v in [min_val, max_val, mean]):
        values = np.round(values).astype(int)

    return values


def _generate_categorical(profile: ColumnProfile, n: int, rng: np.random.Generator) -> np.ndarray:
    categories = profile.stats.get("categories", {})
    if not categories:
        return np.array(["unknown"] * n)

    cats = list(categories.keys())
    probs = np.array(list(categories.values()), dtype=float)
    probs = probs / probs.sum()
    return rng.choice(cats, size=n, p=probs)


def _generate_datetime(profile: ColumnProfile, n: int, rng: np.random.Generator) -> np.ndarray:
    s = profile.stats
    min_ts = s.get("min_ts", 0)
    max_ts = s.get("max_ts", min_ts + 86400 * 365)
    mean_ts = s.get("mean_ts", (min_ts + max_ts) / 2)
    std_ts = s.get("std_ts", (max_ts - min_ts) / 4)

    if std_ts < 1:
        timestamps = np.full(n, mean_ts)
    else:
        timestamps = rng.normal(mean_ts, std_ts, size=n)
        timestamps = np.clip(timestamps, min_ts, max_ts)

    return pd.to_datetime(timestamps, unit="s")


def generate_column(profile: ColumnProfile, n: int, rng: np.random.Generator) -> np.ndarray:
    generators = {
        "numeric": _generate_numeric,
        "categorical": _generate_categorical,
        "datetime": _generate_datetime,
    }

    generator = generators.get(profile.dtype, _generate_categorical)
    values = generator(profile, n, rng)

    if profile.null_ratio > 0:
        null_mask = rng.random(n) < profile.null_ratio
        if profile.dtype == "numeric":
            values = values.astype(float)
            values[null_mask] = np.nan
        else:
            values = np.where(null_mask, None, values)

    return values


def apply_correlations(df: pd.DataFrame, correlation: dict,
                       rng: np.random.Generator) -> pd.DataFrame:
    if not correlation:
        return df

    numeric_cols = [c for c in correlation.keys() if c in df.columns]
    if len(numeric_cols) < 2:
        return df

    target_corr = pd.DataFrame(correlation).loc[numeric_cols, numeric_cols].values

    try:
        eigenvalues = np.linalg.eigvalsh(target_corr)
        if np.any(eigenvalues < -1e-10):
            target_corr = _nearest_positive_definite(target_corr)

        L = np.linalg.cholesky(target_corr)
    except np.linalg.LinAlgError:
        return df

    n = len(df)
    Z = rng.standard_normal((n, len(numeric_cols)))
    correlated = Z @ L.T

    for i, col in enumerate(numeric_cols):
        original = df[col].values.copy()
        ranks = stats.rankdata(correlated[:, i])
        sorted_original = np.sort(original[~np.isnan(original)])
        if len(sorted_original) > 0:
            indices = ((ranks - 1) / len(ranks) * len(sorted_original)).astype(int)
            indices = np.clip(indices, 0, len(sorted_original) - 1)
            non_null_mask = ~pd.isna(df[col])
            df.loc[non_null_mask, col] = sorted_original[indices[non_null_mask]]

    return df


def _nearest_positive_definite(A: np.ndarray) -> np.ndarray:
    B = (A + A.T) / 2
    _, s, V = np.linalg.svd(B)
    H = V.T @ np.diag(s) @ V
    A2 = (B + H) / 2
    A3 = (A2 + A2.T) / 2
    np.fill_diagonal(A3, 1.0)
    return A3


def generate_synthetic_table(df: pd.DataFrame, n: int, seed: int = 42,
                              constraints: Optional[list[dict]] = None) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    table_profile = profile_table(df)
    column_profiles = {}

    for col_name, col_dict in table_profile["columns"].items():
        p = ColumnProfile(col_name, col_dict["dtype"])
        p.null_ratio = col_dict["null_ratio"]
        p.unique_count = col_dict["unique_count"]
        p.stats = col_dict["stats"]
        column_profiles[col_name] = p

    synthetic_data = {}
    for col_name, profile in column_profiles.items():
        synthetic_data[col_name] = generate_column(profile, n, rng)

    result = pd.DataFrame(synthetic_data)

    if table_profile["correlation"]:
        result = apply_correlations(result, table_profile["correlation"], rng)

    if constraints:
        result = apply_constraints(result, constraints)

    return result


def apply_constraints(df: pd.DataFrame, constraints: list[dict]) -> pd.DataFrame:
    for constraint in constraints:
        ctype = constraint.get("type")

        if ctype == "temporal_order":
            col_before = constraint.get("before")
            col_after = constraint.get("after")
            if col_before in df.columns and col_after in df.columns:
                before_vals = pd.to_datetime(df[col_before], errors="coerce")
                after_vals = pd.to_datetime(df[col_after], errors="coerce")
                violations = after_vals < before_vals
                if violations.any():
                    offset = timedelta(hours=random.randint(1, 72))
                    df.loc[violations, col_after] = before_vals[violations] + offset

        elif ctype == "range":
            col = constraint.get("column")
            min_val = constraint.get("min")
            max_val = constraint.get("max")
            if col in df.columns:
                if min_val is not None:
                    df[col] = df[col].clip(lower=min_val)
                if max_val is not None:
                    df[col] = df[col].clip(upper=max_val)

        elif ctype == "not_null":
            col = constraint.get("column")
            if col in df.columns:
                null_mask = df[col].isna()
                if null_mask.any():
                    non_null = df[col].dropna()
                    if len(non_null) > 0:
                        fill_values = non_null.sample(null_mask.sum(), replace=True).values
                        df.loc[null_mask, col] = fill_values

        elif ctype == "unique":
            col = constraint.get("column")
            if col in df.columns:
                seen = set()
                for idx in df.index:
                    val = df.at[idx, col]
                    counter = 0
                    while val in seen and counter < 100:
                        if pd.api.types.is_numeric_dtype(df[col]):
                            val = val + random.randint(1, 1000)
                        else:
                            val = f"{val}_{counter}"
                        counter += 1
                    seen.add(val)
                    df.at[idx, col] = val

        elif ctype == "foreign_key":
            col = constraint.get("column")
            ref_values = constraint.get("ref_values", [])
            if col in df.columns and ref_values:
                df[col] = np.random.choice(ref_values, size=len(df))

    return df


def compare_distributions(original: pd.DataFrame, synthetic: pd.DataFrame) -> dict:
    comparison = {}
    for col in original.columns:
        if col not in synthetic.columns:
            continue

        col_comp: dict[str, Any] = {"column": col}

        if pd.api.types.is_numeric_dtype(original[col]):
            orig_clean = original[col].dropna()
            syn_clean = synthetic[col].dropna()

            col_comp["type"] = "numeric"
            col_comp["original"] = {
                "mean": float(orig_clean.mean()),
                "std": float(orig_clean.std()),
                "min": float(orig_clean.min()),
                "max": float(orig_clean.max()),
            }
            col_comp["synthetic"] = {
                "mean": float(syn_clean.mean()) if len(syn_clean) > 0 else 0,
                "std": float(syn_clean.std()) if len(syn_clean) > 1 else 0,
                "min": float(syn_clean.min()) if len(syn_clean) > 0 else 0,
                "max": float(syn_clean.max()) if len(syn_clean) > 0 else 0,
            }

            if len(orig_clean) > 0 and len(syn_clean) > 0:
                ks_stat, ks_p = stats.ks_2samp(orig_clean, syn_clean)
                col_comp["ks_statistic"] = round(float(ks_stat), 6)
                col_comp["ks_p_value"] = round(float(ks_p), 6)
        else:
            col_comp["type"] = "categorical"
            orig_vc = original[col].value_counts(normalize=True).head(20).to_dict()
            syn_vc = synthetic[col].value_counts(normalize=True).head(20).to_dict()
            col_comp["original_distribution"] = {str(k): v for k, v in orig_vc.items()}
            col_comp["synthetic_distribution"] = {str(k): v for k, v in syn_vc.items()}

        comparison[col] = col_comp

    numeric_cols = [c for c in original.columns
                    if c in synthetic.columns and pd.api.types.is_numeric_dtype(original[c])]
    if len(numeric_cols) >= 2:
        orig_corr = original[numeric_cols].corr(method="spearman").to_dict()
        syn_corr = synthetic[numeric_cols].corr(method="spearman").to_dict()
        comparison["_correlation"] = {
            "original": orig_corr,
            "synthetic": syn_corr,
        }

    return comparison
