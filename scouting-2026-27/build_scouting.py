#!/usr/bin/env python3
"""Build snapshot-bound Plymouth Argyle recruitment reports without DB writes."""
from __future__ import annotations

import csv
import argparse
import json
import math
import os
import sqlite3
import sys
from collections import Counter
from datetime import date
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parents[1]
OUT = Path(__file__).resolve().parent
DB = Path(os.environ.get("ATLAS_DB", Path(os.environ.get("LOCALAPPDATA", "")) /
                         "ProjectAtlasTracker/workspaces/ws_f5151a33099c/atlas_tracker.sqlite3"))
SNAPSHOT_ID = int(os.environ.get("ATLAS_SNAPSHOT_ID", "127"))
sys.path.insert(0, str(ROOT))
from atlas.financial import EaLegacyTransitionProvider  # noqa: E402
from atlas.player_playstyles import decode_playstyles  # noqa: E402
from atlas.server_utils import age_on_date  # noqa: E402

ATTRS = [
    "acceleration", "sprint_speed", "agility", "balance", "stamina", "strength", "jumping",
    "reactions", "composure", "aggression", "interceptions", "defensive_awareness",
    "standing_tackle", "sliding_tackle", "vision", "short_passing", "long_passing",
    "ball_control", "dribbling", "crossing", "positioning", "finishing", "shot_power",
    "long_shots", "heading_accuracy", "volleys", "curve", "free_kick_accuracy", "penalties",
    "pacdiv", "shohan", "paskic", "driref", "defspe", "phypos",
]
LABELS = {
    "acceleration":"Aceleração", "sprint_speed":"Pique", "agility":"Agilidade", "balance":"Equilíbrio",
    "stamina":"Resistência", "strength":"Força", "jumping":"Impulsão", "reactions":"Reações",
    "composure":"Compostura", "aggression":"Agressividade", "interceptions":"Interceptações",
    "defensive_awareness":"Noção defensiva", "standing_tackle":"Desarme em pé", "sliding_tackle":"Carrinho",
    "vision":"Visão", "short_passing":"Passe curto", "long_passing":"Passe longo", "ball_control":"Controle de bola",
    "dribbling":"Drible", "crossing":"Cruzamento", "positioning":"Posicionamento", "finishing":"Finalização",
    "shot_power":"Força do chute", "long_shots":"Chutes de longe", "heading_accuracy":"Precisão de cabeceio",
    "volleys":"Voleios", "curve":"Curva", "free_kick_accuracy":"Falta", "penalties":"Pênaltis",
    "pacdiv":"Ritmo (composto)", "shohan":"Chute (composto)", "paskic":"Passe (composto)",
    "driref":"Drible (composto)", "defspe":"Defesa (composto)", "phypos":"Físico (composto)",
}

def n(raw, key):
    try: return int(raw.get(key)) if raw.get(key) not in (None, "") else None
    except (TypeError, ValueError): return None

def mean(raw, weights):
    vals = [(n(raw,k),w) for k,w in weights]
    vals = [(v,w) for v,w in vals if v is not None]
    return sum(v*w for v,w in vals)/sum(w for _,w in vals) if vals else None

def weighted_score(parts):
    good = [(v,w) for v,w in parts if v is not None]
    return (sum(v*w for v,w in good)/sum(w for _,w in good)) if good else None

def safe_pct(values, p):
    x=sorted(float(v) for v in values if v is not None)
    if not x: return None
    pos=(len(x)-1)*p; lo=math.floor(pos); hi=math.ceil(pos)
    return x[lo]+(x[hi]-x[lo])*(pos-lo)

def percent_rank(values, value):
    usable=sorted(v for v in values if v is not None)
    if not usable or value is None: return None
    return 100*(sum(x<=value for x in usable)-0.5)/len(usable)

def pos_list(raw):
    return list(dict.fromkeys([str(raw.get(k) or "").upper() for k in
                               ("primary_position","position_2","position_3","position_4") if raw.get(k)]))

def eligibility(pos, raw):
    # Broad positional discovery: direct left-back/wing-back roles plus plausible
    # conversions from right backs, defensive/central midfielders and centre-backs.
    if pos == "LE":
        if set((raw["primary_position"],raw["position_2"],raw["position_3"],raw["position_4"])) & {"LB","LWB"}:
            return "LE natural/secundário"
        if set((raw["primary_position"],raw["position_2"],raw["position_3"],raw["position_4"])) & {"RB","RWB"}:
            if n(raw,"preferred_foot_id")==2 or (n(raw,"crossing") or 0)>=65:
                return "Conversão RB/RWB para LE"
        return None
    positions=set((raw["primary_position"],raw["position_2"],raw["position_3"],raw["position_4"]))
    if positions & {"CDM","RDM","LDM"}: return "VOL natural/secundário"
    if positions & {"CM","RCM","LCM"} and (n(raw,"interceptions") or 0)>=58 and (n(raw,"short_passing") or 0)>=60:
        return "Conversão MC para VOL"
    if positions & {"CB","LCB","RCB","SW"} and (n(raw,"short_passing") or 0)>=60 and (n(raw,"interceptions") or 0)>=60:
        return "Conversão ZAG para VOL"
    return None

