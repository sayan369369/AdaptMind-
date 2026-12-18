"""Create ignored local settings without printing credentials or overwriting values."""
import os
import secrets
from pathlib import Path

from cryptography.fernet import Fernet
from dotenv import dotenv_values, set_key

root = Path(__file__).resolve().parents[1]
path = root / ".env"
if not path.exists():
    path.write_text((root / ".env.example").read_text(), encoding="utf-8")
    os.chmod(path, 0o600)
values = dotenv_values(path)
for key, value in (("CONFIG_ENCRYPTION_KEY", Fernet.generate_key().decode()),
                   ("APP_PASSWORD", secrets.token_urlsafe(24))):
    if not values.get(key):
        set_key(str(path), key, value)
print("Local .env ready. Read APP_PASSWORD there to sign in. Keep this file private.")
