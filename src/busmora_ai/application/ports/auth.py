"""Port and value types for the 60-second internal service JWT (SYS §4.7)."""

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol
from uuid import UUID


class ServiceJwtError(Exception):
    """The bearer token fails a trust requirement. Never contains the token itself."""


@dataclass(frozen=True, slots=True)
class ServiceTokenClaims:
    """Identity and trace carried by a verified service token."""

    workspace_id: UUID
    user_id: UUID
    trace_id: str
    expires_at: datetime


class ServiceJwtVerifier(Protocol):
    def verify(self, token: str) -> ServiceTokenClaims:
        """Return verified claims or raise ``ServiceJwtError``."""
        ...
