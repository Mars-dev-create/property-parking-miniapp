from typing import Annotated
from uuid import UUID

from fastapi import Header

IdempotencyKey = Annotated[UUID, Header(alias="Idempotency-Key")]
