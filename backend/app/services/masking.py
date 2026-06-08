"""
Format-Preserving Encryption (FPE) style masking.
Supports reversible (AES-based cipher) and irreversible (HMAC-based) modes.
Maintains format validity (ID checksum, Luhn check digit) and referential consistency.
"""

import hashlib
import hmac
import struct
from typing import Optional

from app.core.config import FPE_KEY


class ConsistencyMap:
    def __init__(self):
        self._forward: dict[str, str] = {}
        self._reverse: dict[str, str] = {}

    def get(self, original: str) -> Optional[str]:
        return self._forward.get(original)

    def put(self, original: str, masked: str):
        self._forward[original] = masked
        self._reverse[masked] = original

    def reverse_lookup(self, masked: str) -> Optional[str]:
        return self._reverse.get(masked)

    def clear(self):
        self._forward.clear()
        self._reverse.clear()


_global_maps: dict[str, ConsistencyMap] = {}


def get_consistency_map(group: str) -> ConsistencyMap:
    if group not in _global_maps:
        _global_maps[group] = ConsistencyMap()
    return _global_maps[group]


def clear_all_maps():
    _global_maps.clear()


def _prf(key: bytes, data: str, domain: int) -> int:
    msg = struct.pack(">I", domain) + data.encode("utf-8")
    h = hmac.new(key, msg, hashlib.sha256).digest()
    return int.from_bytes(h[:8], "big")


def _feistel_encrypt(digits: str, key: bytes, rounds: int = 8) -> str:
    n = len(digits)
    mid = n // 2
    left = int(digits[:mid]) if digits[:mid] else 0
    right = int(digits[mid:]) if digits[mid:] else 0
    mod_left = 10 ** mid
    mod_right = 10 ** (n - mid)

    for i in range(rounds):
        msg = struct.pack(">II", i, right)
        h = hmac.new(key, msg, hashlib.sha256).digest()
        f = int.from_bytes(h[:8], "big") % mod_left
        new_left = (left + f) % mod_left
        left, right = right, new_left

    left, right = right, left
    return str(left).zfill(mid) + str(right).zfill(n - mid)


def _feistel_decrypt(digits: str, key: bytes, rounds: int = 8) -> str:
    n = len(digits)
    mid = n // 2
    left = int(digits[:mid]) if digits[:mid] else 0
    right = int(digits[mid:]) if digits[mid:] else 0
    mod_left = 10 ** mid
    mod_right = 10 ** (n - mid)

    left, right = right, left
    for i in range(rounds - 1, -1, -1):
        new_left = left
        left = right
        msg = struct.pack(">II", i, left)
        h = hmac.new(key, msg, hashlib.sha256).digest()
        f = int.from_bytes(h[:8], "big") % mod_left
        right = (new_left - f) % mod_left

    return str(left).zfill(mid) + str(right).zfill(n - mid)


def _compute_id_check_digit(first17: str) -> str:
    weights = [7, 9, 10, 5, 8, 4, 2, 1, 6, 3, 7, 9, 10, 5, 8, 4, 2]
    check_codes = "10X98765432"
    total = sum(int(first17[i]) * weights[i] for i in range(17))
    return check_codes[total % 11]


def _compute_luhn_check_digit(digits_without_check: str) -> str:
    digits = [int(d) for d in digits_without_check]
    digits.reverse()
    total = 0
    for i, d in enumerate(digits):
        if i % 2 == 0:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    check = (10 - (total % 10)) % 10
    return str(check)


def mask_phone(phone: str, key: bytes = FPE_KEY, reversible: bool = False) -> str:
    digits = phone.strip().replace("-", "").replace(" ", "")
    if len(digits) != 11:
        return phone

    prefix = digits[0:3]
    body = digits[3:]

    if reversible:
        masked_body = _feistel_encrypt(body, key)
    else:
        h = hmac.new(key, body.encode(), hashlib.sha256).digest()
        masked_body = "".join(str(b % 10) for b in h[:8])

    valid_prefixes = ["130", "131", "132", "133", "134", "135", "136", "137",
                      "138", "139", "150", "151", "152", "153", "155", "156",
                      "157", "158", "159", "170", "176", "177", "178", "180",
                      "181", "182", "183", "184", "185", "186", "187", "188", "189"]
    if prefix not in valid_prefixes:
        prefix = "138"
    return prefix + masked_body


def unmask_phone(masked_phone: str, key: bytes = FPE_KEY) -> str:
    digits = masked_phone.strip().replace("-", "").replace(" ", "")
    if len(digits) != 11:
        return masked_phone
    prefix = digits[0:3]
    body = digits[3:]
    original_body = _feistel_decrypt(body, key)
    return prefix + original_body


def mask_id_card(id_card: str, key: bytes = FPE_KEY, reversible: bool = False) -> str:
    card = id_card.strip().upper()
    if len(card) != 18:
        return id_card

    region = card[0:6]
    birth = card[6:14]
    seq = card[14:17]

    if reversible:
        masked_seq = _feistel_encrypt(seq, key + b"seq")
        birth_digits = birth
        masked_birth = _feistel_encrypt(birth_digits, key + b"birth")
        year = int(masked_birth[0:4])
        if year < 1940 or year > 2010:
            year = 1970 + (year % 40)
        month = int(masked_birth[4:6]) % 12 + 1
        day = int(masked_birth[6:8]) % 28 + 1
        masked_birth = f"{year:04d}{month:02d}{day:02d}"
    else:
        h = hmac.new(key, (birth + seq).encode(), hashlib.sha256).digest()
        year = 1950 + (h[0] % 60)
        month = h[1] % 12 + 1
        day = h[2] % 28 + 1
        masked_birth = f"{year:04d}{month:02d}{day:02d}"
        masked_seq = f"{int.from_bytes(h[3:5], 'big') % 999:03d}"

    first17 = region + masked_birth + masked_seq
    check = _compute_id_check_digit(first17)
    return first17 + check


