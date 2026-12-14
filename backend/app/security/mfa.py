import pyotp

from app.core.config import settings


def generate_totp_secret() -> str:
    return pyotp.random_base32()


def build_provisioning_uri(*, email: str, secret: str) -> str:
    totp = pyotp.TOTP(secret)
    return totp.provisioning_uri(name=email, issuer_name=settings.APP_NAME)


def verify_totp_code(*, secret: str, code: str) -> bool:
    cleaned_secret = (secret or "").strip()
    cleaned_code = "".join(ch for ch in (code or "") if ch.isdigit())
    if not cleaned_secret or len(cleaned_code) != 6:
        return False
    totp = pyotp.TOTP(cleaned_secret)
    return bool(totp.verify(cleaned_code, valid_window=1))