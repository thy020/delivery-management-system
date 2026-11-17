"""Explicit, configurable postcode coverage rather than all of Victoria."""
from dataclasses import dataclass


# Initial inner-Melbourne coverage, not a complete Greater Melbourne boundary.
# Configure the business's full approved list before wider operation.
DEFAULT_POSTCODES = frozenset(
    (
        "3000 3002 3003 3004 3006 3008 3011 3031 3051 3052 3053 3054 3055 3056 3065 3066 3067 3068 "
        "3070 3071 3072 3101 3121 3122 3123 3141 3142 3143 3144 3181 3182 3183 3184 3205 3206 3207"
    ).split()
)


@dataclass(frozen=True)
class ServiceArea:
    postcodes: frozenset[str]
    state: str = "VIC"

    def serves(self, address):
        return address.state == self.state and address.postcode in self.postcodes

    def validate(self, address, prefix, errors):
        if not self.serves(address):
            errors.setdefault(f"{prefix}_postcode", "This address is outside the configured delivery service area.")