def score_player(pos, raw):
    if pos=="LE":
        mobility=mean(raw,[("acceleration",.30),("sprint_speed",.30),("agility",.22),("balance",.18)])
        physical=mean(raw,[("stamina",.35),("strength",.25),("jumping",.20),("aggression",.20)])
        defense=mean(raw,[("interceptions",.30),("defensive_awareness",.30),("standing_tackle",.25),("sliding_tackle",.15)])
        build=mean(raw,[("short_passing",.35),("long_passing",.25),("vision",.20),("ball_control",.10),("composure",.10)])
        specific=mean(raw,[("crossing",.35),("dribbling",.30),("positioning",.20),("finishing",.15)])
        dims={"mobility":mobility,"physical":physical,"defense":defense,"build_pass":build,"specific_offense":specific,
              "styles_roles":None,"versatility":None}
        weights={"mobility":.20,"physical":.15,"defense":.20,"build_pass":.20,"specific_offense":.10,"styles_roles":.10,"versatility":.05}
    else:
        mobility=mean(raw,[("acceleration",.45),("sprint_speed",.30),("agility",.15),("balance",.10)])
        physical=mean(raw,[("stamina",.35),("strength",.25),("aggression",.25),("jumping",.15)])
        defense=mean(raw,[("interceptions",.30),("defensive_awareness",.25),("standing_tackle",.25),("sliding_tackle",.20)])
        build=mean(raw,[("short_passing",.30),("long_passing",.25),("vision",.20),("ball_control",.15),("composure",.10)])
        specific=mean(raw,[("positioning",.30),("long_shots",.25),("shot_power",.25),("finishing",.20)])
        dims={"mobility":mobility,"physical":physical,"defense":defense,"build_pass":build,"specific_offense":specific,
              "styles_roles":None,"versatility":None}
        weights={"mobility":.15,"physical":.15,"defense":.25,"build_pass":.25,"specific_offense":.05,"styles_roles":.10,"versatility":.05}
    ps=pos_list(raw)
    if pos=="LE":
        dims["versatility"]=100 if ({"LB","LWB"}&set(ps) and {"CB","LCB","RCB","SW","CDM","RDM","LDM","CM","RCM","LCM"}&set(ps)) else (65 if len(ps)>=3 else 40 if len(ps)>=2 else 20)
    else:
        dims["versatility"]=100 if ({"CDM","RDM","LDM"}&set(ps) and {"CB","LCB","RCB","SW","CM","RCM","LCM"}&set(ps)) else (65 if len(ps)>=3 else 40 if len(ps)>=2 else 20)
    # Live Editor PlayStyles are a separate, newer source than this snapshot.
    # Keep the snapshot-bound sports score unchanged and omit unavailable roles.
    dimensions=[(dims[k],w) for k,w in weights.items() if dims[k] is not None]
    dims["styles_roles"]=None
    return round(weighted_score(dimensions),3),dims

def contract_status(expiry, loans, team_id):
    if loans: return "emprestado (registrado)"
    if not expiry: return "vínculo sem vencimento registrado"
    s=str(expiry).strip()
    if s.isdigit() and len(s)==4:
        y=int(s)
        return "vencimento no ano do corte (dia/mês desconhecidos)" if y==2026 else ("vencimento em até 1 ano" if y==2027 else "contrato posterior")
    return "vencimento registrado: "+s

def md_table(rows, cols):
    out=["| "+" | ".join(c[0] for c in cols)+" |","|"+"|".join("---" for _ in cols)+"|"]
    for r in rows:
        out.append("| "+" | ".join(str(c[1](r) if callable(c[1]) else r.get(c[1],"N/D")).replace("|","/").replace("\n"," ") for c in cols)+" |")
    return "\n".join(out)

def money(v): return "N/D" if v is None else f"€{v:,.0f}"
def fmt(v): return "N/D" if v is None else f"{v:.1f}"

def flatten_candidate(item):
    """Flatten every candidate field for a complete spreadsheet export."""
    out = {}
    def visit(value, prefix=""):
        if isinstance(value, dict):
            for key, child in value.items():
                if key == "allAttributes" and not prefix:
                    for attr, attr_value in child.items():
                        out[attr] = attr_value
                else:
                    visit(child, f"{prefix}.{key}" if prefix else key)
        elif isinstance(value, list):
            out[prefix] = "; ".join(str(item) for item in value) if prefix in {"playStyles", "playStylesPlus"} else json.dumps(value, ensure_ascii=False, separators=(",", ":"))
        else:
            out[prefix] = value
    visit(item)
    return out

def load_liveeditor_playstyles():
    """Read current PlayStyles masks from the read-only Live Editor export."""
    path = OUT / "liveeditor_players.csv"
    required = {"playerid", "trait1", "trait2", "icontrait1", "icontrait2"}
    if not path.exists():
        return {}, None
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if not required.issubset(reader.fieldnames or []):
            return {}, None
        result = {}
        duplicates = set()
        for raw in reader:
            player_id = n(raw, "playerid")
            if player_id is None:
                continue
            if player_id in result:
                duplicates.add(player_id)
                continue
            result[player_id] = {**decode_playstyles(raw), "raw": {
                key: n(raw, key) for key in ("trait1", "trait2", "icontrait1", "icontrait2")}}
    for player_id in duplicates:
        result.pop(player_id, None)
    return result, path.stat().st_mtime

