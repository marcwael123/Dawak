from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

ListingID = Annotated[int, Field(strict=True, gt=0, le=2**63 - 1)]
Quantity = Annotated[int, Field(strict=True, gt=0, le=2**31 - 1)]
Query = Annotated[str, StringConstraints(strip_whitespace=True, max_length=100, pattern=r"^[^\x00]*$")]
Key = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_-]{16,80}$")]
Price = Annotated[str, StringConstraints(pattern=r"^[0-9]{1,8}(\.[0-9]{1,2})?$")]
HistoryLimit = Annotated[int, Field(strict=True, ge=1, le=20)]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Search(Input):
    query: Query
    area: Query = ""


class Availability(Input):
    listing_id: ListingID


class Reservation(Availability):
    quantity: Quantity
    idempotency_key: Key
    expected_price: Price | None = None


class History(Input):
    limit: HistoryLimit = 10
