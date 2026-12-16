"""Read-only management coverage; raw save layouts never become dated facts."""
from __future__ import annotations

import json
import sqlite3

from .fc26_save_career_setup import _career_tables, _uint, snapshot_save_career_setup
from .fc26_save_feed import snapshot_save_career_feed


# Operational names from the Hub table catalogue are discovery hints, not field
# semantics. In particular, TcEm counters have not proved youth match coverage.
SAVE_TABLES = {
    "injuries": (b"fvtG",),
    "managerHistory": (b"zgrE",),
    "precontracts": (b"gllz",),
    "academy": (b"IOmq", b"TcEm"),
}

FIELDS = {
    "injuries": [("roster_states.player_ea_id", "ea_player_id"),
                 ("roster_states.team_ea_id", "ea_team_id"),
                 ("roster_states.injury", "raw_code")],
    "academy": [("youth_player_states.player_ea_id", "ea_player_id"),
                ("youth_player_states.overall", "rating"),
                ("youth_player_states.potential", "rating")],
    "tactics": [("tactics[].name", "text"), ("tactics[].presets[].name", "text"),
                ("tactics[].presets[].players[].playerId", "ea_player_id"),
                ("tactics[].presets[].players[].position", "saved_slot_position")],
    "feed": [("records[].category", "category"), ("records[].key", "content_key"),
             ("records[].count", "occurrences")],
}


def management_inventory(conn: sqlite3.Connection, career_id: int, snapshot_id: int) -> dict:
    """Keep caller transaction/factory intact; never initialize or migrate a DB."""
    previous_factory = conn.row_factory
    conn.execute("SAVEPOINT atlas_management_inventory")
    try:
        conn.row_factory = sqlite3.Row
        return _inventory(conn, career_id, snapshot_id)
    finally:
        conn.row_factory = previous_factory
        conn.execute("RELEASE SAVEPOINT atlas_management_inventory")


def _inventory(conn: sqlite3.Connection, career_id: int, snapshot_id: int) -> dict:
    row = conn.execute(
        """SELECT id,career_id,season_index,career_date,import_sequence,managed_team_ea_id
           FROM snapshots WHERE id=? AND career_id=?""", (snapshot_id, career_id)).fetchone()
    if row is None:
        raise ValueError("Snapshot does not belong to the selected career")
    snapshot = dict(row)
    tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    blocks = {
        "managerHistory": {"state": "not_imported", "source": None,
                           "gaps": ["field meanings", "club and manager identity", "dates and units"]},
        "precontracts": {"state": "not_imported", "source": None,
                         "gaps": ["player and destination identity", "dates", "wage units", "contract state"]},
    }
    if "roster_states" in tables:
        distribution = [{"rawCode": row[0], "rows": row[1]} for row in conn.execute(
            """SELECT injury,COUNT(*) FROM roster_states WHERE snapshot_id=? AND team_ea_id=?
               GROUP BY injury ORDER BY injury""", (snapshot_id, snapshot["managed_team_ea_id"]))]
        blocks["injuries"] = {"state": "partial" if distribution else "no_rows",
                              "source": {"kind": "roster_states", "snapshotId": snapshot_id},
                              "observedRosterRows": sum(row["rows"] for row in distribution),
                              "codeDistribution": distribution,
                              "gaps": ["diagnosis", "start date", "duration", "return date",
                                       "raw code does not establish full availability"]}
    else:
        blocks["injuries"] = {"state": "missing_schema", "source": None}
    if "youth_player_states" in tables:
        counts = conn.execute(
            """SELECT COUNT(*),COUNT(overall),COUNT(potential) FROM youth_player_states
               WHERE snapshot_id=?""", (snapshot_id,)).fetchone()
        blocks["academy"] = {"state": "observed_registration" if counts[0] else "no_rows",
                             "source": {"kind": "youth_player_states", "snapshotId": snapshot_id},
                             "registeredRows": counts[0], "withOverall": counts[1], "withPotential": counts[2],
                             "gaps": ["youth match results", "youth appearances and goals",
                                      "registration may include promoted players; not active academy headcount",
                                      "EA ID alone does not establish historical identity"]}
    else:
        blocks["academy"] = {"state": "missing_schema", "source": None}

    for key, table, reader in (
        ("tactics", "fc26_save_career_setup", lambda: snapshot_save_career_setup(conn, snapshot_id)),
        ("feed", "fc26_save_career_feed", lambda: snapshot_save_career_feed(conn, snapshot)),
    ):
        block = {"state": "missing_schema" if table not in tables else "no_rows", "source": None}
        if table in tables:
            try:
                saved = reader()
                if saved is not None:
                    if key == "tactics":
                        summary = {"teamSheets": len(saved["tactics"]),
                                   "presets": sum(len(t["presets"]) for t in saved["tactics"])}
                    else:
                        summary = {"countsByCategory": saved["countsByCategory"],
                                   "distinctKeys": len(saved["records"])}
                    block = {"state": "available", "source": saved["source"], **summary}
            except (ValueError, TypeError, KeyError, AttributeError):
                block = {"state": "invalid_persisted_payload", "source": {"kind": table}}
        block["gaps"] = (["saved plan is not match execution", "unmapped role and instruction codes"]
                         if key == "tactics" else ["message text", "event date", "speaker and recipient"])
        blocks[key] = block
    for key, definitions in FIELDS.items():
        blocks[key]["fields"] = [{"field": field, "unit": unit} for field, unit in definitions]
    return {"version": "atlas-management-inventory-v1", "snapshot": snapshot, "blocks": blocks,
            "coverageMeaning": "observed_persistence_not_complete_management_state",
            "saveTableHints": {key: [name.decode("ascii") for name in names]
                               for key, names in SAVE_TABLES.items()}}


