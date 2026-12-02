"""Adapters de données. Chaque adapter renvoie données + métadonnées et respecte as_of."""

from .base import AdapterMetadata, AdapterResult, DataAdapter, build_adapter, registered_adapters

__all__ = ["AdapterMetadata", "AdapterResult", "DataAdapter", "build_adapter", "registered_adapters"]
