"""Selected-cut club registrations, kept as separate observations without source precedence."""
from __future__ import annotations

from collections import Counter, defaultdict
from html import escape
import json
import sqlite3

from .indicator_catalog import indicator_catalog
from .player_identity import player_identities

VERSION = "atlas-registration-audit-v1"


def audit_player_registrations(conn, career_id: int, snapshot_id: int, player_ids=None) -> dict:
    """Borrow a consistent read without committing caller work or changing its row factory."""
    previous = conn.row_factory
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("SAVEPOINT atlas_registration_audit")
        try:
            return _audit(conn, career_id, snapshot_id, player_ids)
        finally:
            conn.execute("RELEASE SAVEPOINT atlas_registration_audit")
    finally:
        conn.row_factory = previous


def _audit(conn, career_id, snapshot_id, requested):
    snapshot = conn.execute("SELECT * FROM snapshots WHERE id=? AND career_id=?", (snapshot_id, career_id)).fetchone()
    if snapshot is None or snapshot["managed_team_ea_id"] is None:
        raise ValueError("Snapshot must belong to the selected career and have a managed team")
    team = snapshot["managed_team_ea_id"]
    if requested is None:
        ids = [row[0] for row in conn.execute("""SELECT ea_player_id FROM player_states WHERE snapshot_id=? AND team_ea_id=?
            UNION SELECT player_ea_id FROM roster_states WHERE snapshot_id=? AND team_ea_id=?
            UNION SELECT player_ea_id FROM contract_states WHERE snapshot_id=? AND team_ea_id=?
            UNION SELECT player_ea_id FROM loan_states WHERE snapshot_id=? AND (parent_team_ea_id=? OR loan_team_ea_id=?)
            UNION SELECT player_ea_id FROM youth_player_states WHERE snapshot_id=? ORDER BY 1""",
            (snapshot_id,team,snapshot_id,team,snapshot_id,team,snapshot_id,team,team,snapshot_id))]
    else:
        values = list(requested)
        if any(type(value) is not int or not 0 < value < 2**63 for value in values):
            raise ValueError("Player IDs must be positive SQLite integers")
        ids = sorted(set(values))
    encoded = json.dumps(ids)
    def rows(table, column, fields):
        return conn.execute(f"SELECT {fields} FROM {table} WHERE snapshot_id=? AND {column} IN (SELECT value FROM json_each(?))",
                            (snapshot_id, encoded)).fetchall()
    players = {row["ea_player_id"]:row for row in rows("player_states","ea_player_id","ea_player_id,display_name,team_ea_id")}
    academy = {row["player_ea_id"]:row["display_name"] for row in rows("youth_player_states","player_ea_id","player_ea_id,display_name")}
    rosters, contracts, loans = defaultdict(list), defaultdict(list), defaultdict(list)
    for row in rows("roster_states","player_ea_id","player_ea_id,team_ea_id"):
        rosters[row["player_ea_id"]].append(row["team_ea_id"])
    for row in rows("contract_states","player_ea_id","player_ea_id,team_ea_id"):
        contracts[row["player_ea_id"]].append(row["team_ea_id"])
    for row in rows("loan_states","player_ea_id","player_ea_id,parent_team_ea_id,loan_team_ea_id,loan_end_date"):
        loans[row["player_ea_id"]].append({key:row[key] for key in ("parent_team_ea_id","loan_team_ea_id","loan_end_date")})
    identities = player_identities(conn, snapshot, ids)
    results = []
    for pid in ids:
        player = players.get(pid)
        club = player["team_ea_id"] if player else None
        known_club = type(club) is int and club > 0
        roster = sorted(rosters[pid], key=lambda value:(value is None, value or 0))
        identified_roster = [value for value in roster if type(value) is int and value > 0]
        contract = sorted(contracts[pid], key=lambda value:(value is None, value or 0))
        loan = sorted(loans[pid], key=lambda row:tuple((row[key] is None,row[key] or 0) for key in ("parent_team_ea_id","loan_team_ea_id")))
        disagreement = team in roster and known_club and club != team
        loan_connects = disagreement and any(row["parent_team_ea_id"] == team and row["loan_team_ea_id"] == club for row in loan)
        results.append({"playerEaId":pid,"displayName":player["display_name"] if player else academy.get(pid),
            "identity":identities[pid].public() if pid in identities else None,
            "playerRecordPresent":player is not None,"playerClubId":club,"rosterClubIds":roster,
            "contractClubIds":contract,"recordedLoans":loan,"academyObserved":pid in academy,
            "alignment":"matched" if known_club and club in identified_roster else "different" if known_club and identified_roster else "incomplete",
            "managedRosterPlayerClubDisagreement":bool(disagreement),
            "recordedLoanConnectsDisagreeingTeams":bool(loan_connects)})
    counts = Counter(row["alignment"] for row in results)
    return {"version":VERSION,"catalogVersion":indicator_catalog()["version"],"catalogSourceId":"snapshot",
        "careerId":career_id,"snapshotId":snapshot_id,"importSequence":snapshot["import_sequence"],
        "careerDate":snapshot["career_date"],"managedTeamEaId":team,"exporterVersion":snapshot["exporter_version"],
        "scope":"explicit_players" if requested is not None else "managed_club_links",
        "sourceSemantics":{"playerClub":"players.csv team_id; repository exporter uses GetTeamIdFromPlayerId",
            "roster":"rosters.csv team_id; repository exporter reads teamplayerlinks",
            "loanParent":"loans.csv parent_team_id; repository exporter reads playerloans.teamidloanedfrom",
            "loanDestination":"loans.csv loan_team_id; repository exporter reuses player club, not independent evidence",
            "contract":"contracts.csv team_id; repository exporter reads career_playercontract.teamid",
            "historicalProducer":"Repository semantics are not attestation of the loaded historical exporter"},
        "summary":{"players":len(results),**{key:counts[key] for key in ("matched","different","incomplete")},
            "managedRosterDisagreements":sum(row["managedRosterPlayerClubDisagreement"] for row in results),
            "disagreementsWithRecordedLoan":sum(row["recordedLoanConnectsDisagreeingTeams"] for row in results)},
        "players":results,"limitations":["No source precedence, promotion, transfer date or active-loan status is inferred.",
            "Contract affiliation and loan parent need not equal the playing club; missing rows do not prove absence of a relationship."]}


