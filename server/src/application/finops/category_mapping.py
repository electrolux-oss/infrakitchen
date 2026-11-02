"""Maps a provider's service name to a cost category, e.g. "Amazon Simple Storage Service" -> "Storage".

The mappings file has the InfraWallet format: ``{category: {provider: [service name or regex, ...]}}``.
A service name is matched exactly first, then against the regexes; unknown services are "Uncategorized".
"""

import json
import logging
import os
import re
from functools import lru_cache

from core.config import Settings

from .constants import CATEGORY_MAPPING_PROVIDER_KEYS, UNCATEGORIZED

logger = logging.getLogger(__name__)

DEFAULT_MAPPINGS_PATH = os.path.join(os.path.dirname(os.path.realpath(__file__)), "category_mappings.json")


class CategoryMapper:
    def __init__(self, mappings: dict[str, dict[str, list[str]]]):
        self.exact: dict[str, dict[str, str]] = {}
        self.patterns: dict[str, list[tuple[re.Pattern[str], str]]] = {}
        for category, providers in mappings.items():
            for provider, services in providers.items():
                provider_key = provider.lower()
                exact = self.exact.setdefault(provider_key, {})
                patterns = self.patterns.setdefault(provider_key, [])
                for service in services:
                    _ = exact.setdefault(service, category)
                    try:
                        patterns.append((re.compile(service, re.IGNORECASE), category))
                    except re.error:
                        logger.warning(f"Invalid category mapping pattern for {provider}: {service!r}")

    def category_for(self, provider: str, service: str) -> str:
        """Category of a service; ``provider`` is the InfraKitchen integration provider."""
        provider_key = CATEGORY_MAPPING_PROVIDER_KEYS.get(provider, provider).lower()
        category = self.exact.get(provider_key, {}).get(service)
        if category is not None:
            return category
        for pattern, pattern_category in self.patterns.get(provider_key, []):
            if pattern.search(service):
                return pattern_category
        return UNCATEGORIZED

    def category_for_any(self, provider: str, *services: str) -> str:
        """Category of the first of ``services`` that has one, e.g. the raw name, then the display name."""
        for service in services:
            if service:
                category = self.category_for(provider, service)
                if category != UNCATEGORIZED:
                    return category
        return UNCATEGORIZED


def load_mappings(path: str) -> dict[str, dict[str, list[str]]]:
    with open(path) as mappings_file:
        mappings = json.load(mappings_file)
    if not isinstance(mappings, dict):
        raise ValueError(f"Category mappings in {path} must be a JSON object")
    return mappings


@lru_cache(maxsize=1)
def get_category_mapper() -> CategoryMapper:
    path = Settings().FINOPS_CATEGORY_MAPPINGS_PATH or DEFAULT_MAPPINGS_PATH
    try:
        return CategoryMapper(load_mappings(path))
    except (OSError, ValueError) as e:
        logger.error(f"Cannot load category mappings from {path}: {e}, using the default ones")
        return CategoryMapper(load_mappings(DEFAULT_MAPPINGS_PATH))
