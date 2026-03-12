"""Connector-specific transformer"""

from typing import Any, Dict


class ConnectorTransformer:
    """Transformer for connector-specific data"""

    def transform(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """Transform connector data to OCSF format"""
        return {
            "category": "network_activity",
            "class": "network_activity",
            "type_id": 1,
            "type_name": "Network Activity",
            "severity": "informational",
            "data": data,
        }
