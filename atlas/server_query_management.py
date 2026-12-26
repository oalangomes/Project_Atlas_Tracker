from __future__ import annotations

import json
import re
import sqlite3
from collections import Counter
from datetime import date, datetime
from pathlib import Path
from statistics import median
from typing import Any

from .media_utils import competition_name_key, season_start_from_date
from .player_attributes import recorded_attributes
from .player_identity import player_identities
from .server_query_analysis import AnalysisQueryMixin
from .sporting_query_facts import QueryError, capped, fact, page, period, snapshot
from .youth_trajectory import academy_journey, professional_appearances
from .server_utils import (
    age_on_date, aggregate_standings, annotate_knockout_progress, as_int, clean_raw,
    competition_format_info, contract_role_label, fixture_group_value, parse_fc_date,
    parse_raw, player_age_data, rows_to_dicts, subtract_months,
)

def recorded_contract(conn, cut, args, offset, size):
    """Read imported contract fields after the host admits private financial data."""
    player = args["player_id"]
    profile = conn.execute("""SELECT display_name FROM player_states
        WHERE snapshot_id=? AND ea_player_id=?""", (cut["id"], player)).fetchone()
    identity = player_identities(conn, cut, [player]).get(player) if profile is not None else None
    if identity is None:
        raise QueryError("entity_not_found")
    contract = conn.execute("""SELECT c.team_ea_id team_id,c.wage,c.duration_months,c.contract_status,p.contract_valid_until
        FROM contract_states c JOIN player_states p ON p.snapshot_id=c.snapshot_id AND p.ea_player_id=c.player_ea_id
        AND p.team_ea_id=c.team_ea_id WHERE c.snapshot_id=? AND c.player_ea_id=?""", (cut["id"], player)).fetchone()
    if contract is None:
        return [], {"unavailable": True}, ["contract_observation_unavailable"]
    values = dict(contract) | {"player_id": player, "display_name": profile["display_name"], "identity": identity.public()}
    items = [fact(player, values, "player.recorded_contract", snapshot(cut))]
    return items[offset:offset + size + 1], {}, [
        "wage_is_the_recorded_field_currency_and_periodicity_not_asserted", "market_value_not_inferred",
    ]


def squad_wage_coverage(conn, cut, args, offset, size):
    """Count imported wage coverage after the host admits private financial data."""
    team = args.get("team_id", cut["managed_team_ea_id"])
    if team is None:
        return [], {"unavailable": True}, ["managed_team_missing"]
    row = conn.execute("""SELECT count(*) eligible,count(c.wage) known
        FROM roster_states r LEFT JOIN contract_states c ON r.snapshot_id=c.snapshot_id
        AND r.player_ea_id=c.player_ea_id AND r.team_ea_id=c.team_ea_id
        WHERE r.snapshot_id=? AND r.team_ea_id=?""", (cut["id"], team)).fetchone()
    quality = {"registered_players": row["eligible"], "observed_wages": row["known"]}
    if not row["eligible"]:
        return [], quality, []
    values = {"team_id": team, "wage_total": None, "currency": None, "periodicity": None, **quality}
    items = [fact(team, values, "squad.wage_coverage", snapshot(cut), kind="deterministic_calculation",
                  denominator=quality, coverage="partial")]
    return items[offset:offset + size + 1], quality, ["currency_and_periodicity_not_verified_for_aggregation"]


