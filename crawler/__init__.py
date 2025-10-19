"""Crawler package for retrieving listed company data."""

from importlib import import_module
from typing import Any

__all__ = ["ListedCompany", "ListedCompanyCrawler"]


def __getattr__(name: str) -> Any:
    if name in __all__:
        module = import_module(".listed_company_crawler", __name__)
        return getattr(module, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def __dir__() -> list[str]:
    return sorted(__all__ + list(globals().keys()))
