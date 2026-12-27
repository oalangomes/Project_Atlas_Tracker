import unittest

from atlas.competition_payroll import payroll_distribution


class CompetitionPayrollTest(unittest.TestCase):
    def test_distribution_keeps_zero_and_does_not_fill_missing(self):
        self.assertEqual(payroll_distribution([0, 2000, 8000, 10000]), {
            'averageWeeklyWage': 5000, 'medianWeeklyWage': 5000,
            'minimumWeeklyWage': 0, 'maximumWeeklyWage': 10000,
        })
        self.assertTrue(all(value is None for value in payroll_distribution([]).values()))

    def test_single_observation(self):
        self.assertEqual(set(payroll_distribution([3500]).values()), {3500})