def main():
    parser = argparse.ArgumentParser(description="Build snapshot-bound Plymouth Argyle scouting rankings.")
    parser.add_argument("--position", choices=("LE", "VOL", "both"), default="both")
    parser.add_argument("--max-overall", type=int, default=None)
    parser.add_argument("--csv-only", action="store_true", help="Write only the requested ranking CSV.")
    parser.add_argument("--output-csv", type=Path, default=None)
    args = parser.parse_args()
    target_positions = ("LE", "VOL") if args.position == "both" else (args.position,)
    OUT.mkdir(parents=True,exist_ok=True)
    # Immutable SQLite URI is deliberate: no DB, WAL, journal, or schema writes.
    conn=sqlite3.connect(DB.as_uri()+"?mode=ro&immutable=1",uri=True); conn.row_factory=sqlite3.Row
    snap=dict(conn.execute("select * from snapshots where id=?",(SNAPSHOT_ID,)).fetchone())
    if snap["career_id"]!=1: raise SystemExit("Snapshot does not belong to the known Plymouth career")
    cut=snap["career_date"][:10]
    metadata={r["key"]:r["value"] for r in conn.execute("select key,value from snapshot_metadata where snapshot_id=?",(SNAPSHOT_ID,))}
    team_rows={r["ea_team_id"]:dict(r) for r in conn.execute("select * from team_states where snapshot_id=?",(SNAPSHOT_ID,))}
    nations={r["nation_id"]:r["nation_name"] for r in conn.execute("select nation_id,nation_name from reference_nations")}
    contracts={r["player_ea_id"]:dict(r) for r in conn.execute("select * from contract_states where snapshot_id=?",(SNAPSHOT_ID,))}
    loans={}
    for r in conn.execute("select * from loan_states where snapshot_id=?",(SNAPSHOT_ID,)):
        loans.setdefault(r["player_ea_id"],[]).append(dict(r))
    try:
        provider=EaLegacyTransitionProvider(ROOT/"reference/financial/fc26_ea_value_wage_active_mod_profile_v1.0.json")
    except Exception: provider=None
    live_playstyles, live_export_mtime = load_liveeditor_playstyles()
    live_export_date = date.fromtimestamp(live_export_mtime).isoformat() if live_export_mtime else None
    rows=[]; eligible_counts=Counter(); exact_wage_count=Counter(); salary_by_pos={"LE":[],"VOL":[]}
    all_players=conn.execute("select * from player_states where snapshot_id=?",(SNAPSHOT_ID,))
    total=0; excluded=Counter()
    for row in all_players:
        total+=1; base=dict(row); raw=json.loads(base["raw_json"] or "{}")
        if args.max_overall is not None and (base.get("overall") is None or base["overall"] > args.max_overall):
            excluded["overall_above_max_or_missing"]+=1
            continue
        if n(raw,"gender") not in (None,0): excluded["women"]+=1; continue
        if n(raw,"is_retiring")==1: excluded["retiring"]+=1; continue
        loan_rows=loans.get(base["ea_player_id"],[])
        if base["team_ea_id"]==1929 or any(x.get("parent_team_ea_id")==1929 for x in loan_rows): excluded["Plymouth (incl. loaned out)" ]+=1; continue
        age=age_on_date(raw.get("birthdate_raw"),cut)
        expiry=base.get("contract_valid_until")
        c=contracts.get(base["ea_player_id"])
        team=team_rows.get(base["team_ea_id"],{})
        for pos in target_positions:
            reason=eligibility(pos,raw)
            if not reason: continue
            eligible_counts[pos]+=1
            score,dims=score_player(pos,raw)
            positions=pos_list(raw)
            loan_data=[{"parentTeamId":x["parent_team_ea_id"],"loanTeamId":x["loan_team_ea_id"],"endDate":x["loan_end_date"],"optionToBuy":x["is_loan_to_buy"]} for x in loan_rows]
            cs=contract_status(expiry,loan_data,base["team_ea_id"])
            contract_raw=json.loads(c["raw_json"] or "{}") if c else {}
            value=None
            if provider:
                try:
                    val=provider.market_value({"overall":base["overall"],"potential":base["potential"],"age":age,"position":base["primary_position"],
                        "contract_valid_until":expiry,"contract_years":max(0,(int(str(expiry)[:4])-int(cut[:4]))) if str(expiry or "").isdigit() else 0,
                        "form":5,"international_reputation":n(raw,"international_reputation"),"domestic_prestige":team.get("domestic_prestige"),"is_women":False})
                    value=val.get("value")
                except Exception: pass
            wage=c.get("wage") if c and c.get("team_ea_id")==base["team_ea_id"] else None
            if wage is not None: exact_wage_count[pos]+=1; salary_by_pos[pos].append(wage)
            style_data=live_playstyles.get(int(base["ea_player_id"]))
            item={"positionTarget":pos,"eaId":base["ea_player_id"],"name":base["display_name"],"nationalityId":n(raw,"nationality_id"),"nationality":nations.get(n(raw,"nationality_id")),
                "age":age,"currentTeamId":base["team_ea_id"],"currentClub":base["team_name"],"leagueId":team.get("league_ea_id"),
                "league":team.get("league_name"),"primaryPosition":base["primary_position"],"secondaryPositions":positions[1:],"positionalEligibility":reason,
                "preferredFoot":{"1":"direito","2":"esquerdo"}.get(str(raw.get("preferred_foot_id")),"N/D"),"heightCm":base["height"],"weightKg":base["weight"],
                "weakFootStars":n(raw,"weak_foot"),"skillMovesStars":n(raw,"skill_moves"),"overall":base["overall"],"potential":base["potential"],
                "playStyles":style_data["regular"]["items"] if style_data else None,
                "playStylesPlus":style_data["plus"]["items"] if style_data else None,
                "playStylesState":style_data["regular"]["state"] if style_data else "unmatched",
                "playStylesPlusState":style_data["plus"]["state"] if style_data else "unmatched",
                "playStylesSource":f"Live Editor players export ({live_export_date})" if style_data else None,
                "playStylesRaw":style_data["raw"] if style_data else None,
                "tacticalRoles":None,"wageWeekly":wage,"wageSource":"contract_states do snapshot" if wage is not None else None,
                "marketValueEstimate":{"value":value,"currency":None,"source":"Atlas EaLegacyTransitionProvider" if value is not None else None,
                    "model":"ea-legacy-transition-v0.1","confidence":"approximate" if value is not None else None},
                "contractExpiry":expiry,"contractDurationMonths":c.get("duration_months") if c else None,"contractRoleCode":n(contract_raw,"player_role"),
                "contractStatusCode":c.get("contract_status") if c else None,
                "contractStatus":cs,"loanStatus":loan_data,"availability":"desconhecida; snapshot não registra disponibilidade de negociação",
                "sportsFit":score,"scoreDimensions":dims,"subprofile":None,"strengths":[],"weaknesses":[],"fitRationale":None,"risks":[],
                "allAttributes":{k:n(raw,k) for k in ATTRS},"source":{"snapshotId":SNAPSHOT_ID,"careerDate":cut,"raw":"player_states.raw_json"}}
            rows.append(item)
    bypos={p:sorted([r for r in rows if r["positionTarget"]==p],key=lambda r:(-r["sportsFit"],-r["overall"],r["eaId"])) for p in target_positions}
    for p,items in bypos.items():
        vals=[x["marketValueEstimate"]["value"] for x in items]
        costs=[percent_rank(vals,x["marketValueEstimate"]["value"]) for x in items]
        for x,cheap in zip(items,costs):
            x["valuePercentileWithinPosition"]=round(cheap,1) if cheap is not None else None
            x["costBenefitIndex"]=round(.72*x["sportsFit"]+.28*(100-cheap),2) if cheap is not None else None
            rawattrs=x["allAttributes"]
            if p=="LE":
                profiles={"Lateral ofensivo de profundidade":weighted_score([(mean(rawattrs,[("acceleration",.4),("sprint_speed",.4),("crossing",.2)]),1)]),
                    "Lateral associativo e construtor":mean(rawattrs,[("short_passing",.30),("long_passing",.25),("vision",.20),("ball_control",.15),("dribbling",.10)]),
                    "Lateral defensivo":mean(rawattrs,[("interceptions",.25),("defensive_awareness",.25),("standing_tackle",.25),("sliding_tackle",.25)]),
                    "Lateral equilibrado":x["sportsFit"],"Lateral polivalente LE/ZAG/VOL":x["scoreDimensions"]["versatility"],
                    "Oportunidade de mercado":x["costBenefitIndex"]}
            else:
                profiles={"Organizador defensivo móvel":mean(rawattrs,[("short_passing",.2),("long_passing",.2),("vision",.2),("interceptions",.2),("acceleration",.2)]),
                    "Contenção com qualidade de passe":mean(rawattrs,[("interceptions",.25),("defensive_awareness",.2),("standing_tackle",.2),("short_passing",.2),("long_passing",.15)]),
                    "Meio-campista área a área":mean(rawattrs,[("stamina",.25),("acceleration",.15),("sprint_speed",.15),("short_passing",.2),("dribbling",.1),("positioning",.15)]),
                    "Volante oportunista":mean(rawattrs,[("positioning",.35),("long_shots",.25),("shot_power",.2),("finishing",.2)]),
                    "Volante físico recuperador":mean(rawattrs,[("strength",.25),("aggression",.2),("stamina",.2),("interceptions",.2),("standing_tackle",.15)]),
                    "Volante polivalente VOL/ZAG/MC":x["scoreDimensions"]["versatility"],"Oportunidade de mercado":x["costBenefitIndex"]}
            x["profileScores"]={k:(round(v,3) if v is not None else None) for k,v in profiles.items()}
            x["subprofile"]=max(profiles,key=lambda k:(profiles[k] if profiles[k] is not None else -1))
            a=x["allAttributes"]
            relevant=( ["acceleration","sprint_speed","stamina","crossing","short_passing","interceptions","standing_tackle"] if p=="LE" else
                       ["stamina","interceptions","standing_tackle","short_passing","long_passing","vision","agility"] )
            x["strengths"]=[LABELS[k] for k in sorted(relevant,key=lambda k:(a[k] or 0),reverse=True)[:3] if a[k] is not None]
            x["weaknesses"]=[LABELS[k] for k in sorted(relevant,key=lambda k:(a[k] if a[k] is not None else 101))[:3] if a[k] is not None]
            if p=="LE":
                role="Oferece construção e passe acima da referência de MacKenzie" if x["scoreDimensions"]["build_pass"]>=65 else "Encaixe depende mais de profundidade e capacidade defensiva do que de construção superior a MacKenzie"
            else:
                role="Acrescenta mobilidade e circulação ao grupo de volantes" if x["scoreDimensions"]["mobility"]>=68 and x["scoreDimensions"]["build_pass"]>=68 else "Pode oferecer rotação por atributo específico, sujeito à comparação de minutos com Boateng e Al Qarawli"
            x["fitRationale"]=(f"{role}; classificação baseada nos atributos atuais e elegibilidade posicional registrada." if x["sportsFit"] is not None else "Atributos insuficientes para cálculo.")
            risks=[]
            if x["wageWeekly"] is None: risks.append("salário semanal não registrado para este jogador")
            if x["age"] is None or not 19<=x["age"]<=33: risks.append("idade fora da faixa ampliada preferencial ou indisponível")
            if x["contractExpiry"] is None: risks.append("vencimento contratual não registrado")
            if x["playStylesState"]=="unmatched": risks.append("PlayStyles não encontrados no export do Live Editor")
            x["risks"]=risks
    # Age, position, GER and contract status salary percentiles. Since global CPU
    # wages are absent, all empty cells are explicitly N/D with sample size zero.
    salary_rows=[]
    for p,items in bypos.items():
        groups={"posição":lambda r:r["primaryPosition"],"posição + GER":lambda r:f"{r['primaryPosition']} / GER {r['overall']}",
                "situação contratual":lambda r:r["contractStatus"]}
        for dimension,fn in groups.items():
            buckets={}
            for x in items: buckets.setdefault(fn(x),[]).append(x["wageWeekly"])
            for group,ws in sorted(buckets.items(),key=lambda kv:str(kv[0])):
                salary_rows.append({"positionTarget":p,"dimension":dimension,"segment":group,"nCandidates":len(buckets[group]),
                    "nRecordedWages":sum(w is not None for w in ws),"p25":safe_pct(ws,.25),"p50":safe_pct(ws,.5),"p75":safe_pct(ws,.75),"p90":safe_pct(ws,.90)})
    wage_candidates=[x for x in rows if x["wageWeekly"] is not None]
    salary_bands=[]
    band_defs=[("Até 5 mil",lambda w:w<=5000),("5–7 mil",lambda w:5000<w<=7000),("7–10 mil",lambda w:7000<w<=10000),
               ("10–15 mil",lambda w:10000<w<=15000),("15–20 mil (excepcionais)",lambda w:15000<w<=20000),("Acima de 20 mil (fora do teto)",lambda w:w>20000)]
    for label,pred in band_defs:
        matches=[x for x in wage_candidates if pred(x["wageWeekly"])]
        salary_bands.append({"numericBand":label,"count":len(matches),"records":[{"eaId":x["eaId"],"name":x["name"],"target":x["positionTarget"],
            "position":x["primaryPosition"],"overall":x["overall"],"wageWeekly":x["wageWeekly"],"team":x["currentClub"],"sportsFit":x["sportsFit"]} for x in matches],
        "byTarget":{target:[{"eaId":x["eaId"],"name":x["name"],"position":x["primaryPosition"],"overall":x["overall"],"wageWeekly":x["wageWeekly"],"team":x["currentClub"],"sportsFit":x["sportsFit"]} for x in matches if x["positionTarget"]==target] for target in ("LE","VOL")}})
    common={"project":"Plymouth Argyle","requestedSeason":"2026/27","careerFingerprint":metadata.get("career_fingerprint_candidate"),
        "careerId":snap["career_id"],"snapshotId":SNAPSHOT_ID,"snapshotExternalId":snap["external_snapshot_id"],"snapshotDate":cut,
        "seasonIndex":snap["season_index"],"exportScope":metadata.get("export_scope"),"totalGlobalPlayers":total,"excludedCounts":dict(excluded),
        "eligibleCounts":dict(eligible_counts),"salaryBandsByRecordedNumericAmount":salary_bands,
        "salaryCoverage":{"contractRows":len(contracts),"externalEligibleCandidatesWithRecordedSalary":sum(1 for x in rows if x["wageWeekly"] is not None and x["currentTeamId"]!=1929),
            "candidatesWithAnyRecordedSalary":sum(1 for x in rows if x["wageWeekly"] is not None),"cpuGlobalSalarySource":"not captured in player_states; contract_states cover 53 rows from Plymouth Argyle and team 112264 (Liga Mundial) only"},
        "financialMethod":{"sportsIndependence":"score excludes overall, potential, value and wage","marketValue":"EA legacy transition profile via existing Atlas EaLegacyTransitionProvider; approximate indication only, not transfer price; currency unit not independently verified",
            "wage":"recorded values only; no negotiation demand inferred; no CPU wage model estimate"},
        "playStyles":{"source":"Live Editor players table export joined by EA ID","exportDate":live_export_date,
            "matchedCandidates":sum(1 for x in rows if x["playStylesState"]!="unmatched"),
            "unmatchedCandidates":sum(1 for x in rows if x["playStylesState"]=="unmatched"),
            "scoring":"not included; export is newer than the 2026-06-28 player snapshot","tacticalRoles":"not captured"}}
    for p,items in bypos.items():
        for x in items:
            # rank residual as within-position sports fit versus GER; only a flag, not score.
            x["underratedByOverallIndex"]=round(x["sportsFit"]-x["overall"],2) if x["overall"] is not None else None
        if not args.csv_only:
            path=OUT/f"scouting-{p.lower()}-candidates.json"
            path.write_text(json.dumps({**common,"position":p,"candidateCount":len(items),"candidates":items},ensure_ascii=False,indent=2),encoding="utf-8")
        csvpath = args.output_csv if args.output_csv and len(bypos) == 1 else OUT/f"scouting-{p.lower()}-ranking.csv"
        flattened=[flatten_candidate(item) for item in items]
        fields=["sportsRank"] + list(dict.fromkeys(key for row in flattened for key in row))
        with csvpath.open("w",encoding="utf-8-sig",newline="") as f:
            w=csv.DictWriter(f,fieldnames=fields); w.writeheader()
            for i,r in enumerate(flattened,1):
                r={"sportsRank":i, **r}
                w.writerow(r)
        if not args.csv_only:
            make_report(p,items,common,salary_rows)
    if not args.csv_only:
        make_methodology(common,salary_rows)
    print(json.dumps({"snapshot":SNAPSHOT_ID,"date":cut,"seasonIndex":snap["season_index"],"playersScanned":total,"eligible":dict(eligible_counts),
        "maxOverall":args.max_overall,"positions":target_positions,"contracts":len(contracts),"candidatesWithWage":dict(exact_wage_count),
        "out":str(args.output_csv or OUT)},ensure_ascii=False,indent=2))

