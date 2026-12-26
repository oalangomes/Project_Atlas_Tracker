"""Frozen edition scope and availability rules for Atlas Intelligence."""
from dataclasses import asdict, dataclass
from datetime import date, datetime


VERSION = "atlas-intelligence-context/v1"


def instant(value):
    parsed = datetime.fromisoformat(value)
    if parsed.utcoffset() is None:
        raise ValueError("timezone_required")
    return parsed


@dataclass(frozen=True)
class Cut:
    workspace: str
    career_id: int
    club: int
    season_index: int
    snapshot_id: int
    career_date: str
    import_sequence: int
    source_hash: str
    imported_at: str
    data_revision: str

    @classmethod
    def read(cls, workspace, row, revision):
        return cls(workspace, row["career_id"], row["managed_team_ea_id"], row["season_index"],
                   row["id"], row["career_date"], row["import_sequence"], row["content_hash"],
                   row["imported_at"], revision)

    @property
    def scope(self):
        return self.workspace, self.career_id, self.club, self.season_index

    @property
    def order(self):
        return self.import_sequence, self.snapshot_id


@dataclass(frozen=True)
class EditionContext:
    cut: Cut
    from_date: str
    through_date: str
    entities: tuple[str, ...]
    mode: str = "current"
    decision_date: str | None = None
    known_at: str | None = None
    outcome: Cut | None = None
    cut_evidence: str | None = None

    def __post_init__(self):
        decision = self.decision_date or self.cut.career_date
        for value in (self.from_date, self.through_date, decision):
            if date.fromisoformat(value).isoformat() != value:
                raise ValueError("invalid_period")
        if not self.from_date <= self.through_date <= decision:
            raise ValueError("invalid_period")
        if self.mode == "current":
            if self.outcome is not None or self.known_at is not None or self.decision_date is not None:
                raise ValueError("invalid_current_context")
            return
        if self.mode not in ("historical", "retrospective"):
            raise ValueError("invalid_temporal_mode")
        if (not self.decision_date or not self.known_at or not self.cut_evidence
                or self.cut.career_date > decision or instant(self.cut.imported_at) > instant(self.known_at)):
            raise ValueError("original_cut_unproven")
        if self.mode == "retrospective":
            if (self.outcome is None or self.outcome.scope != self.cut.scope
                    or self.outcome.order <= self.cut.order or self.outcome.career_date < decision
                    or instant(self.outcome.imported_at) <= instant(self.known_at)):
                raise ValueError("invalid_outcome_cut")
        elif self.outcome is not None:
            raise ValueError("unexpected_outcome_cut")

    def refusal(self, source, *, kind, event_date, available_at, entity=None, side=None):
        """Evaluate the source's own cut and availability, independent of report filters."""
        if self.mode == "retrospective" and side not in ("original", "outcome"):
            return "retrospective_side_required"
        if self.mode != "retrospective" and side is not None:
            return "unexpected_retrospective_side"
        outcome = side == "outcome"
        limit = self.outcome if outcome else self.cut
        if (source.scope != limit.scope or (entity is not None and entity not in self.entities)):
            return "scope_mismatch"
        game_date = limit.career_date if outcome else self.decision_date or limit.career_date
        if source.order > limit.order or source.career_date > game_date:
            return "later_source_cut"
        if source.order == limit.order and (source.source_hash, source.data_revision) != (
                limit.source_hash, limit.data_revision):
            return "revision_mismatch"
        cutoff = limit.imported_at if outcome else self.known_at
        if cutoff:
            if not available_at:
                return "availability_unproven"
            if max(instant(available_at), instant(source.imported_at)) > instant(cutoff):
                return "later_availability"
        if not event_date:
            return "event_date_unproven"
        if kind != "schedule" and event_date > game_date:
            return "later_event"
        return None

    def record(self):
        return asdict(self) | {"entities": list(self.entities)}