def registration_markdown(report: dict) -> str:
    def cell(value):
        return escape(str(value if value is not None else "Não registrado"),quote=False).replace("|", "\\|").replace("\r", " ").replace("\n", " ")
    def clubs(values):
        return ", ".join(cell(value) for value in values) if values else "Não registrado"
    lines = ["# Conferência de vínculos de jogadores", "",
        f"Carreira {report['careerId']} · snapshot {report['snapshotId']} · {cell(report['careerDate'])} · clube {report['managedTeamEaId']}", "",
        "Cadastro, roster, contrato e empréstimo são observações separadas. O destino do empréstimo reutiliza a leitura do cadastro; não é confirmação independente.", "",
        "| Jogador (EA ID) | Cadastro (ID bruto) | Roster | Contratos | Empréstimos registrados (origem → destino) | Cadastro / roster |", "| --- | --- | --- | --- | --- | --- |"]
    labels = {"matched":"Coincidem","different":"Diferem","incomplete":"Conferência incompleta"}
    for row in report["players"]:
        loan = ", ".join(f"{item['parent_team_ea_id']} → {item['loan_team_ea_id']}" for item in row["recordedLoans"]) or "Não registrado"
        lines.append(f"| {cell(row['displayName'])} ({row['playerEaId']}) | {cell(row['playerClubId'])} | {clubs(row['rosterClubIds'])} | {clubs(row['contractClubIds'])} | {loan} | {labels[row['alignment']]} |")
    lines += ["", "Sem precedência automática entre fontes, inferência de promoção ou confirmação de empréstimo ativo. Campos ausentes não são zero ou dispensa.", ""]
    return "\n".join(lines)