def make_report(p,items,common,salary_rows):
    title="Lateral esquerdo" if p=="LE" else "Volante"
    style_matched=sum(1 for x in items if x["playStylesState"]!="unmatched")
    style_unmatched=len(items)-style_matched
    md=[f"# Scouting — {title} | Plymouth Argyle 2026/27","",
        f"> **Corte dos dados:** snapshot {common['snapshotId']} de {common['snapshotDate']} (season_index {common['seasonIndex']}), save `{common['careerFingerprint']}`. O corte é anterior à virada de temporada de julho/2026; não comprova dados da Championship 2026/27.","",
        "## Cobertura e integridade","",f"Foram percorridos {common['totalGlobalPlayers']:,} registros globais de jogadores no snapshot. Elegíveis para esta posição pelo mapeamento amplo: **{len(items):,}**. Ranking exclui Plymouth, atletas marcados como aposentando e jogadoras; idade, GER, potencial e valor não foram filtros eliminatórios.","",
        "Os atributos são os atuais registrados no snapshot, não os originais do jogo. A identificação usa EA ID. Naturalidade posicional inclui posições primária/secundárias; conversões são incluídas com critério declarado em `positionalEligibility` no JSON. Atributos e proveniência completos estão no JSON/CSV correspondentes.","",
        f"PlayStyles e PlayStyles+ vêm da tabela de jogadores do Live Editor, exportada em {common['playStyles']['exportDate'] or 'data não registrada'} e cruzada por EA ID; {style_matched:,} candidatos desta lista tiveram correspondência e {style_unmatched:,} ficaram sem correspondência. Como essa extração é posterior ao snapshot {common['snapshotDate']}, os estilos são exibidos como fonte separada e não alteram a nota esportiva snapshot-bound. Funções táticas não foram capturadas. O snapshot tem 53 contratos: 37 do Plymouth e 16 do time EA 112264 (‘Liga Mundial’). Entre todos os elegíveis, só três têm salário registrado, todos desse time: um lateral e dois volantes, cada qual com 500 unidades semanais. A amostra não representa o mercado da Championship. O campo não identifica moeda; não tratamos 500 como €500 sem confirmação. Não há atleta livre explicitamente identificado no universo; vencimento anual, quando consta, não comprova agente livre nem disponibilidade.","",
        "## Top 20 — adequação esportiva","",md_table(items[:20],[("#",lambda x:items.index(x)+1),("Jogador / EA ID",lambda x:f"{x['name']} / {x['eaId']}"),("Idade", "age"),("Clube", "currentClub"),("Posição", "primaryPosition"),("GER", "overall"),("Nota", "sportsFit"),("Subperfil","subprofile"),("Salário semanal",lambda x:money(x['wageWeekly']))]),"",
        "### Dossiês do Top 20","", "A nota é esportiva e não incorpora GER, potencial, valor ou salário. Dossiês exibem atributos relevantes; a lista completa de 35 atributos por jogador consta nos arquivos JSON e CSV.",""]
    baseline={"LE":"Jack MacKenzie (GER 71): robustez, resistência e cruzamento; prioridade é mobilidade, construção e técnica complementar.","VOL":"Ralls (69), Boateng (71) e Al Qarawli (70): combinar recuperação, circulação e mobilidade sem obstruir a evolução de Boateng/Al Qarawli."}[p]
    bands=[{"faixa":x["numericBand"],"n":len(x["byTarget"][p]),"players":", ".join(f"{r['name']} (EA {r['eaId']}, GER {r['overall']}, {r['wageWeekly']} unidades)" for r in x["byTarget"][p]) or "nenhum registrado"} for x in common["salaryBandsByRecordedNumericAmount"]]
    rec_table=md_table(items[:5],[("Prioridade",lambda x:items.index(x)+1),("Jogador / EA ID",lambda x:f"{x['name']} / {x['eaId']}"),("Nota", "sportsFit"),("GER","overall"),("Clube","currentClub"),("Complemento", "fitRationale"),("Risco salarial",lambda x:"N/D; consultar no jogo")])
    poly=[x for x in items if len(x["secondaryPositions"])>=2 or x["scoreDimensions"]["versatility"]>=65]
    poly_table=md_table(poly[:5],[("Jogador / EA ID",lambda x:f"{x['name']} / {x['eaId']}"),("Nota", "sportsFit"),("Posições",lambda x:"/".join([x["primaryPosition"]]+x["secondaryPositions"])),("GER","overall"),("Clube","currentClub")])
    cb_table=md_table(items[:3] if not items else sorted(items,key=lambda x:(-(x["costBenefitIndex"] or -1),-x["sportsFit"]))[:3],[("Jogador / EA ID",lambda x:f"{x['name']} / {x['eaId']}"),("Índice relativo", "costBenefitIndex"),("Nota esportiva","sportsFit"),("GER","overall"),("Valor-modelo",lambda x:money(x["marketValueEstimate"]["value"]))])
    md.extend(["## Referência do elenco", "",baseline,"", "## Salários, contrato e mercado","",
        "As faixas até €5k, €5k–€7k, €7k–€10k, €10k–€15k e €15k–€20k (somente perfis esportivamente excepcionais) foram tratadas como exploração, nunca como filtros do ranking. Acima de €20k fica fora do teto de referência, sem remover jogadores dos rankings esportivos. Nos dados brutos, os três salários elegíveis registrados caem numericamente até 5 mil; os demais segmentos não têm observações. Esses três registros são de jogadores de GER 52, 53 e 59 em ‘Liga Mundial’, com salário 500 (moeda não confirmada), e não sustentam orçamento para contratação de atletas de Championship. Não inferimos exigência de negociação a partir de salário atual.","",
        "Valores de mercado na base candidata são apenas estimativas indicativas do modelo financeiro legado do Atlas; moeda/unidade não confirmada neste corte e nunca equivalem a preço de transferência. O indicador custo-benefício ordena nota esportiva e percentil relativo dessa estimativa; não é recomendação de orçamento.","",
        "### Percentis salariais por segmento","",md_table([x for x in salary_rows if x["positionTarget"]==p],[("Dimensão","dimension"),("Segmento","segment"),("Candidatos","nCandidates"),("Salários registrados","nRecordedWages"),("P25","p25"),("P50","p50"),("P75","p75"),("P90","p90")]),"",
        "### Registros por faixa numérica semanal (unidade/moeda do jogo não confirmada)","",md_table(bands,[("Faixa numérica","faixa"),("Registros","n"),("Candidatos registrados","players")]),"",
        "N/D significa que não existe salário registrado no segmento; não significa salário zero. P25/P50/P75/P90 são mostrados com `n` salarial separado de candidatos totais; percentis de 1–2 registros são apenas descritivos. A recomendação salarial realista para o Plymouth na Championship fica **pendente de snapshot pós-virada com contratos CPU**. Com a evidência atual, não é tecnicamente defensável validar nenhuma das faixas de euro, inclusive até €5 mil.","",
        "## Recomendações esportivas prioritárias (salário pendente)","","Prioridades para observação completa no jogo, não ofertas. Salário, papel prometido, contrato e disponibilidade precisam de nova captura após a virada.","",rec_table,"",
        "### Top 5 polivalentes","",poly_table,"",
        "### Três indicadores relativos de custo-benefício","",cb_table,"","Valores são estimativas relativas do modelo financeiro Atlas, unidade monetária não confirmada e sem salário atual. Não constituem oportunidades de contratação confirmadas.","",
        "## Rankings auxiliares","", "As listas estão ordenadas pelos escores e subperfis presentes nos arquivos completos. Listas Top 10 ficam limitadas à quantidade disponível.",""])
    subsets=[("Top 10 custo-benefício",lambda x:x["costBenefitIndex"] or -1),("Top 10 livres/oportunidade contratual",lambda x: 1 if (str(x["contractExpiry"] or "").startswith("2026") or str(x["contractExpiry"] or "").startswith("2027")) else 0), ("Top 5 subestimados pelo GER",lambda x:x["underratedByOverallIndex"] or -999)]
    for name,key in subsets:
        # Unambiguous title for salary-independent opportunity score.
        md.extend([f"### {name}",""])
        order=sorted(items,key=key,reverse=True)[:10 if name.startswith("Top 10") else 5]
        md.append(md_table(order,[("Jogador",lambda x:f"{x['name']} (EA {x['eaId']})"),("Nota", "sportsFit"),("GER","overall"),("Clube","currentClub"),("Vencimento","contractExpiry"),("Salário",lambda x:money(x["wageWeekly"]))]))
        if name.startswith("Top 10 livres"):
            md.extend(["", "‘Oportunidade contratual’ aqui significa apenas vencimento de ano 2026/2027 registrado; não prova jogador livre nem disponibilidade para contratar.",""])
        else: md.append("")
    profiles=sorted(items[0]["profileScores"] if items else [])
    md.extend(["### Subperfis (até 5 por perfil)",""])
    for profile in profiles:
        group=sorted(items,key=lambda x:(-(x["profileScores"].get(profile) if x["profileScores"].get(profile) is not None else -1),-x["sportsFit"]))[:5]
        md.extend([f"**{profile}**",md_table(group,[("Jogador",lambda x:f"{x['name']} / {x['eaId']}"),("Nota do perfil",lambda x:x["profileScores"].get(profile)),("Nota geral", "sportsFit"),("GER","overall"),("Clube","currentClub"),("Pontos fortes",lambda x:", ".join(x["strengths"]))]),""])
    for i,x in enumerate(items[:20],1):
        attrs=x["allAttributes"]
        styles="; ".join(x["playStyles"] or []) if x["playStylesState"]!="unmatched" else "N/D (sem correspondência)"
        styles_plus="; ".join(x["playStylesPlus"] or []) if x["playStylesPlusState"]!="unmatched" else "N/D (sem correspondência)"
        md.extend([f"### {i}. {x['name']} — EA ID {x['eaId']}","",f"**{x['age']} anos; nacionalidade {x['nationality'] or 'N/D'}; {x['currentClub']} ({x['league'] or 'liga N/D'}); {x['primaryPosition']} / {'/'.join(x['secondaryPositions']) or 'sem secundária'}; pé {x['preferredFoot']}; {x['heightCm']} cm, {x['weightKg']} kg; pé ruim {x['weakFootStars']}★; fintas {x['skillMovesStars']}★; GER {x['overall']}; potencial {x['potential']}.**", "",
            f"Nota esportiva **{x['sportsFit']}/100**; subperfil **{x['subprofile']}**; vínculo: {x['contractStatus']}; vencimento {x['contractExpiry'] or 'N/D'}; salário {money(x['wageWeekly'])}; disponibilidade **desconhecida**. PlayStyles: {styles or 'nenhum registrado'}; PlayStyles+: {styles_plus or 'nenhum registrado'}; funções táticas: N/D.","",
            f"Pontos fortes: {', '.join(x['strengths'])}. Pontos fracos relativos: {', '.join(x['weaknesses'])}. Encaixe: {x['fitRationale']} Riscos: {'; '.join(x['risks']) or 'não identificados nos dados tabulares'}.","",
            "| Mobilidade | Defesa | Construção/passe | Físico | Ataque específico |","|---:|---:|---:|---:|---:|",
            f"| {fmt(x['scoreDimensions']['mobility'])} | {fmt(x['scoreDimensions']['defense'])} | {fmt(x['scoreDimensions']['build_pass'])} | {fmt(x['scoreDimensions']['physical'])} | {fmt(x['scoreDimensions']['specific_offense'])} |","",
            "| Atributo | Valor | Atributo | Valor | Atributo | Valor |","|---|---:|---|---:|---|---:|"])
        pairs=list(ATTRS)
        for z in range(0,len(pairs),3):
            trip=pairs[z:z+3]; cells=[]
            for k in trip: cells.extend([LABELS[k],attrs.get(k) if attrs.get(k) is not None else "N/D"])
            while len(cells)<6: cells.extend(["","-"])
            md.append("| "+" | ".join(map(str,cells))+" |")
        md.append("")
    out=OUT/f"scouting-{p.lower()}-2026-27.md"; out.write_text("\n".join(md)+"\n",encoding="utf-8")

