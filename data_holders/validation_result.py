"""Validation results shared by domain objects and HTTP adapters."""
from dataclasses import dataclass, field


@dataclass
class ValidationResult:
    errors: dict[str, str] = field(default_factory=dict)

    @property
    def is_valid(self):
        return not self.errors

    def require_valid(self):
        if self.errors:
            raise ValidationError(self.errors)


class ValidationError(ValueError):
    def __init__(self, errors, status=400):
        self.errors = errors
        self.status = status
        super().__init__(next(iter(errors.values())))