def observed_transfer_history(conn, cut, args, offset, size):
    """Limit event history to the current incarnation and verifiable source cuts."""
    player = args["player_id"]
    identity = player_identities(conn, cut, [player]).get(player)
    if identity is None:
        raise QueryError("entity_not_found")
    first, last = period(args, cut)
    raw = capped(conn.execute("""WITH eligible_events AS (
        SELECT *, CASE WHEN json_valid(facts_json) THEN json_extract(facts_json,'$.snapshot_id') END source_id,
                  CASE WHEN json_valid(facts_json) THEN json_extract(facts_json,'$.transfer_snapshot_id') END movement_id
        FROM transfer_market_events WHERE player_ea_id=? AND career_id=? AND source<>'manual'
    ) SELECT e.public_id,e.event_type,e.from_team_ea_id,e.to_team_ea_id,
        e.detected_date,e.effective_date,e.effective_date_earliest,e.effective_date_latest,e.source,e.confidence,
        s.id source_snapshot_id,s.content_hash
        FROM eligible_events e JOIN snapshots s ON s.id=coalesce(e.source_id,e.movement_id)
        LEFT JOIN snapshots t ON t.id=e.movement_id
        WHERE s.career_id=e.career_id AND (e.movement_id IS NULL OR
              (t.career_id=e.career_id AND (t.import_sequence,t.id)<=(s.import_sequence,s.id) AND t.career_date<=?))
        AND (s.import_sequence,s.id)<=(?,?) AND s.career_date<=? AND e.detected_date BETWEEN ? AND ?
        AND (e.effective_date IS NULL OR e.effective_date<=?)
        ORDER BY e.detected_date DESC,e.id DESC""",
        (player, cut["career_id"], cut["career_date"], cut["import_sequence"], cut["id"],
         cut["career_date"], first, last, last)))
    rows = [row for row in raw if identity.includes(row["source_snapshot_id"])]

    def project(row):
        values = {key: row[key] for key in row.keys() if key not in {"source_snapshot_id", "content_hash"}}
        return fact(row["public_id"], values | {"player_id": player, "identity": identity.public()},
                    "player.transfer_event",
                    {"kind": "transfer_event", "public_id": row["public_id"], "snapshot_id": row["source_snapshot_id"],
                     "content_sha256": row["content_hash"]},
                    kind="observed" if row["source"] == "fc26_save_transfer_fee" else "inference")

    return page(iter(rows[offset:]), project, size), {"dated_events_with_snapshot": len(rows)}, [
        "events_without_a_verifiable_source_snapshot_are_excluded", "fee_fields_not_included",
    ]


def observed_loans(conn, cut, args, offset, size):
    """Project observed loans without borrowing owner-only notes or fees."""
    events = AnalysisQueryMixin()._season_loan_events(
        conn, cut["career_id"], cut["season_index"], player_id=args.get("player_id"),
        team_id=args.get("team_id"), as_of_sequence=cut["import_sequence"], include_manual=False,
        as_of_snapshot=cut["id"], as_of_date=cut["career_date"], identity_cut=cut,
    )

    def project(row):
        value = dict(row)
        source = snapshot(cut) | {
            "observed_snapshot_id": row["sourceSnapshotId"],
            "last_observed_snapshot_id": value.pop("lastObservedSnapshotId"),
            "loan_end_date_snapshot_id": value.pop("loanEndDateSnapshotId", None),
        }
        return fact(row["eventKey"], value, "player.observed_loan", source)

    return page(iter(events[offset:]), project, size), {"observed_loans": len(events)}, [
        "loan_end_date_does_not_prove_return", "manual_observations_excluded",
        "loan_observations_require_current_player_identity",
    ]


