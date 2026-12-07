"""Load and validate the 56-entry (@poteto 42 + 14 factory extensions) risk-tiered policy."""

from __future__ import annotations

import tomllib
from dataclasses import dataclass
from importlib import resources
from typing import TYPE_CHECKING, Final

from .models import (
    DEFAULT_AUTONOMY,
    DEFAULT_POLICY_FILENAME,
    EXPECTED_FACTORY_EXTENSIONS,
    EXPECTED_POTETO_ENTRIES,
    EXPECTED_TOTAL_ENTRIES,
    UTF8,
    ApplicabilityRecord,
    CatalogAccounting,
    CatalogSource,
    Disposition,
    GateStage,
    JsonScalar,
    RiskTier,
    ThresholdMap,
)

if TYPE_CHECKING:
    from collections.abc import Mapping
    from pathlib import Path

ALL_RISK_TIERS: Final[tuple[RiskTier, ...]] = tuple(RiskTier)
RISK_TIER_CHOICES: Final[tuple[str, ...]] = tuple(t.value for t in ALL_RISK_TIERS)
DATA_PACKAGE: Final[str] = "factory_gate.data"


@dataclass(frozen=True, slots=True)
class TierConfig:
    """Tier-level governance metadata parsed from [tiers.<tier>]."""

    tier: RiskTier
    description: str
    autonomy: str


@dataclass(frozen=True, slots=True)
class GatePolicy:
    """Validated policy definition for one entry in the 56-entry catalog."""

    gate_id: str
    stage: GateStage
    source: CatalogSource
    gate_type: str
    non_waivable: bool
    tiers: Mapping[RiskTier, Disposition]
    thresholds: ThresholdMap
    rationale: str

    def disposition_for(self, tier: RiskTier) -> Disposition:
        if tier not in self.tiers:
            raise ValueError(f"Gate '{self.gate_id}' missing disposition for tier '{tier.value}'")
        return self.tiers[tier]


@dataclass(frozen=True, slots=True)
class PolicyDocument:
    """Validated policy.toml representation guaranteeing all 56 catalog entries."""

    policy_version: str
    schema_version: str
    tiers: Mapping[RiskTier, TierConfig]
    gates: Mapping[str, GatePolicy]

    def accounting(self, tier: RiskTier) -> CatalogAccounting:
        poteto_count = sum(
            1 for g in self.gates.values() if g.source is CatalogSource.POTETO_DIAGRAM
        )
        ext_count = sum(
            1 for g in self.gates.values() if g.source is CatalogSource.FACTORY_EXTENSION
        )
        req = sum(1 for g in self.gates.values() if g.disposition_for(tier) is Disposition.REQUIRED)
        adv = sum(1 for g in self.gates.values() if g.disposition_for(tier) is Disposition.ADVISORY)
        na = sum(
            1 for g in self.gates.values() if g.disposition_for(tier) is Disposition.NOT_APPLICABLE
        )
        return CatalogAccounting(
            total_entries=len(self.gates),
            poteto_diagram_entries=poteto_count,
            factory_extensions=ext_count,
            required_count=req,
            advisory_count=adv,
            not_applicable_count=na,
        )

    def applicability_records(self, tier: RiskTier) -> list[ApplicabilityRecord]:
        return [
            ApplicabilityRecord(
                gate_id=gate.gate_id,
                stage=gate.stage.value,
                source=gate.source.value,
                disposition=gate.disposition_for(tier).value,
                rationale=gate.rationale,
            )
            for gate_id in sorted(self.gates)
            for gate in (self.gates[gate_id],)
        ]


def _parse_thresholds(raw_thresholds: object) -> ThresholdMap:
    if not isinstance(raw_thresholds, dict):
        return {}
    parsed: ThresholdMap = {}
    for key, value in raw_thresholds.items():
        if isinstance(value, (str, int, float, bool)) or value is None:
            scalar: JsonScalar = value
            parsed[str(key)] = scalar
    return parsed


def _parse_tiers(raw_tiers: object) -> dict[RiskTier, TierConfig]:
    if not isinstance(raw_tiers, dict):
        raise TypeError("policy.toml missing [tiers] table")
    tiers: dict[RiskTier, TierConfig] = {}
    for tier in ALL_RISK_TIERS:
        tier_entry = raw_tiers.get(tier.value)
        if not isinstance(tier_entry, dict):
            raise TypeError(f"policy.toml missing required tier definition: {tier.value}")
        tiers[tier] = TierConfig(
            tier=tier,
            description=str(tier_entry.get("description", "")),
            autonomy=str(tier_entry.get("autonomy", DEFAULT_AUTONOMY)),
        )
    return tiers


