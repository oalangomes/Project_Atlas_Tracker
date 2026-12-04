"""Explicit CLI receipt checks preserve source data and distinguish structural status."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

from atlas.derived_state_audit import audit_derived_states, derived_state_markdown
from atlas.derived_inputs import derived_input_fingerprints
from tests import test_visibility_derivatives as fixtures

ROOT = Path(__file__).resolve().parents[1]


class ReceiptCliTests(unittest.TestCase):
    def setUp(self):
        fixture = fixtures.VisibilityDerivativeTests()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        self.fixture, self.service, self.db = fixture, fixture.b, fixture.b.database
        self.settings = json.loads(fixture.preference.read_text())

    def test_auditor_and_cli_keep_structural_and_receipt_results_explicit(self):
        with self.db.connect() as conn, patch('atlas.derived_inputs.derived_input_fingerprints', wraps=derived_input_fingerprints) as calculate:
            report = audit_derived_states(conn, 1, 2, settings=self.settings, include_inputs=True, verify_receipts=True)
        self.assertEqual([call.args[1] for call in calculate.call_args_list], [2, 1])
        self.assertEqual(report['status'], 'unverified')  # Existing structural contract.
        self.assertEqual(report['generationReceipts']['status'], 'verified')
        self.assertIn('Comprovantes da geração', derived_state_markdown(report))
        folder = self.db.path.parent
        output = folder / 'verified.json'
        command = [sys.executable, str(ROOT / 'scripts/audit_derived_states.py'), '--database', str(self.db.path),
                   '--verify-receipts', '--output', str(output)]
        for options in ([], ['--snapshot-id', '2'], ['--settings', str(self.fixture.preference)]):
            failure = subprocess.run(command + options, capture_output=True)
            self.assertNotEqual(failure.returncode, 0)
            self.assertFalse(output.exists())
        before = hashlib.sha256(self.db.path.read_bytes()).hexdigest()
        completed = subprocess.run(command + ['--snapshot-id', '2', '--settings', str(self.fixture.preference)], capture_output=True)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertEqual(json.loads(completed.stdout)['receiptStatus'], 'verified')
        self.assertEqual(json.loads(output.read_text(encoding='utf-8'))['generationReceipts']['status'], 'verified')
        self.assertEqual(hashlib.sha256(self.db.path.read_bytes()).hexdigest(), before)



if __name__ == "__main__":
    unittest.main()
