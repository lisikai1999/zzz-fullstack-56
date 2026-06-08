"""
Sensitive data identification engine.
Detects phone numbers, ID cards, bank cards, emails, addresses
using regex patterns and validation algorithms (ID checksum, Luhn).
"""

import re
from typing import Optional


PHONE_RE = re.compile(r"1[3-9]\d{9}")
ID_CARD_RE = re.compile(r"[1-9]\d{5}(?:19|20)\d{2}(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])\d{3}[\dXx]")
BANK_CARD_RE = re.compile(r"[3-6]\d{15,18}")
EMAIL_RE = re.compile(r"[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}")
ADDRESS_KEYWORDS = ["省", "市", "区", "县", "镇", "村", "街", "路", "号", "栋", "楼", "室",
                    "大道", "广场", "小区", "公寓"]
ADDRESS_RE = re.compile(r"[一-龥]{2,}(?:省|市|区|县|镇|街道|路|号|弄|栋|楼|室|村)")


def validate_id_card(id_number: str) -> bool:
    if len(id_number) != 18:
        return False
    weights = [7, 9, 10, 5, 8, 4, 2, 1, 6, 3, 7, 9, 10, 5, 8, 4, 2]
    check_codes = "10X98765432"
    try:
        total = sum(int(id_number[i]) * weights[i] for i in range(17))
        expected = check_codes[total % 11]
        return id_number[17].upper() == expected
    except (ValueError, IndexError):
        return False


def validate_luhn(card_number: str) -> bool:
    digits = [int(d) for d in card_number if d.isdigit()]
    if len(digits) < 13:
        return False
    digits.reverse()
    total = 0
    for i, d in enumerate(digits):
        if i % 2 == 1:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return total % 10 == 0


def is_address(text: str) -> bool:
    if not text or len(text) < 6:
        return False
    keyword_count = sum(1 for kw in ADDRESS_KEYWORDS if kw in text)
    return keyword_count >= 2 or bool(ADDRESS_RE.search(text))


def detect_sensitive_type(value: str) -> Optional[str]:
    if not value or not isinstance(value, str):
        return None
    value = value.strip()
    if not value:
        return None

    if EMAIL_RE.fullmatch(value):
        return "email"

    digits_only = re.sub(r"[\s\-]", "", value)

    if PHONE_RE.fullmatch(digits_only):
        return "phone"

    if ID_CARD_RE.fullmatch(digits_only) and validate_id_card(digits_only):
        return "id_card"

    if BANK_CARD_RE.fullmatch(digits_only) and validate_luhn(digits_only):
        return "bank_card"

    if is_address(value):
        return "address"

    return None


def scan_column(values: list[str], column_name: str = "") -> dict:
    type_counts: dict[str, int] = {}
    total = 0
    samples: dict[str, list[str]] = {}

    name_hints = {
        "phone": ["phone", "mobile", "tel", "手机", "电话"],
        "id_card": ["id_card", "id_number", "idcard", "身份证"],
        "bank_card": ["bank_card", "card_no", "银行卡"],
        "email": ["email", "邮箱"],
        "address": ["address", "addr", "地址"],
    }
    hint_type = None
    col_lower = column_name.lower()
    for stype, hints in name_hints.items():
        if any(h in col_lower for h in hints):
            hint_type = stype
            break

    for val in values:
        if not val:
            continue
        total += 1
        detected = detect_sensitive_type(str(val))
        if detected:
            type_counts[detected] = type_counts.get(detected, 0) + 1
            if detected not in samples:
                samples[detected] = []
            if len(samples[detected]) < 5:
                samples[detected].append(str(val))

    if total == 0:
        return {"type": None, "confidence": 0, "samples": []}

    best_type = None
    best_confidence = 0.0

    for stype, count in type_counts.items():
        confidence = count / total
        if confidence > best_confidence:
            best_confidence = confidence
            best_type = stype

    if hint_type and hint_type in type_counts:
        hint_confidence = type_counts[hint_type] / total
        if hint_confidence > 0.1:
            best_type = hint_type
            best_confidence = min(hint_confidence + 0.2, 1.0)

    if best_confidence < 0.3:
        best_type = None
        best_confidence = 0.0

    return {
        "type": best_type,
        "confidence": round(best_confidence, 3),
        "samples": samples.get(best_type, []) if best_type else [],
    }