def _parse_gate(gate_id: str, cfg: object) -> GatePolicy:
    if not isinstance(cfg, dict):
        raise TypeError(f"Gate '{gate_id}' must be a TOML table")
    try:
        stage = GateStage(str(cfg["stage"]))
    except (KeyError, ValueError) as exc:
        raise ValueError(f"Gate '{gate_id}' has invalid stage") from exc
    try:
        source = CatalogSource(str(cfg["source"]))
    except (KeyError, ValueError) as exc:
        raise ValueError(f"Gate '{gate_id}' has invalid source") from exc

    rationale = str(cfg.get("rationale", "")).strip()
    if not rationale:
        raise ValueError(f"Gate '{gate_id}' must provide a non-empty rationale")

    raw_tier_map = cfg.get("tiers")
    if not isinstance(raw_tier_map, dict):
        raise TypeError(f"Gate '{gate_id}' missing tiers disposition table")

    tier_map: dict[RiskTier, Disposition] = {}
    for tier in ALL_RISK_TIERS:
        raw_disp = raw_tier_map.get(tier.value)
        try:
            tier_map[tier] = Disposition(str(raw_disp))
        except ValueError as exc:
            raise ValueError(
                f"Gate '{gate_id}' has invalid disposition '{raw_disp}' for {tier.value}"
            ) from exc

    return GatePolicy(
        gate_id=gate_id,
        stage=stage,
        source=source,
        gate_type=str(cfg["gate_type"]),
        non_waivable=bool(cfg.get("non_waivable", False)),
        tiers=tier_map,
        thresholds=_parse_thresholds(cfg.get("thresholds")),
        rationale=rationale,
    )


def load_policy_text(text: str) -> PolicyDocument:
    """Parse and strictly validate TOML text against the 56-entry catalog invariant."""
    raw = tomllib.loads(text)
    meta = raw.get("meta")
    if not isinstance(meta, dict):
        raise TypeError("policy.toml missing [meta] table")

    tiers = _parse_tiers(raw.get("tiers"))
    raw_gates = raw.get("gates")
    if not isinstance(raw_gates, dict):
        raise TypeError("policy.toml missing [gates] table")

    gates: dict[str, GatePolicy] = {
        str(gate_id): _parse_gate(str(gate_id), cfg) for gate_id, cfg in raw_gates.items()
    }

    poteto_count = sum(1 for g in gates.values() if g.source is CatalogSource.POTETO_DIAGRAM)
    ext_count = sum(1 for g in gates.values() if g.source is CatalogSource.FACTORY_EXTENSION)
    if poteto_count != EXPECTED_POTETO_ENTRIES or ext_count != EXPECTED_FACTORY_EXTENSIONS:
        raise ValueError(
            f"Policy catalog incomplete: expected {EXPECTED_POTETO_ENTRIES} poteto + "
            f"{EXPECTED_FACTORY_EXTENSIONS} factory extensions ({EXPECTED_TOTAL_ENTRIES} total), "
            f"got {poteto_count} + {ext_count} ({len(gates)} total)"
        )

    return PolicyDocument(
        policy_version=str(meta["policy_version"]),
        schema_version=str(meta["schema_version"]),
        tiers=tiers,
        gates=gates,
    )


def load_bundled_policy() -> PolicyDocument:
    """Load the default 56-entry policy.toml packaged inside the factory-gate wheel."""
    policy_resource = resources.files(DATA_PACKAGE).joinpath(DEFAULT_POLICY_FILENAME)
    return load_policy_text(policy_resource.read_text(encoding=UTF8))


def load_policy(path: Path | None = None, *, project_root: Path | None = None) -> PolicyDocument:
    """Load explicit policy path, project-local policy.toml override, or bundled default."""
    if path is not None:
        return load_policy_text(path.read_text(encoding=UTF8))
    if project_root is not None:
        candidate = project_root / DEFAULT_POLICY_FILENAME
        if candidate.is_file():
            return load_policy_text(candidate.read_text(encoding=UTF8))
    return load_bundled_policy()
