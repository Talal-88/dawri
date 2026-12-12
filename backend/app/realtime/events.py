"""Events published when a queue changes. One event per committed change."""

from pydantic import BaseModel, Field

# A waiting customer at this position or closer gets the "almost your turn" alert.
NEAR_POSITION = 3


class CalledInfo(BaseModel):
    ticket_id: int
    code: str
    counter_name: str
    service_id: int


class BranchEvent(BaseModel):
    """Something changed in a branch's queues. Receivers decide what each socket needs."""

    branch_id: int
    service_ids: list[int] = Field(default_factory=list)
    reason: str
    called: CalledInfo | None = None

    @property
    def channel(self) -> str:
        return channel_for(self.branch_id)


def channel_for(branch_id: int) -> str:
    return f"branch:{branch_id}"


CHANNEL_PATTERN = "branch:*"
