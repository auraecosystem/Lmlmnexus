"""In-memory capability registry; persistence is intentionally a later adapter."""

from __future__ import annotations

from .models import Capability, CapabilityStatus


class CapabilityError(ValueError):
    """Raised when a capability declaration is invalid or unavailable."""


class CapabilityRegistry:
    def __init__(self) -> None:
        self._capabilities: dict[str, Capability] = {}

    def register(self, capability: Capability) -> None:
        if not capability.id.strip() or not capability.version.strip():
            raise CapabilityError("Capability id and version are required")
        if capability.id in self._capabilities:
            raise CapabilityError(f"Capability already registered: {capability.id}")
        if not capability.input_schema.strip() or not capability.output_schema.strip():
            raise CapabilityError("Input and output schema references are required")
        self._capabilities[capability.id] = capability

    def get(self, capability_id: str) -> Capability:
        try:
            return self._capabilities[capability_id]
        except KeyError as exc:
            raise CapabilityError(f"Unknown capability: {capability_id}") from exc

    def resolve(self, capability_id: str) -> Capability:
        capability = self.get(capability_id)
        if capability.status is not CapabilityStatus.ENABLED or not capability.healthy:
            raise CapabilityError(f"Capability is not enabled and healthy: {capability_id}")
        return capability

    def list(self, *, domain: str | None = None) -> tuple[Capability, ...]:
        items = self._capabilities.values()
        if domain is not None:
            items = (item for item in items if item.domain == domain)
        return tuple(sorted(items, key=lambda item: (item.id, item.version)))
