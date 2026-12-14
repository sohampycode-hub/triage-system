import asyncio
import sys
import time
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

import pyotp
from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.models.user import User
from app.security.encryption import get_encryptor


async def main(email: str) -> None:
    normalized = email.strip().lower()
    async with AsyncSessionLocal() as db:
        res = await db.execute(select(User).where(User.email == normalized))
        user = res.scalar_one_or_none()
        if not user:
            print(f"User not found in DB: {normalized}")
            return

        secret = getattr(user, "totp_secret", None)
        if not secret and getattr(user, "totp_secret_enc", None):
            secret = get_encryptor().decrypt_text(user.totp_secret_enc)

        if not secret:
            print(
                f"No TOTP secret found for {normalized} "
                f"(mfa_enabled={getattr(user, 'mfa_enabled', None)}, role={getattr(user, 'role', None)})."
            )
            return

        totp = pyotp.TOTP(secret)
        code = totp.now()
        seconds_left = 30 - (int(time.time()) % 30)
        print(f"{code}  (valid for {seconds_left}s)")


if __name__ == "__main__":
    if len(sys.argv) < 2 or not sys.argv[1].strip():
        print("Usage: python scripts\\get_totp.py <user-email>")
        sys.exit(1)
    asyncio.run(main(sys.argv[1]))