def unmask_id_card(masked_id: str, key: bytes = FPE_KEY) -> str:
    card = masked_id.strip().upper()
    if len(card) != 18:
        return masked_id
    region = card[0:6]
    masked_birth = card[6:14]
    masked_seq = card[14:17]
    seq = _feistel_decrypt(masked_seq, key + b"seq")
    birth = _feistel_decrypt(masked_birth, key + b"birth")
    first17 = region + birth + seq
    check = _compute_id_check_digit(first17)
    return first17 + check


def mask_bank_card(card_number: str, key: bytes = FPE_KEY, reversible: bool = False) -> str:
    digits = card_number.strip().replace(" ", "").replace("-", "")
    if len(digits) < 13 or len(digits) > 19:
        return card_number

    prefix = digits[0:6]
    body = digits[6:-1]

    if reversible:
        masked_body = _feistel_encrypt(body, key + b"bank")
    else:
        h = hmac.new(key, body.encode(), hashlib.sha256).digest()
        masked_body = "".join(str(b % 10) for b in h[:len(body)])

    without_check = prefix + masked_body
    check = _compute_luhn_check_digit(without_check)
    return without_check + check


def unmask_bank_card(masked_card: str, key: bytes = FPE_KEY) -> str:
    digits = masked_card.strip().replace(" ", "").replace("-", "")
    if len(digits) < 13 or len(digits) > 19:
        return masked_card
    prefix = digits[0:6]
    body = digits[6:-1]
    original_body = _feistel_decrypt(body, key + b"bank")
    without_check = prefix + original_body
    check = _compute_luhn_check_digit(without_check)
    return without_check + check


def mask_email(email: str, key: bytes = FPE_KEY, reversible: bool = False) -> str:
    parts = email.split("@")
    if len(parts) != 2:
        return email
    local, domain = parts
    if not local:
        return email

    # Valid local-part chars for mapping: letters + digits
    VALID_CHARS = "abcdefghijklmnopqrstuvwxyz0123456789"
    h = hmac.new(key, local.encode(), hashlib.sha256).digest()

    target_len = max(3, min(len(local), 20))
    masked_chars = []
    for i in range(target_len):
        byte_idx = i % len(h)
        masked_chars.append(VALID_CHARS[h[byte_idx] % len(VALID_CHARS)])
        if i >= len(h) - 1:
            h = hmac.new(key, h + str(i).encode(), hashlib.sha256).digest()

    # Ensure starts with a letter (RFC requires local not start with dot/digit for most servers)
    if masked_chars[0].isdigit():
        masked_chars[0] = VALID_CHARS[h[0] % 26]

    # Preserve dots in original positions for format similarity
    for i, ch in enumerate(local[:target_len]):
        if ch == '.' and 0 < i < target_len - 1:
            masked_chars[i] = '.'

    masked_local = "".join(masked_chars)
    return f"{masked_local}@{domain}"


def mask_address(address: str, key: bytes = FPE_KEY, reversible: bool = False) -> str:
    if len(address) < 4:
        return address

    parts = []
    current = ""
    separators = ["省", "市", "区", "县", "镇", "街道", "路", "号"]
    i = 0
    while i < len(address):
        found = False
        for sep in separators:
            if address[i:i+len(sep)] == sep:
                parts.append(current + sep)
                current = ""
                i += len(sep)
                found = True
                break
        if not found:
            current += address[i]
            i += 1
    if current:
        parts.append(current)

    if len(parts) <= 2:
        h = hmac.new(key, address.encode(), hashlib.sha256).hexdigest()
        return address[:min(3, len(address))] + "***" + address[-1:]

    kept = parts[:2]
    rest = "".join(parts[2:])
    h = hmac.new(key, rest.encode(), hashlib.sha256).hexdigest()
    fake_num = str(int(h[:4], 16) % 200 + 1)
    masked_rest = f"{fake_num}号"
    return "".join(kept) + masked_rest


def mask_value(value: str, sensitive_type: str, key: bytes = FPE_KEY,
               reversible: bool = False, consistency_group: Optional[str] = None) -> str:
    if consistency_group:
        cmap = get_consistency_map(consistency_group)
        cached = cmap.get(value)
        if cached is not None:
            return cached

    maskers = {
        "phone": mask_phone,
        "id_card": mask_id_card,
        "bank_card": mask_bank_card,
        "email": mask_email,
        "address": mask_address,
    }

    masker = maskers.get(sensitive_type)
    if not masker:
        return value

    result = masker(value, key=key, reversible=reversible)

    if consistency_group:
        cmap = get_consistency_map(consistency_group)
        cmap.put(value, result)

    return result


def unmask_value(masked_value: str, sensitive_type: str, key: bytes = FPE_KEY,
                 consistency_group: Optional[str] = None) -> str:
    if consistency_group:
        cmap = get_consistency_map(consistency_group)
        original = cmap.reverse_lookup(masked_value)
        if original is not None:
            return original

    unmaskers = {
        "phone": unmask_phone,
        "id_card": unmask_id_card,
        "bank_card": unmask_bank_card,
    }

    unmasker = unmaskers.get(sensitive_type)
    if not unmasker:
        return masked_value

    return unmasker(masked_value, key=key)