def observed_youth(conn, cut, args, offset, size):
    """Read registered attributes and observed academy-to-senior evidence."""
    section = args.get("section", "registrations")
    if section not in {"registrations", "attributes", "development"}:
        raise QueryError("invalid_arguments")
    player_id = args.get("player_id")
    rows = list(conn.execute("""SELECT player_ea_id,display_name,overall,potential,primary_position,raw_json
        FROM youth_player_states WHERE snapshot_id=? AND player_ea_id=coalesce(?,player_ea_id)
        ORDER BY player_ea_id LIMIT ? OFFSET ?""", (cut["id"], player_id, size + 1, offset)))
    identities = player_identities(conn, cut, [row["player_ea_id"] for row in rows]) if (
        section == "development" or player_id is not None) else {}
    if section == "development" and player_id is not None and not rows and offset == 0:
        identities = player_identities(conn, cut, [player_id])
        player = conn.execute("""SELECT ea_player_id player_ea_id,display_name,overall,potential,primary_position,raw_json
            FROM player_states WHERE snapshot_id=? AND ea_player_id=?""", (cut["id"], player_id)).fetchone()
        if player is not None and player_id in identities:
            journey = academy_journey(conn, cut, dict(player) | {"ea_player_id": player_id}, identities[player_id])
            if journey is not None:
                value = {"player_id": player_id, "display_name": player["display_name"],
                         "identity": identities[player_id].public(), "journey": journey,
                         "first_captured_professional_appearance": journey["first_captured_appearance"]}
                return [fact(player_id, value, "academy.development", snapshot(cut))], {}, []

    def project(row):
        value = dict(row)
        subject = value["player_id"] = value.pop("player_ea_id")
        raw = parse_raw(value.pop("raw_json"))
        value["age"] = age_on_date(raw.get("birthdate_raw"), cut["career_date"])
        if section == "attributes":
            value["attributes"] = recorded_attributes(raw)
        identity = identities.get(subject)
        if identity is not None:
            value["identity"] = identity.public()
        if section == "development" and identity is not None:
            journey = academy_journey(conn, cut, dict(row) | {"ea_player_id": subject}, identity)
            value["journey"] = journey
            value["first_captured_professional_appearance"] = journey["first_captured_appearance"] if journey else None
        metric = "academy.development" if section == "development" else "academy.registration"
        return fact(subject, value, metric, snapshot(cut))

    return page(rows, project, size), {}, ["academy_observation_does_not_prove_promotion_or_future_quality"]


def loan_event_summary(payload: dict[str, Any]) -> dict[str, Any]:
    items = payload["all"]
    return {
        "incoming": len(payload["incoming"]), "outgoing": len(payload["outgoing"]),
        "global": len(items),
        "manual": sum(item.get("source") == "manual" for item in items),
        "imported": sum(item.get("source") == "snapshot" for item in items),
    }


def transfer_event_summary(payload: dict[str, Any], has_comparison_basis: bool) -> dict[str, Any]:
    events, own = payload["all"], payload["own"]
    return {
        "own": len(own),
        "incoming": sum(item["direction"] == "Incoming" for item in own),
        "outgoing": sum(item["direction"] == "Outgoing" for item in own),
        "global": len(events),
        "manual": sum(item.get("source") == "manual" for item in events),
        "observed": sum("presigned" in str(item.get("source")) for item in events),
        "hasComparisonBasis": has_comparison_basis,
        "knownFees": sum(item.get("fee") is not None for item in own),
        "unknownFees": sum(item.get("fee") is None for item in own),
    }


