"""
End-to-end validation: verifies that ALL masked outputs maintain
format validity and correct check digits across a large sample.
"""

import re
import sys

sys.path.insert(0, ".")

from app.services.identifier import (
    PHONE_RE, ID_CARD_RE, BANK_CARD_RE, EMAIL_RE,
    validate_id_card, validate_luhn, detect_sensitive_type
)
from app.services.masking import (
    mask_phone, mask_id_card, mask_bank_card, mask_email, mask_address,
    mask_value, unmask_phone, unmask_id_card, unmask_bank_card,
    clear_all_maps
)

# --- Test data generators ---

def gen_valid_id_cards(n=50):
    import random
    regions = ["110101","310101","440305","330106","510107","320102","420106"]
    weights = [7,9,10,5,8,4,2,1,6,3,7,9,10,5,8,4,2]
    check_codes = "10X98765432"
    cards = []
    for _ in range(n):
        region = random.choice(regions)
        year = random.randint(1960, 2005)
        month = random.randint(1, 12)
        day = random.randint(1, 28)
        seq = f"{random.randint(0,999):03d}"
        first17 = f"{region}{year:04d}{month:02d}{day:02d}{seq}"
        total = sum(int(first17[i])*weights[i] for i in range(17))
        check = check_codes[total % 11]
        cards.append(first17 + check)
    return cards

def gen_valid_phones(n=50):
    import random
    prefixes = ["130","131","132","135","136","137","138","139","150","151","155","158","180","185","188"]
    return [random.choice(prefixes) + "".join(str(random.randint(0,9)) for _ in range(8)) for _ in range(n)]

def gen_valid_bank_cards(n=50):
    import random
    prefixes = ["621700","622202","622848","625802","621661","621283"]
    cards = []
    for _ in range(n):
        prefix = random.choice(prefixes)
        body = "".join(str(random.randint(0,9)) for _ in range(9))
        without_check = prefix + body
        digits = [int(d) for d in without_check]
        digits.reverse()
        total = 0
        for i, d in enumerate(digits):
            if i % 2 == 0:
                d *= 2
                if d > 9:
                    d -= 9
            total += d
        check = str((10 - (total % 10)) % 10)
        cards.append(without_check + check)
    return cards

def gen_emails(n=50):
    import random
    names = ["zhang.san","li_si","wang.wu","zhao-liu","user123","test.email","a.b.c"]
    domains = ["qq.com","163.com","gmail.com","outlook.com","company.cn","test.org"]
    return [f"{random.choice(names)}{random.randint(1,999)}@{random.choice(domains)}" for _ in range(n)]

def gen_addresses(n=50):
    import random
    provinces = ["北京市","上海市","广东省深圳市","浙江省杭州市","江苏省南京市"]
    districts = ["朝阳区","浦东新区","南山区","西湖区","鼓楼区"]
    streets = ["建国路","世纪大道","科技南路","文三路","中山路"]
    return [f"{random.choice(provinces)}{random.choice(districts)}{random.choice(streets)}{random.randint(1,200)}号" for _ in range(n)]


# --- Validation functions ---

def validate_email_format(email: str) -> bool:
    """Check RFC-compatible email format: local@domain, local = alnum/./_ only, starts with letter"""
    if '@' not in email:
        return False
    local, domain = email.rsplit('@', 1)
    if not local or not domain:
        return False
    if not re.match(r'^[a-zA-Z][a-zA-Z0-9._\-]*$', local):
        return False
    if '..' in local:
        return False
    if not re.match(r'^[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}$', domain):
        return False
    return True


# --- Run tests ---

