"""Data validation utilities"""

from typing import Any, Dict

from pydantic import BaseModel


class BaseValidator(BaseModel):
    """Base validator for connector data"""

    @classmethod
    def validate_payload(cls, payload: Dict[str, Any]) -> bool:
        """Validate incoming payload"""
        try:
            cls(**payload)
            return True
        except Exception:
            return False
