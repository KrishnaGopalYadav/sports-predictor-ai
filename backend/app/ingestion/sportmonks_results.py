"""Sportmonks completed match scorecard normalization and detail fetchers."""
import urllib.parse
from typing import Any

from app.ingestion.sportmonks import (
    ProviderError, SportmonksClient, _items, _object, _overs_to_balls, _number,
)