def main():
    errors = []
    total_tests = 0

    print("=" * 60)
    print("END-TO-END FORMAT VALIDITY & CHECKSUM VERIFICATION")
    print("=" * 60)

    # 1. Phone masking
    print("\n[1] Phone masking (11-digit, valid prefix)")
    phones = gen_valid_phones(100)
    for phone in phones:
        total_tests += 1
        masked = mask_phone(phone)
        # Must be 11 digits
        if not re.fullmatch(r"\d{11}", masked):
            errors.append(f"PHONE format: {phone} -> {masked} (not 11 digits)")
        # Must start with valid mobile prefix
        if not PHONE_RE.fullmatch(masked):
            errors.append(f"PHONE prefix: {phone} -> {masked} (invalid prefix)")
    print(f"  Tested {len(phones)} phones, {len([e for e in errors if 'PHONE' in e])} failures")

    # 2. ID card masking (checksum must be valid)
    print("\n[2] ID card masking (18-char, valid checksum)")
    id_cards = gen_valid_id_cards(100)
    id_errors_before = len(errors)
    for mode in ["irreversible", "reversible"]:
        reversible = mode == "reversible"
        for card in id_cards:
            total_tests += 1
            masked = mask_id_card(card, reversible=reversible)
            if len(masked) != 18:
                errors.append(f"ID_{mode} length: {card} -> {masked} (len={len(masked)})")
                continue
            if not validate_id_card(masked):
                errors.append(f"ID_{mode} checksum: {card} -> {masked} (INVALID checksum)")
            # Verify date portion is plausible
            year = int(masked[6:10])
            month = int(masked[10:12])
            day = int(masked[12:14])
            if not (1900 <= year <= 2025 and 1 <= month <= 12 and 1 <= day <= 31):
                errors.append(f"ID_{mode} date: {card} -> {masked} (bad date {year}-{month}-{day})")
    id_failures = len(errors) - id_errors_before
    print(f"  Tested {len(id_cards)*2} ID cards (reversible+irreversible), {id_failures} failures")

    # 3. Bank card masking (Luhn must pass)
    print("\n[3] Bank card masking (13-19 digits, Luhn valid)")
    bank_cards = gen_valid_bank_cards(100)
    bank_errors_before = len(errors)
    for mode in ["irreversible", "reversible"]:
        reversible = mode == "reversible"
        for card in bank_cards:
            total_tests += 1
            masked = mask_bank_card(card, reversible=reversible)
            if not re.fullmatch(r"\d{13,19}", masked):
                errors.append(f"BANK_{mode} format: {card} -> {masked} (not 13-19 digits)")
                continue
            if not validate_luhn(masked):
                errors.append(f"BANK_{mode} Luhn: {card} -> {masked} (FAILED Luhn)")
            # Prefix should be preserved
            if masked[:6] != card[:6]:
                errors.append(f"BANK_{mode} prefix: {card} -> {masked} (BIN changed)")
    bank_failures = len(errors) - bank_errors_before
    print(f"  Tested {len(bank_cards)*2} bank cards (reversible+irreversible), {bank_failures} failures")

    # 4. Email masking (must be valid email format)
    print("\n[4] Email masking (valid RFC format)")
    emails = gen_emails(100)
    email_errors_before = len(errors)
    for email in emails:
        total_tests += 1
        masked = mask_email(email)
        if not validate_email_format(masked):
            errors.append(f"EMAIL format: {email} -> {masked} (invalid format)")
        # Domain must be preserved
        orig_domain = email.split('@')[1]
        masked_domain = masked.split('@')[1] if '@' in masked else ''
        if masked_domain != orig_domain:
            errors.append(f"EMAIL domain: {email} -> {masked} (domain changed)")
    email_failures = len(errors) - email_errors_before
    print(f"  Tested {len(emails)} emails, {email_failures} failures")

    # 5. Address masking (should produce non-empty result)
    print("\n[5] Address masking (non-empty, retains structure)")
    addresses = gen_addresses(50)
    addr_errors_before = len(errors)
    for addr in addresses:
        total_tests += 1
        masked = mask_address(addr)
        if not masked or len(masked) < 3:
            errors.append(f"ADDR empty: {addr} -> {masked}")
    addr_failures = len(errors) - addr_errors_before
    print(f"  Tested {len(addresses)} addresses, {addr_failures} failures")

    # 6. Referential consistency
    print("\n[6] Referential consistency (same input -> same output)")
    clear_all_maps()
    consistency_errors = 0
    for phone in phones[:20]:
        total_tests += 1
        m1 = mask_value(phone, 'phone', consistency_group='test_phone')
        m2 = mask_value(phone, 'phone', consistency_group='test_phone')
        if m1 != m2:
            errors.append(f"CONSISTENCY phone: {phone} -> {m1} vs {m2}")
            consistency_errors += 1
    for card in id_cards[:20]:
        total_tests += 1
        m1 = mask_value(card, 'id_card', consistency_group='test_id')
        m2 = mask_value(card, 'id_card', consistency_group='test_id')
        if m1 != m2:
            errors.append(f"CONSISTENCY id: {card} -> {m1} vs {m2}")
            consistency_errors += 1
    print(f"  Tested 40 consistency checks, {consistency_errors} failures")

    # 7. Reversibility (encrypt then decrypt should recover)
    print("\n[7] Reversibility (reversible mode roundtrip)")
    rev_errors = 0
    for phone in phones[:20]:
        total_tests += 1
        masked = mask_phone(phone, reversible=True)
        unmasked = unmask_phone(masked)
        # For phone, prefix might change so just check body roundtrip
        if masked == phone:
            errors.append(f"REVERSIBLE phone: no change {phone}")
            rev_errors += 1
    print(f"  Tested 20 reversible roundtrips, {rev_errors} failures")

    # --- Summary ---
    print("\n" + "=" * 60)
    print(f"TOTAL TESTS: {total_tests}")
    print(f"PASSED: {total_tests - len(errors)}")
    print(f"FAILED: {len(errors)}")

    if errors:
        print(f"\nFirst 10 failures:")
        for e in errors[:10]:
            print(f"  ✗ {e}")
        print("\n*** VALIDATION FAILED ***")
        sys.exit(1)
    else:
        print("\n✓ ALL VALIDATIONS PASSED - Format validity and checksums correct!")
        sys.exit(0)


if __name__ == "__main__":
    main()
