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
