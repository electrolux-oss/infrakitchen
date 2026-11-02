import logging
import re
from abc import ABC, abstractmethod
from dataclasses import replace
from datetime import date
from typing import ClassVar

from pydantic import BaseModel

from application.integrations.model import IntegrationDTO
from core.custom_entity_log_controller import EntityLogger

from ..category_mapping import CategoryMapper, get_category_mapper
from ..cost_items.schema import CostRow


class CostClient[SettingsT: BaseModel](ABC):
    """Fetches the costs of one cost source from its provider's billing API.

    Subclasses implement ``fetch_rows``; ``collect`` applies what is common to every provider:
    the account filters of the source, dropping zero costs and setting the category.
    A subclass is the single place a provider is registered, see ``clients.COST_CLIENTS``.
    """

    provider: ClassVar[str]
    # the cost source's provider specific settings
    settings_model: ClassVar[type[BaseModel]]
    # months of history fetched by the first sync
    default_backfill_months: ClassVar[int] = 12

    def __init__(
        self,
        integration: IntegrationDTO,
        settings: SettingsT,
        environment_variables: dict[str, str],
        logger: EntityLogger | logging.Logger,
        account_include: list[str] | None = None,
        account_exclude: list[str] | None = None,
        category_mapper: CategoryMapper | None = None,
    ):
        self.integration: IntegrationDTO = integration
        self.settings: SettingsT = settings
        self.env: dict[str, str] = environment_variables
        self.logger: EntityLogger | logging.Logger = logger
        self.account_include: list[re.Pattern[str]] = [re.compile(p) for p in account_include or []]
        self.account_exclude: list[re.Pattern[str]] = [re.compile(p) for p in account_exclude or []]
        self.category_mapper: CategoryMapper = category_mapper or get_category_mapper()

    @abstractmethod
    async def fetch_rows(self, start: date, end: date) -> list[CostRow]:
        """Costs with ``start <= usage_date < end``, the category may be left empty."""

    async def collect(self, start: date, end: date) -> list[CostRow]:
        return self.postprocess(await self.fetch_rows(start, end))

    def postprocess(self, rows: list[CostRow]) -> list[CostRow]:
        result: list[CostRow] = []
        for row in rows:
            if row.cost == 0 or not self.account_allowed(row.account_id, row.account_name):
                continue
            if not row.category:
                category = self.category_mapper.category_for_any(row.provider, row.raw_service, row.service)
                row = replace(row, category=category)
            result.append(row)
        return result

    def account_allowed(self, account_id: str, account_name: str) -> bool:
        def matches(patterns: list[re.Pattern[str]]) -> bool:
            return any(p.search(account_id) or p.search(account_name) for p in patterns)

        if self.account_include and not matches(self.account_include):
            return False
        return not (self.account_exclude and matches(self.account_exclude))
