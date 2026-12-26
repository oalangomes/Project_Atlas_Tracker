"""Shared assertions for transport projections with an independent oracle."""

from tests.sports_parity import diff, index_unique


def assert_product(case, http, mcp, expected):
    case.assertEqual(diff(http, mcp), [], "HTTP and MCP disagree")
    case.assertEqual(diff(expected, http), [], "HTTP differs from the fixture oracle")
    case.assertEqual(diff(expected, mcp), [], "MCP differs from the fixture oracle")


def collect_domain_facts(rows):
    return index_unique(rows, lambda row: row["item_id"])
