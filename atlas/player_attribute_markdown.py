"""Export the same filtered snapshot report shown in the interface."""
from __future__ import annotations

from typing import Any

from .player_attribute_labels import LABELS


def attribute_markdown_download(report: dict[str, Any], language: str = "pt-BR") -> dict[str, str]:
    index = {"pt-BR": 0, "en-GB": 1, "es-ES": 2}[language]
    def t(key: str) -> str:
        return LABELS[key][index]
    def text(value: Any) -> str:
        return str(value).replace("|", "\\|").replace("\r", " ").replace("\n", " ") if value is not None else "—"
    def amount(value: Any) -> str:
        if value is None:
            return "—"
        number = f"{value:,.0f}"
        if language != "en-GB":
            number = number.replace(",", ".")
        return f"€ {number}"
    def point(value: Any) -> str:
        return f"{value['date']} · #{value['snapshotId']}" if value else t("missing")
    def comparison(c: dict[str, Any], current_label: str = "current") -> list[str]:
        rows = [f"{t('initial')}: {point(c['initial'])} · {t(current_label)}: {point(c['current'])}", "",
                f"| {t('attribute')} | {t('initial')} | {t(current_label)} | Δ |", "| --- | ---: | ---: | ---: |"]
        for key in ("overall", "potential", *(k for fields in report["groups"].values() for k in fields)):
            v = c["values"][key]
            delta = f"{v['delta']:+d}" if v["delta"] is not None else "—"
            rows.append(f"| {t(key)} | {text(v['initial'])} | {text(v['current'])} | {delta} |")
        return rows
    def player_styles(player: dict[str, Any]) -> list[str]:
        saved = player.get("savePlayStyles") or {}
        live_available = (report.get("savePlayStyles") or {}).get("state") == "available" and saved.get("state") == "recorded"
        rows = [f"### {t('psTitle')}", ""]
        for level, label in (("regular", "psRegular"), ("plus", "psPlus")):
            live = saved.get(level) if live_available else None
            value = live if live and live.get("state") != "absent" else (player["comparison"].get("playStyles") or {}).get(level, {}).get("current")
            if not value or value["state"] == "absent":
                names = t("missing")
            else:
                names = ", ".join(value["items"]) or t("psNone" if value["state"] == "recorded" else "missing")
            rows.append(f"- {t(label)}: {text(names)}")
        return rows + [""]
    lines = [f"# {t('title')} — {text(report['teamName'])}", "",
             f"{t('cutoff')}: {report['snapshotCareerDate']} · #{report['snapshotId']} · {t(report['scope'])}",
             f"{t('period')}: {report['period']['startMonth']} → {report['period']['endMonth']}",
             f"{t('search')}: {text(report['search']) or '—'}", "", t("note"), "", t("source"), ""]
    if not report["players"]:
        lines += [t("empty"), ""]
    for player in report["players"]:
        lines += [f"## {text(player['name'])} · {player['playerEaId']}", "",
                  f"{t('position')}: {text(player['position'])} · {t('age')}: {text(player['age'])} · {t(player['status'])}", ""]
        if player["partialSeason"]:
            lines += [f"{t('partial')}: {point(player['comparison']['initial'])}", ""]
        if player["includesBeforeClub"]:
            lines += [t("beforeClub"), ""]
        if not player["currentRecorded"]:
            lines += [f"{t('noCurrent')}. {t('lastObserved')}: {point(player['lastObserved'])}", ""]
        lines += comparison(player["comparison"]) + [""]
        lines += player_styles(player)
        if "contract" in player:
            c = player["contract"]
            lines += [f"### {t('contract')}", ""]
            if c["state"] != "recorded":
                lines += [t("noContract" if c["state"] == "absent" else "partialContract"), ""]
            remaining = c["remaining"]
            time = (t("expired") if remaining and remaining["expired"] else
                    f"{t('approx')} {remaining['years']} {t('years')}" if remaining and remaining["precision"] == "year" else
                    f"{remaining['days']} {t('days')}" if remaining else "—")
            market = player["market"]
            fields = [("club", c["teamName"] or c["teamEaId"]), ("wage", amount(c["weeklyWage"])),
                      ("annualWage", amount(c["annualWage"])), ("signed", c["signedDate"]),
                      ("duration", f"{c['durationMonths']} {t('months')}" if c["durationMonths"] is not None else None),
                      ("expiry", c["expires"]), ("remaining", time),
                      ("role", t(f"role{c['role']}") if c["role"] else None), ("signingBonus", amount(c["signingBonus"])),
                      ("market", amount(market["value"]) if market else None)]
            lines += [f"- {t(k)}: {text(v)}" for k, v in fields]
            lines += ["", t("roleNote")]
            if remaining and remaining["precision"] == "year":
                lines += [t("yearOnly")]
            if market:
                lines += [f"{text(market['modelId'])} · {market['date']} · #{market['snapshotId']}"]
            else:
                lines += [t("marketMissing")]
            for loan in c["loans"]:
                lines += [f"{t('loan')}: {text(loan['parentTeamName'] or loan['parentTeamId'])} → {text(loan['loanTeamName'] or loan['loanTeamId'])} · {text(loan['endDate'])}",
                          f"{t('optionToBuy')}: {t('missing') if loan['optionToBuy'] is None else t('yes' if loan['optionToBuy'] else 'no')}"]
            lines.append("")
        lines += [f"### {t('monthDetail')}", ""]
        for month in player["months"]:
            lines += [f"#### {month['month']}", ""]
            if month["state"] == "absent":
                lines += [t("missing"), ""]
                continue
            if month["partial"]:
                lines += [t("partialMonth"), ""]
            lines += comparison(month["comparison"], "final") + [""]
    return {"fileName": f"Atlas_attributes_{report['careerId']}_{report['snapshotId']}_{report['scope']}_{report['period']['startMonth']}_{report['period']['endMonth']}.md",
            "content": "\n".join(lines)}