class ManagementQueryMixin:
    def _contracts(self, snapshot_id: int) -> dict[str, Any]:
        with self.state.database.connect() as conn:
            snap = self._snapshot(conn, snapshot_id)
            rows = conn.execute(
                """SELECT c.*,p.display_name,p.overall,p.potential,p.primary_position,
                          p.contract_valid_until,p.team_ea_id,p.team_name,p.raw_json player_raw,
                          r.jersey_number,r.form,r.raw_json roster_raw
                   FROM contract_states c
                   LEFT JOIN player_states p ON p.snapshot_id=c.snapshot_id AND p.ea_player_id=c.player_ea_id
                   LEFT JOIN roster_states r ON r.snapshot_id=c.snapshot_id AND r.player_ea_id=c.player_ea_id
                   WHERE c.snapshot_id=? AND c.team_ea_id=?
                   ORDER BY p.contract_valid_until,c.duration_months,p.display_name""",
                (snapshot_id, snap["managed_team_ea_id"]),
            ).fetchall()
            stat_rows = conn.execute(
                """SELECT player_ea_id,SUM(COALESCE(appearances,0)) appearances,
                          SUM(COALESCE(goals,0)) goals,SUM(COALESCE(assists,0)) assists,
                          CASE WHEN SUM(CASE WHEN average_rating>0 AND COALESCE(appearances,0)>0 THEN appearances ELSE 0 END)>0
                               THEN SUM(CASE WHEN average_rating>0 AND COALESCE(appearances,0)>0 THEN average_rating*appearances ELSE 0 END)
                                  / SUM(CASE WHEN average_rating>0 AND COALESCE(appearances,0)>0 THEN appearances ELSE 0 END)
                          END average_rating
                   FROM current_season_stat_states WHERE snapshot_id=? AND represented_team_ea_id=? GROUP BY player_ea_id""",
                (snapshot_id, snap["managed_team_ea_id"]),
            ).fetchall()
            stats_by_player = {int(row["player_ea_id"]): dict(row) for row in stat_rows}
            items = []
            for row in rows:
                source = dict(row)
                player_raw_json = source.pop("player_raw", None)
                roster_raw_json = source.pop("roster_raw", None)
                item = clean_raw(source) or {}
                player_raw = parse_raw(player_raw_json)
                roster_raw = parse_raw(roster_raw_json)
                raw_role = item.get("raw", {}).get("player_role")
                item["playerRaw"] = player_raw
                item["primary_position_id"] = as_int(player_raw.get("primary_position_id"))
                item["player_role_raw"] = as_int(raw_role)
                item["player_role_label"] = contract_role_label(raw_role)
                item.update(player_age_data(player_raw.get("birthdate_raw"), snap["career_date"]))
                financial = self.state.financial.calculate_player(
                    conn, snap,
                    {
                        "overall": item.get("overall"), "potential": item.get("potential"),
                        "team_ea_id": item.get("team_ea_id"), "team_name": item.get("team_name"),
                        "primary_position": item.get("primary_position"),
                        "contract_valid_until": item.get("contract_valid_until"), "raw_json": player_raw_json,
                    },
                    roster={"form": item.get("form"), "raw_json": roster_raw_json},
                    contract={"wage": item.get("wage"), "raw_json": item.get("raw")},
                )
                item["market_value"] = financial["market_value"].get("value")
                item["financial"] = financial
                item.update(stats_by_player.get(int(item.get("player_ea_id") or 0), {}))
                items.append(item)
        items = self._enrich_players(items)
        for item in items:
            item["effective_weekly_wage"] = item.get("wage")

        def position_group(position: Any) -> str:
            value = str(position or "").upper()
            if value in {"GK", "TW"}: return "Goalkeepers"
            if value in {"LB", "RB", "CB", "LWB", "RWB", "LV", "RV", "IV", "LAV", "RAV"}: return "Defenders"
            if value in {"CDM", "CM", "CAM", "LM", "RM", "ZDM", "ZM", "ZOM"}: return "Midfielders"
            return "Attackers"

        wages = [as_int(item.get("wage")) for item in items]
        known = [value for value in wages if value is not None and value >= 0]
        total = sum(known)
        positive = [value for value in known if value > 0]
        sorted_items = sorted(items, key=lambda item: as_int(item.get("wage")) or -1, reverse=True)
        top_five_total = sum((as_int(item.get("wage")) or 0) for item in sorted_items[:5])

        max_wage = max(positive) if positive else 0
        if max_wage:
            raw_step = max_wage / 5
            magnitude = 10 ** max(0, len(str(int(raw_step))) - 1)
            normalized = raw_step / magnitude
            multiplier = 1 if normalized <= 1 else 2 if normalized <= 2 else 5 if normalized <= 5 else 10
            step = max(500, int(multiplier * magnitude))
        else:
            step = 5000
        distribution = []
        for index in range(5):
            lower = index * step
            upper = (index + 1) * step if index < 4 else None
            count = sum(1 for value in known if value >= lower and (upper is None or value < upper))
            label = f"{lower:,}–{upper - 1:,} €" if upper is not None else f"{lower:,} €+"
            distribution.append({"label": label.replace(",", "."), "lower": lower, "upper": upper, "count": count})

        group_order = ["Goalkeepers", "Defenders", "Midfielders", "Attackers"]
        group_rows = []
        for group in group_order:
            group_items = [item for item in items if position_group(item.get("primary_position")) == group]
            group_wages = [as_int(item.get("wage")) for item in group_items if as_int(item.get("wage")) is not None]
            group_total = sum(group_wages)
            group_rows.append({
                "group": group, "count": len(group_items), "known_count": len(group_wages),
                "weekly_wage": group_total,
                "average_wage": round(group_total / len(group_wages)) if group_wages else None,
                "share": round(group_total / total * 100, 1) if total else 0,
            })

        risk_threshold = sorted(positive)[max(0, int(len(positive) * .75) - 1)] if positive else 0
        risks = []
        for item in sorted_items:
            duration = as_int(item.get("duration_months"))
            wage = as_int(item.get("wage"))
            reasons = []
            if duration is not None and duration <= 12: reasons.append("12 months or less remaining")
            if wage is not None and wage >= risk_threshold and risk_threshold > 0: reasons.append("high wage")
            if reasons:
                risks.append({
                    "player_ea_id": item.get("player_ea_id"), "display_name": item.get("display_name"),
                    "wage": wage, "duration_months": duration, "reasons": reasons,
                })

        return {
            "snapshot": dict(snap),
            "contracts": items,
            "summary": {
                "count": len(items), "known_count": len(known), "missing_count": len(items) - len(known),
                "weekly_wage": total, "annual_wage": total * 52,
                "average_wage": round(total / len(known)) if known else 0,
                "median_wage": round(median(known)) if known else 0,
                "highest_wage": max(known) if known else 0,
                "lowest_wage": min(known) if known else 0,
                "top_five_share": round(top_five_total / total * 100, 1) if total else 0,
            },
            "wageStructure": {
                "distribution": distribution,
                "byPosition": group_rows,
                "topEarners": sorted_items[:10],
                "risks": risks[:12],
                "sourceLabel": "Imported wages from contracts.csv only",
            },
        }

    def _loans(self, snapshot_id: int, season_index: int | None = None) -> dict[str, Any]:
        with self.state.database.connect() as conn:
            snap = self._snapshot(conn, snapshot_id)
            selected_index, options, option = self._season_context(conn, snap, season_index)
            items = self._season_loan_events(conn, int(snap["career_id"]), selected_index,
                                            as_of_sequence=snap["import_sequence"])
        managed_team_id = as_int(option.get("managed_team_ea_id"))
        identities = self.state.media.team_brief_many({team_id for item in items
            for key in ("parent_team_ea_id", "loan_team_ea_id")
            if (team_id := as_int(item.get(key))) is not None})
        media = self.state.media.player_media_many({player_id for item in items
            if (player_id := as_int(item.get("ea_player_id") or item.get("player_ea_id"))) is not None})
        for item in items:
            parent_id = as_int(item.get("parent_team_ea_id"))
            loan_id = as_int(item.get("loan_team_ea_id"))
            item["parentIdentity"] = identities.get(parent_id)
            item["loanIdentity"] = identities.get(loan_id)
            player_id = as_int(item.get("ea_player_id") or item.get("player_ea_id"))
            if player_id is not None:
                item["media"] = media[player_id]
            item["direction"] = (
                "Loan in" if managed_team_id is not None and loan_id == managed_team_id
                else "Loan out" if managed_team_id is not None and parent_id == managed_team_id
                else "Global"
            )
        incoming = [item for item in items if item.get("direction") == "Loan in"]
        outgoing = [item for item in items if item.get("direction") == "Loan out"]
        return {
            "snapshot": dict(snap),
            "seasonIndex": selected_index,
            "seasonLabel": option.get("label"),
            "seasonOptions": options,
            "incoming": incoming,
            "outgoing": outgoing,
            "all": items,
            "summary": loan_event_summary({"all": items, "incoming": incoming, "outgoing": outgoing}),
        }

    def _transfers(self, snapshot_id: int, season_index: int | None = None) -> dict[str, Any]:
        with self.state.database.connect() as conn:
            selected = self._snapshot(conn, snapshot_id)
            selected_index, options, option = self._season_context(conn, selected, season_index)
            events = self._season_transfer_events(conn, int(selected["career_id"]), selected_index,
                                                  as_of_sequence=selected["import_sequence"])
            snapshot_count = conn.execute(
                "SELECT COUNT(*) FROM snapshots WHERE career_id=? AND season_index=? AND import_sequence<=?",
                (selected["career_id"], selected_index, selected["import_sequence"]),
            ).fetchone()[0]
        managed_team_id = as_int(option.get("managed_team_ea_id"))
        identities = self.state.media.team_brief_many({team_id for item in events
            for key in ("from_team_ea_id", "to_team_ea_id")
            if (team_id := as_int(item.get(key))) is not None})
        media = self.state.media.player_media_many({player_id for item in events
            if (player_id := as_int(item.get("player_ea_id"))) is not None})
        for item in events:
            from_id = as_int(item.get("from_team_ea_id"))
            to_id = as_int(item.get("to_team_ea_id"))
            item["media"] = media.get(as_int(item.get("player_ea_id")))
            item["fromIdentity"] = identities.get(from_id)
            item["toIdentity"] = identities.get(to_id)
            item["direction"] = (
                "Incoming" if managed_team_id is not None and to_id == managed_team_id
                else "Outgoing" if managed_team_id is not None and from_id == managed_team_id
                else "Global"
            )
        own = [item for item in events if item["direction"] != "Global"]
        return {
            "snapshot": dict(selected),
            "seasonIndex": selected_index,
            "seasonLabel": option.get("label"),
            "seasonOptions": options,
            "own": own,
            "all": events,
            "summary": transfer_event_summary({"all": events, "own": own}, int(snapshot_count or 0) >= 1),
            "note": "Transfer history combines snapshot differences, observed agreements and manual records. Unknown fees remain blank.",
        }

    def _youth(self, snapshot_id: int) -> dict[str, Any]:
        with self.state.database.connect() as conn:
            snap = self._snapshot(conn, snapshot_id)
            rows = conn.execute(
                """SELECT y.*,p.team_ea_id,p.team_name,p.height,p.weight,p.nationality_id,
                          p.contract_valid_until,p.raw_json player_raw_json,
                          r.player_ea_id roster_player_ea_id,r.form,r.raw_json roster_raw_json,
                          c.wage,c.duration_months,c.raw_json contract_raw_json,
                          pg.raw_json growth_raw
                   FROM youth_player_states y
                   LEFT JOIN player_states p ON p.snapshot_id=y.snapshot_id AND p.ea_player_id=y.player_ea_id
                   LEFT JOIN roster_states r ON r.snapshot_id=y.snapshot_id AND r.player_ea_id=y.player_ea_id
                   LEFT JOIN contract_states c ON c.snapshot_id=y.snapshot_id AND c.player_ea_id=y.player_ea_id
                   LEFT JOIN player_growth_states pg ON pg.snapshot_id=y.snapshot_id AND pg.player_ea_id=y.player_ea_id
                   WHERE y.snapshot_id=? ORDER BY y.potential DESC,y.overall DESC,y.display_name""",
                (snapshot_id,),
            ).fetchall()
            plans = self.state.manual.youth_plans(int(snap["career_id"]))
            identities = player_identities(conn, snap, [row["player_ea_id"] for row in rows])
            plans = [plan for plan in plans if (identity := identities.get(plan["player_ea_id"]))
                     and identity.includes(plan["basis_snapshot_id"])]
            plans_by_player = {int(plan["player_ea_id"]): plan for plan in plans}
            history: dict[int, list[dict[str, Any]]] = {}
            current_players = {row["player_ea_id"]: row for row in rows}
            appearances = professional_appearances(conn, snap, current_players, identities)
            first_professional = {player_id: matches[0] for player_id, matches in appearances.items()}
            if rows:
                ids = list(dict.fromkeys(int(row["player_ea_id"]) for row in rows))
                placeholders = ",".join("?" for _ in ids)
                for observation in conn.execute(
                    f"""SELECT y.snapshot_id,y.player_ea_id,y.overall,y.potential,s.career_date
                           FROM youth_player_states y JOIN snapshots s ON s.id=y.snapshot_id
                          WHERE s.career_id=? AND s.import_sequence<=? AND s.career_date<=?
                            AND y.player_ea_id IN ({placeholders})
                          ORDER BY s.import_sequence DESC,s.id DESC""",
                    (snap["career_id"], snap["import_sequence"], snap["career_date"], *ids),
                ):
                    identity = identities[observation["player_ea_id"]]
                    points = history.setdefault(observation["player_ea_id"], [])
                    if (identity.includes(observation["snapshot_id"]) and len(points) < 2
                            and all(p["career_date"] != observation["career_date"] for p in points)):
                        points.append(dict(observation))
            items = []
            for row in rows:
                source = dict(row)
                player_raw_json = source.pop("player_raw_json", None)
                roster_raw_json = source.pop("roster_raw_json", None)
                contract_raw_json = source.pop("contract_raw_json", None)
                growth_raw = source.pop("growth_raw", None)
                player_context = {
                    "overall": source.get("overall"),
                    "potential": source.get("potential"),
                    "team_ea_id": source.get("team_ea_id"),
                    "team_name": source.get("team_name"),
                    "primary_position": source.get("primary_position"),
                    "contract_valid_until": source.get("contract_valid_until"),
                    "raw_json": player_raw_json,
                }
                roster_context = {"form": source.get("form"), "raw_json": roster_raw_json}
                contract_context = {"wage": source.get("wage"), "raw_json": contract_raw_json}
                financial = self.state.financial.calculate_player(
                    conn, snap, player_context, roster=roster_context, contract=contract_context
                )
                item = clean_raw(source) or {}
                item["identity"] = identities[row["player_ea_id"]].public()
                item["academyCheckpoints"] = history.get(row["player_ea_id"], [])
                item["firstProfessionalAppearance"] = first_professional.get(row["player_ea_id"])
                item["growth"] = parse_raw(growth_raw)
                player_raw = parse_raw(player_raw_json)
                item["playerRaw"] = player_raw
                item["primary_position_id"] = as_int(
                    item.get("raw", {}).get("primary_position_id")
                    or player_raw.get("primary_position_id")
                )
                item["age"] = age_on_date(player_raw.get("birthdate_raw"), snap["career_date"])
                item["financial"] = financial
                item["market_value"] = financial["market_value"].get("value")
                item["weekly_wage"] = financial["weekly_wage"].get("value")
                item["wage_label"] = financial["weekly_wage"].get("label")
                item["roster_observed"] = source.get("roster_player_ea_id") is not None
                # roster_states includes academy registrations. Every row in this
                # list is explicitly present in the selected youth export.
                item["professional_roster_observed"] = False
                item["youthPlan"] = plans_by_player.get(int(item["player_ea_id"]))
                items.append(item)
        return {
            "snapshot": dict(snap),
            "players": self._enrich_players(items),
            "plans": plans,
            "summary": {
                "count": len(items),
                "average_overall": round(sum((item.get("overall") or 0) for item in items) / len(items), 1) if items else None,
                "average_potential": round(sum((item.get("potential") or 0) for item in items) / len(items), 1) if items else None,
                "elite": sum(1 for item in items if (item.get("potential") or 0) >= 85),
            },
        }
