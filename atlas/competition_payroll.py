"""Compact salary distribution for one captured club roster."""
from statistics import mean, median


def payroll_distribution(values):
    return {
        'averageWeeklyWage': mean(values) if values else None,
        'medianWeeklyWage': median(values) if values else None,
        'minimumWeeklyWage': min(values) if values else None,
        'maximumWeeklyWage': max(values) if values else None,
    }
