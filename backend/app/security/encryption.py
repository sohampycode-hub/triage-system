from dataclasses import dataclass
from typing import Any

from cryptography.fernet import Fernet, InvalidToken

from app.core.config import settings


class EncryptionError(Exception):
    """Raised when encryption configuration or decryption fails."""


@dataclass(frozen=True)
class AbstractedPatientContext:
    """PII-free clinical & operational context passed into DSA/triage logic."""

    patient_token: str
    age_years: int
    existing_conditions: list[str]
    vitals: dict[str, Any]
    wait_minutes: float
    resource_demand_level: int
    arrival_sequence: int


class FieldEncryptor:
    """Authenticated field-level encryption wrapper using Fernet."""

    def __init__(self, key: str) -> None:
        cleaned_key = (key or "").strip()
        if not cleaned_key:
            raise EncryptionError(
                "ENCRYPTION_MASTER_KEY is missing. Generate one using Fernet.generate_key()."
            )
        try:
            self._fernet = Fernet(cleaned_key.encode("utf-8"))
        except Exception as exc:
            raise EncryptionError(
                "ENCRYPTION_MASTER_KEY is invalid. It must be a valid URL-safe base64 32-byte key."
            ) from exc

    def encrypt_text(self, plaintext: str | None) -> str | None:
        if plaintext is None:
            return None
        token_bytes = self._fernet.encrypt(plaintext.encode("utf-8"))
        return token_bytes.decode("utf-8")

    def decrypt_text(self, ciphertext: str | None) -> str | None:
        if ciphertext is None:
            return None
        try:
            plain_bytes = self._fernet.decrypt(ciphertext.encode("utf-8"))
            return plain_bytes.decode("utf-8")
        except InvalidToken as exc:
            raise EncryptionError("Failed to decrypt field: invalid token or wrong key.") from exc


def get_encryptor() -> FieldEncryptor:
    return FieldEncryptor(settings.ENCRYPTION_MASTER_KEY)


def abstract_patient_for_dsa(
    *,
    patient_token: str,
    age_years: int,
    existing_conditions: list[str] | None,
    vitals: dict[str, Any],
    wait_minutes: float,
    resource_demand_level: int,
    arrival_sequence: int,
) -> AbstractedPatientContext:
    """Strips direct PII (name, phone, address, national ID) before DSA processing."""
    conditions = [c.strip() for c in (existing_conditions or []) if c and c.strip()]
    return AbstractedPatientContext(
        patient_token=patient_token,
        age_years=age_years,
        existing_conditions=conditions,
        vitals=dict(vitals),
        wait_minutes=max(0.0, float(wait_minutes)),
        resource_demand_level=max(1, int(resource_demand_level)),
        arrival_sequence=int(arrival_sequence),
    )