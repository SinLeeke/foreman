from dataclasses import dataclass
from typing import TypeAlias

JSON: TypeAlias = None | bool | int | float | str | list["JSON"] | dict[str, "JSON"]


@dataclass(frozen=True)
class Job:
    id: int
    payload: JSON
    state: str
    available_at: int
    token: str | None
    key: str | None = None
    attempts: int = 0
    max_attempts: int = 3
    lease_until: int | None = None
