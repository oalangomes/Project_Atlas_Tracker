"""Shared individual rate vocabulary for reports and the read-only sports tools."""

SAVE_PASS_FIELDS = ("through_passes_completed", "lobbed_through_passes_completed",
                    "ground_passes_completed", "lobbed_passes_completed", "set_piece_passes_completed")

GROUP_LABELS = {
    "finalizacao": "Finalização", "criacao": "Criação", "passes": "Passes",
    "posse": "Drible e posse", "defesa": "Defesa", "duelos": "Duelos",
    "disciplina": "Disciplina", "goleiro": "Goleiro",
}
RATE_GROUPS = {
    "finalizacao": {
        "goals_derived": "Gols", "npk_goals": "Gols sem pênaltis", "pk_goals": "Gols de pênalti",
        "fk_goals": "Gols de falta", "npk_expected_goals": "NPK-xG",
        "npk_finishing_delta": "Gols sem pênaltis − NPK-xG", "shots": "Finalizações",
        "shots_on_target": "Finalizações no alvo", "shots_off_target_derived": "Finalizações para fora",
        "shots_blocked": "Finalizações bloqueadas", "tracker_non_set_piece_shots": "Finalizações sem bola parada",
        "offsides": "Impedimentos",
    },
    "criacao": {
        "assists": "Assistências", "secondary_assist": "Assistências secundárias",
        "expected_assists": "xA", "xg_plus_xa": "NPK-xG + xA", "key_passes": "Passes-chave",
        "assists_from_shots": "Assistências de finalização", "assists_from_dummy": "Assistências de corta-luz",
        "crosses_attempted": "Cruzamentos", "crosses_delivered": "Cruzamentos certos",
        "crosses_blocked": "Cruzamentos bloqueados", "corners_won": "Escanteios conquistados",
    },
    "passes": {
        "passes": "Passes", "passes_completed": "Passes certos", "passes_incomplete_derived": "Passes errados",
        "passes_intercepted": "Passes interceptados pelo rival", "offside_passes": "Passes em impedimento",
        "passes_under_pressure": "Passes sob pressão",
        "passes_completed_under_pressure": "Passes certos sob pressão",
        "tracker_completed_through_passes_including_lobbed": "Enfiadas certas, incluindo as altas",
        "through_passes_completed": "Enfiadas certas", "lobbed_through_passes_completed": "Enfiadas altas certas",
        "ground_passes_completed": "Passes rasteiros certos", "lobbed_passes_completed": "Passes altos certos",
        "set_piece_passes_completed": "Passes certos em bola parada",
    },
    "posse": {
        "dribbles": "Dribles", "dribbles_completed": "Dribles certos", "dribbles_failed_derived": "Dribles errados",
        "skillmove_beats": "Adversários superados com fintas", "nutmegs": "Canetas", "knock_ons": "Adiantadas",
        "possession_won": "Posses recuperadas", "possession_lost": "Posses perdidas",
        "possession_balance": "Saldo de posses", "tackled_by_opponent": "Desarmes sofridos",
    },
    "defesa": {
        "tackles": "Desarmes", "stand_tackles": "Desarmes em pé", "stand_tackles_won": "Desarmes em pé ganhos",
        "slide_tackles": "Carrinhos", "slide_tackles_won": "Carrinhos ganhos", "interceptions": "Interceptações",
        "blocks": "Bloqueios", "clearances": "Cortes", "offsides_caused": "Impedimentos provocados",
        "own_goals": "Gols contra",
    },
    "duelos": {
        "offense_duels_attempted": "Duelos ofensivos", "offense_duels_won": "Duelos ofensivos ganhos",
        "defense_duels_attempted": "Duelos defensivos", "defense_duels_won": "Duelos defensivos ganhos",
        "aerial_duels_attempted": "Duelos aéreos", "aerial_duels_won": "Duelos aéreos ganhos",
        "beaten_by_opponent": "Vezes superado pelo rival", "beaten_in_defensive_third": "Superado no terço defensivo",
        "beaten_in_box": "Superado na área", "beat_with_pass": "Superado por passe",
    },
    "disciplina": {
        "fouls_committed": "Faltas cometidas", "fouls_won": "Faltas sofridas", "yellow_card_events": "Amarelos",
        "red_dismissals": "Expulsões", "penalties_committed": "Pênaltis cometidos", "penalties_won": "Pênaltis sofridos",
    },
    "goleiro": {
        "saves": "Defesas", "shots_against": "Chutes enfrentados", "saving_shots_on_target": "Chutes no alvo enfrentados",
        "goals_conceded": "Gols sofridos", "penalty_goals_conceded": "Gols de pênalti sofridos",
        "penalty_saves": "Defesas de pênalti", "punches": "Socos na bola", "dives_at_feet": "Saídas aos pés",
        "saving_crosses": "Cruzamentos interceptados", "save_punch_to_clearance": "Cortes com soco",
        "goalsPrevented": "Gols evitados (xGA − GA)",
    },
}
FOUNDATION = {field: group for group, fields in RATE_GROUPS.items() for field in fields}
RATE_LABELS = {field: label for fields in RATE_GROUPS.values() for field, label in fields.items()}
SOURCE_LABELS = {"matchStats": "MatchStats", "careerFile": "Save", "officialDeltas": "Diferença entre snapshots",
                 "goalkeeperContext": "Contexto do goleiro"}


def rate_record(field, total, minutes, games, appearances):
    return {"foundation": FOUNDATION[field], "total": total, "perGame": total / games,
            "perMinute": total / minutes, "per90": total * 90 / minutes, "minutes": minutes,
            "games": games, "coveragePct": 100 * games / appearances}
