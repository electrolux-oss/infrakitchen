from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from ..constants import DEFAULT_CURRENCY


@dataclass(frozen=True)
class CostRow:
    """One provider cost line for a day, the normalized output of every cost client."""

    provider: str
    account_id: str
    account_name: str
    service: str
    usage_date: date
    cost: Decimal
    # set from the category mappings by the client base class unless the provider has a fixed category
    category: str = ""
    currency: str = DEFAULT_CURRENCY
    # service name as the provider reports it, used for the category lookup when the
    # stored service name is shortened; not stored
    raw_service: str = ""
