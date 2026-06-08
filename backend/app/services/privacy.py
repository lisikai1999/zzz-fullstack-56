"""
K-Anonymity, L-Diversity, and re-identification risk computation.
Implements generalization/suppression for quasi-identifiers.
"""

import math
from collections import Counter
from typing import Any

import pandas as pd


def generalize_age(age: int, level: int = 1) -> str:
    if level <= 0:
        return str(age)
    interval = 5 * level
    lower = (age // interval) * interval
    upper = lower + interval - 1
    return f"{lower}-{upper}"


def generalize_zipcode(zipcode: str, level: int = 1) -> str:
    if level <= 0:
        return zipcode
    keep = max(1, len(zipcode) - level)
    return zipcode[:keep] + "*" * (len(zipcode) - keep)


def generalize_gender(gender: str, level: int = 1) -> str:
    if level <= 0:
        return gender
    return "*"


def generalize_date(date_str: str, level: int = 1) -> str:
    if level <= 0:
        return date_str
    parts = date_str.replace("/", "-").split("-")
    if len(parts) != 3:
        return date_str if level < 3 else "*"
    year, month, day = parts[0], parts[1], parts[2]
    if level == 1:
        return f"{year}-{month}-**"
    elif level == 2:
        return f"{year}-**-**"
    elif level == 3:
        decade = (int(year) // 10) * 10
        return f"{decade}s"
    else:
        return "*"


def generalize_income(income: int, level: int = 1) -> str:
    if level <= 0:
        return str(income)
    interval = 10000 * level
    lower = (income // interval) * interval
    upper = lower + interval - 1
    return f"{lower}-{upper}"


def generalize_education(edu: str, level: int = 1) -> str:
    if level <= 0:
        return edu

    higher = {"博士", "硕士", "MBA", "EMBA", "PhD", "Master"}
    bachelor = {"本科", "学士", "Bachelor"}
    college = {"大专", "专科", "高职", "Associate"}
    high_school = {"高中", "中专", "职高", "技校"}

    if level == 1:
        if edu in higher:
            return "研究生及以上"
        if edu in bachelor:
            return "本科"
        if edu in college:
            return "大专"
        if edu in high_school:
            return "高中/中专"
        return "其他"
    return "*"


def generalize_region(region: str, level: int = 1) -> str:
    if level <= 0:
        return region
    if level == 1:
        for suffix in ["区", "县", "镇"]:
            idx = region.rfind(suffix)
            if idx > 0:
                return region[:idx + len(suffix)]
        return region
    if level == 2:
        for suffix in ["市"]:
            idx = region.find(suffix)
            if idx > 0:
                return region[:idx + len(suffix)]
        return region[:3] + "**" if len(region) > 3 else region
    if level >= 3:
        for suffix in ["省"]:
            idx = region.find(suffix)
            if idx > 0:
                return region[:idx + len(suffix)]
        return region[:2] + "**" if len(region) > 2 else "*"
    return "*"


def generalize_nationality(nat: str, level: int = 1) -> str:
    if level <= 0:
        return nat
    east_asian = {"中国", "日本", "韩国", "朝鲜", "蒙古"}
    se_asian = {"越南", "泰国", "缅甸", "马来西亚", "新加坡", "印尼", "菲律宾"}
    if level == 1:
        if nat in east_asian:
            return "东亚"
        if nat in se_asian:
            return "东南亚"
        return "其他"
    return "*"


GENERALIZERS = {
    "age": generalize_age,
    "zipcode": generalize_zipcode,
    "postal_code": generalize_zipcode,
    "gender": generalize_gender,
    "date": generalize_date,
    "birthday": generalize_date,
    "income": generalize_income,
    "salary": generalize_income,
    "education": generalize_education,
    "region": generalize_region,
    "city": generalize_region,
    "nationality": generalize_nationality,
}


def generalize_value(value: Any, column_type: str, level: int) -> str:
    generalizer = GENERALIZERS.get(column_type)
    if generalizer:
        if column_type in ("age", "income", "salary"):
            try:
                return generalizer(int(float(value)), level)
            except (ValueError, TypeError):
                return str(value)
        return generalizer(str(value), level)
    return str(value)


def compute_equivalence_classes(df: pd.DataFrame, quasi_identifiers: list[str]) -> list[list[int]]:
    if not quasi_identifiers:
        return [list(df.index)]
    groups = df.groupby(quasi_identifiers, sort=False)
    return [list(indices) for indices in groups.groups.values()]


def check_k_anonymity(df: pd.DataFrame, quasi_identifiers: list[str]) -> dict:
    if df.empty or not quasi_identifiers:
        return {"k": 0, "satisfied": False, "min_class_size": 0, "equivalence_classes": 0}

    qi_cols = [c for c in quasi_identifiers if c in df.columns]
    if not qi_cols:
        return {"k": len(df), "satisfied": True, "min_class_size": len(df), "equivalence_classes": 1}

    groups = df.groupby(qi_cols, sort=False)
    class_sizes = groups.size()
    min_size = int(class_sizes.min()) if len(class_sizes) > 0 else 0
    num_classes = len(class_sizes)

    size_distribution = Counter(class_sizes.values)

    return {
        "k": min_size,
        "satisfied": min_size > 0,
        "min_class_size": min_size,
        "max_class_size": int(class_sizes.max()) if len(class_sizes) > 0 else 0,
        "avg_class_size": round(float(class_sizes.mean()), 2) if len(class_sizes) > 0 else 0,
        "equivalence_classes": num_classes,
        "size_distribution": {int(k): int(v) for k, v in size_distribution.items()},
    }


def check_l_diversity(df: pd.DataFrame, quasi_identifiers: list[str],
                      sensitive_column: str) -> dict:
    if df.empty or sensitive_column not in df.columns:
        return {"l": 0, "satisfied": False}

    qi_cols = [c for c in quasi_identifiers if c in df.columns]
    if not qi_cols:
        unique = df[sensitive_column].nunique()
        return {"l": unique, "satisfied": unique > 1, "min_diversity": unique}

    groups = df.groupby(qi_cols, sort=False)
    min_diversity = float("inf")
    diversities = []

    for _, group in groups:
        diversity = group[sensitive_column].nunique()
        diversities.append(diversity)
        min_diversity = min(min_diversity, diversity)

    if min_diversity == float("inf"):
        min_diversity = 0

    return {
        "l": int(min_diversity),
        "satisfied": min_diversity > 1,
        "min_diversity": int(min_diversity),
        "max_diversity": max(diversities) if diversities else 0,
        "avg_diversity": round(sum(diversities) / len(diversities), 2) if diversities else 0,
    }


def compute_reidentification_risk(df: pd.DataFrame, quasi_identifiers: list[str]) -> dict:
    if df.empty or not quasi_identifiers:
        return {"max_risk": 0, "avg_risk": 0, "records_at_risk": 0}

    qi_cols = [c for c in quasi_identifiers if c in df.columns]
    if not qi_cols:
        risk = 1.0 / len(df)
        return {"max_risk": risk, "avg_risk": risk, "records_at_risk": 0, "risk_threshold": 0.05}

    groups = df.groupby(qi_cols, sort=False)
    class_sizes = groups.size()

    risks = 1.0 / class_sizes
    max_risk = float(risks.max())
    avg_risk = float(risks.mean())

    threshold = 0.05
    high_risk_classes = risks[risks > threshold]
    records_at_risk = sum(class_sizes[high_risk_classes.index])

    risk_histogram = {}
    for r in risks:
        bucket = round(r, 2)
        risk_histogram[bucket] = risk_histogram.get(bucket, 0) + 1

    return {
        "max_risk": round(max_risk, 6),
        "avg_risk": round(avg_risk, 6),
        "records_at_risk": int(records_at_risk),
        "total_records": len(df),
        "risk_threshold": threshold,
        "pct_at_risk": round(records_at_risk / len(df) * 100, 2) if len(df) > 0 else 0,
        "prosecutor_risk": round(max_risk, 6),
        "journalist_risk": round(1.0 / len(df) * max_risk * len(class_sizes), 6),
    }


def apply_k_anonymity(df: pd.DataFrame, quasi_identifiers: list[dict],
                       target_k: int = 5, max_suppression_pct: float = 0.1) -> dict:
    """
    Apply generalization to achieve target k-anonymity.
    quasi_identifiers: [{"column": "age", "type": "age"}, ...]
    """
    result_df = df.copy()
    qi_columns = [qi["column"] for qi in quasi_identifiers if qi["column"] in df.columns]

    if not qi_columns:
        return {"data": result_df, "k_achieved": len(df), "levels": {}, "suppressed": 0}

    levels = {qi["column"]: 0 for qi in quasi_identifiers}

    for iteration in range(10):
        k_result = check_k_anonymity(result_df, qi_columns)
        if k_result["k"] >= target_k:
            break

        min_class_col = None
        min_improvement = float("inf")

        for qi in quasi_identifiers:
            col = qi["column"]
            if col not in result_df.columns:
                continue
            if levels[col] >= 5:
                continue

            test_df = result_df.copy()
            new_level = levels[col] + 1
            test_df[col] = test_df[col].apply(
                lambda v, t=qi["type"], l=new_level: generalize_value(v, t, l)
            )
            test_k = check_k_anonymity(test_df, qi_columns)
            if test_k["equivalence_classes"] < min_improvement:
                min_improvement = test_k["equivalence_classes"]
                min_class_col = qi

        if min_class_col is None:
            break

        col = min_class_col["column"]
        levels[col] += 1
        result_df[col] = result_df[col].apply(
            lambda v, t=min_class_col["type"], l=levels[col]: generalize_value(v, t, l)
        )

    k_final = check_k_anonymity(result_df, qi_columns)
    suppressed = 0

    if k_final["k"] < target_k:
        groups = result_df.groupby(qi_columns, sort=False)
        small_groups = groups.filter(lambda x: len(x) < target_k)
        max_suppress = int(len(df) * max_suppression_pct)

        if len(small_groups) <= max_suppress:
            result_df = result_df.drop(small_groups.index)
            suppressed = len(small_groups)

    k_achieved = check_k_anonymity(result_df, qi_columns)

    return {
        "data": result_df,
        "k_achieved": k_achieved["k"],
        "levels": levels,
        "suppressed": suppressed,
        "equivalence_classes": k_achieved["equivalence_classes"],
    }