def saved_management_layout(data: bytes) -> dict:
    """Inspect bounded table/field headers only. No values, offsets or units inferred."""
    result = {"temporalBinding": "unverified", "snapshotId": None, "blocks": {}}
    if not data.startswith(b"FBCHUNKS") or len(data) > 64 * 1024 * 1024:
        return {**result, "state": "unsupported_save"}
    tables = _career_tables(data)
    if not tables:
        return {**result, "state": "missing_or_invalid_career_directory"}
    # The existing reader selects the first valid career DB. An audit must not
    # silently choose between two complete directories in the same input.
    if _career_tables(data[max(end for _, end in tables.values()):]):
        return {**result, "state": "ambiguous_career_directory"}
    result["state"] = "inspected"
    for family, names in SAVE_TABLES.items():
        result["blocks"][family] = [_layout(data, name, tables.get(name)) for name in names]
    return result


def _layout(data: bytes, name: bytes, bounds: tuple[int, int] | None) -> dict:
    result = {"tableId": name.decode("ascii"), "state": "missing_table", "fields": []}
    if bounds is None:
        return result
    result["state"] = "invalid_layout"
    start, end = bounds
    if start + 36 > end:
        return result
    stride, count, field_count = _uint(data, start + 4, 4), _uint(data, start + 18, 2), data[start + 24]
    records = start + 36 + field_count * 16
    if not stride or not field_count or records + stride * count > end:
        return result
    fields, names = [], set()
    for offset in range(start + 36, records, 16):
        kind, bit, width = (_uint(data, offset + delta, 4) for delta in (0, 4, 12))
        identifier = data[offset + 8:offset + 12].decode("latin-1")
        if (identifier in names or kind not in (0, 3, 4) or not width or bit + width > stride * 8
                or (kind == 0 and (bit % 8 or width % 8)) or (kind == 4 and (bit % 8 or width != 32))):
            return result
        names.add(identifier)
        fields.append({"fieldId": identifier, "storageType": {0: "string", 3: "unsigned_bits", 4: "float32"}[kind],
                       "bitOffset": bit, "bitWidth": width, "meaning": None, "unit": None,
                       "identityTransform": None, "semanticState": "unmapped"})
    return {**result, "state": "layout_only" if count else "empty_table", "recordCount": count,
            "recordBytes": stride, "fields": fields}


def management_inventory_markdown(report: dict) -> str:
    from html import escape

    def text(value):
        return escape(str(value), quote=False).replace("|", "\\|").replace("\n", " ").replace("\r", " ")

    snapshot = report["snapshot"]
    lines = ["# Inventário de gestão do Atlas", "",
             f"Carreira {snapshot['career_id']} · corte {snapshot['id']} · {text(snapshot['career_date'])}", "",
             "Cobertura da persistência observada; não comprova todo o estado de gestão.", "",
             "| Família | Estado | Origem observada |", "| --- | --- | --- |"]
    for key, block in report["blocks"].items():
        source = block.get("source")
        source_text = ("—" if source is None else text(source["kind"]) +
                       " · corte " + str(source.get("snapshotId", source.get("observedSnapshotId", "—"))))
        lines.append(f"| {key} | {block['state']} | {source_text} |")
    for key, block in report["blocks"].items():
        lines += ["", f"## {key}", ""]
        lines += ["```json", json.dumps({k: v for k, v in block.items() if k not in ("fields", "gaps")},
                                        ensure_ascii=False, indent=2), "```"]
        if block.get("fields"):
            lines += ["", "| Campo | Unidade |", "| --- | --- |"]
            for field in block["fields"]:
                lines.append(f"| {text(field['field'])} | {text(field['unit'])} |")
        else:
            lines += ["", "Sem campos normalizados."]
        lines += ["", "Lacunas: " + "; ".join(text(gap) for gap in block.get("gaps", [])) + "."]
    for save in report.get("saves", []):
        lines += ["", f"## Layout do save {text(save['fileName'])}", "",
                  f"SHA-256: {save['sha256']}", "",
                  f"Estado: {save['state']}. Vínculo temporal não comprovado; snapshotId=null.", "",
                  "Nomes operacionais são pistas de descoberta. Campos, IDs, unidades e transformações abaixo não foram mapeados.", "",
                  "| Família | Tabela | Estado | Registros declarados | Campo | Tipo / bits | Unidade |",
                  "| --- | --- | --- | --- | --- | --- | --- |"]
        for family, tables in save["blocks"].items():
            for table in tables:
                prefix = f"| {family} | {table['tableId']} | {table['state']} | {table.get('recordCount', '—')}"
                if not table["fields"]:
                    lines.append(prefix + " | — | — | não mapeada |")
                for field in table["fields"]:
                    lines.append(prefix + f" | {text(field['fieldId'])} | {field['storageType']} / {field['bitWidth']} | não mapeada |")
    return "\n".join(lines) + "\n"
