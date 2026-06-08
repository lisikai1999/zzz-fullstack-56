import os
from pathlib import Path

CONFIG_DIR = Path(__file__).resolve().parent.parent.parent / ".config"
CONFIG_DIR.mkdir(exist_ok=True)

_SECRET_KEY_FILE = CONFIG_DIR / "secret.key"
_FPE_KEY_FILE = CONFIG_DIR / "fpe.key"


def _load_or_create_key(path: Path, length: int) -> bytes:
    if path.exists():
        return path.read_bytes()
    key = os.urandom(length)
    path.write_bytes(key)
    return key


SECRET_KEY = _load_or_create_key(_SECRET_KEY_FILE, 32).hex()
FPE_KEY = _load_or_create_key(_FPE_KEY_FILE, 16)