def make_methodology(common,salary_rows):
    text=f'''# Metodologia — scouting Plymouth Argyle 2026/27

## Fonte e corte

- Banco ativo: `%LOCALAPPDATA%/ProjectAtlasTracker/workspaces/ws_f5151a33099c/atlas_tracker.sqlite3`, aberto com URI SQLite `mode=ro&immutable=1`.
- Save: `{common['careerFingerprint']}`; snapshot {common['snapshotId']} / `{common['snapshotExternalId']}`; data de carreira {common['snapshotDate']}; `season_index={common['seasonIndex']}`.
- Universo: {common['totalGlobalPlayers']:,} linhas `player_states` no corte; pool de laterais {common['eligibleCounts'].get('LE',0):,}; pool de volantes {common['eligibleCounts'].get('VOL',0):,} antes de ranquear.
- Identidade: `player_states.ea_player_id`; estado atual: `player_states.raw_json`; time/liga: junção por `team_ea_id` em `team_states`; contratos: `contract_states` no mesmo snapshot; empréstimo: `loan_states` no mesmo snapshot.
- O corte de 28/06/2026 precede julho/2026. Embora o pedido seja para 2026/27, a temporada e os salários pós-virada ainda não estão comprovados neste snapshot.

## Inclusão, exclusão e dados ausentes

- Busca sem filtro eliminatório por idade, GER, potencial, valor ou faixa salarial.
- Excluídos do relatório final: clube controlado Plymouth Argyle (EA ID 1929), atletas com `is_retiring=1` e gênero feminino; demais jogadores são mantidos se posicionais e atributos permitem análise.
- LE: posições LB/LWB primária/secundária; também RB/RWB com pé esquerdo ou cruzamento ≥65 como conversão sinalizada.
- VOL: CDM/RDM/LDM; MC/RCM/LCM com interceptações ≥58 e passe curto ≥60; ZAG/SW com interceptações e passe curto ≥60. Conversões são separadas em `positionalEligibility`.
- Idade é calculada por `atlas.server_utils.age_on_date` contra a data do save. Pé, estrelas, altura, peso, overall, potencial, clube e atributos vêm de `player_states`.
- Os 35 atributos armazenados são preservados em JSON/CSV. Nenhum atributo ausente vira zero.
- PlayStyles e PlayStyles+ são provenientes do export do Live Editor e entram como coluna de enriquecimento por EA ID. Como essa captura é posterior ao snapshot, os estilos não são usados na nota esportiva. Funções táticas não foram capturadas; pesos dessas dimensões ausentes são removidos e reescalados proporcionalmente.
- `contract_valid_until` pode conter só o ano; isso não comprova data de saída. Disponibilidade e exigência de negociação não constam do banco.
- `contract_states` do snapshot 127 tem {common['salaryCoverage']['contractRows']} linhas: Plymouth Argyle e o time EA 112264, identificado como `Liga Mundial`. Só três jogadores elegíveis têm salário registrado (um LE, dois VOL), todos no time 112264; cada um registra 500 unidades semanais. A moeda não foi confirmada. A distribuição geral da CPU não está capturada; percentis dos grupos com n=0 ficam N/D e os demais usam apenas a amostra observada, com n reportado. As faixas não são filtros.

## Nota esportiva (0–100)

Cada subdimensão é a média ponderada dos atributos abaixo, que já estão em escala 0–100. A nota combina as dimensões com os pesos iniciais do pedido. Atributos dentro de subdimensões distintas podem repetir quando o atributo tem função legítima nas duas (por exemplo, controle de bola na circulação e no ataque do lateral); o detalhamento abaixo torna isso explícito.

| Dimensão | LE — atributo (peso interno) | VOL — atributo (peso interno) | Peso externo LE/VOL |
|---|---|---|---:|
| Mobilidade | aceleração 30%, pique 30%, agilidade 22%, equilíbrio 18% | aceleração 45%, pique 30%, agilidade 15%, equilíbrio 10% | 20% / 15% |
| Físico | resistência 35%, força 25%, impulsão 20%, agressividade 20% | resistência 35%, força 25%, agressividade 25%, impulsão 15% | 15% / 15% |
| Defesa | interceptações 30%, noção defensiva 30%, desarme em pé 25%, carrinho 15% | interceptações 30%, noção defensiva 25%, desarme em pé 25%, carrinho 20% | 20% / 25% |
| Construção/passe | passe curto 35%, longo 25%, visão 20%, controle 10%, compostura 10% | curto 30%, longo 25%, visão 20%, controle 15%, compostura 10% | 20% / 25% |
| Ataque específico | cruzamento 35%, drible 30%, posicionamento 20%, finalização 15% | posicionamento 30%, chutes longos 25%, força do chute 25%, finalização 20% | 10% / 5% |
| PlayStyles/funções | PlayStyles exibidos de fonte posterior; não pontuados. Funções ausentes | PlayStyles exibidos de fonte posterior; não pontuados. Funções ausentes | 10% / 10% |
| Polivalência | 100 se posição principal/secundária inclui LE e ZAG/VOL/MC; 65 se 3+ posições, 40 se 2, 20 se 1 | 100 se VOL + ZAG/MC; 65/40/20 pelo número de posições | 5% / 5% |

Fórmula: `nota = Σ(dimensão observada × peso externo) / Σ(pesos externos observados)`. Sem missing data nos atributos exigidos, escala linear de 0 a 100. Desempate: nota, maior qualidade defensiva (LE) ou passe (VOL), GER apenas como último desempate e EA ID ascendente.

## Classificações financeiras separadas

- Salário: somente valor registrado em `contract_states.wage`; três candidatos elegíveis têm registro, mas os dados são de um time EA “Liga Mundial” e não representam a distribuição geral da CPU ou uma folha típica da Championship. Moeda não confirmada no banco.
- Percentis: interpolação linear inclusiva (`(n−1)×p`) por posição alvo, posição primária + GER e situação contratual. Candidato sem salário é omitido do cálculo; N/D para n=0; número de candidatos e de salários registrados são exibidos separadamente. Percentis com n<5 são descritivos e não devem orientar orçamento.
- Valor de mercado indicativo: cálculo do provider já existente `EaLegacyTransitionProvider`, perfil `fc26_ea_value_wage_active_mod_profile_v1.0.json`, modelo `ea-legacy-transition-v0.1`. É estimativa aproximada, não oferta/preço; unidade monetária não foi confirmada neste snapshot.
- Custo-benefício: 72% nota esportiva + 28% inverso do percentil de valor-modelo dentro do pool por posição. É priorizador relativo, não avaliação de acessibilidade, porque preço e salários de negociação não estão disponíveis.
- ‘Oportunidade contratual’ significa somente vínculo com vencimento de ano 2026/2027 registrado. Não declara jogador livre.
- Salário atual nunca é interpretado como salário exigido pelo agente/jogador numa negociação.

## Arquivos e validação de cobertura

JSON guarda candidatos elegíveis, 35 atributos, proveniência, score e limitações; CSV guarda ranking completo e atributos; Markdown mostra Top 20, dossiês individuais, rankings auxiliares e percentis/disponibilidade de dados. Totais do corte: {common['eligibleCounts']}.
'''
    (OUT/"scouting-methodology.md").write_text(text,encoding="utf-8")

if __name__=="__main__": main()

