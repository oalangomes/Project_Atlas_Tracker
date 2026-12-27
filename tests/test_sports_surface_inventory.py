import ast
import copy
import json
import unittest
from threading import Event
from unittest.mock import patch

from atlas.server_http import ApiHandler
from tests.sports_surface_inventory import (
    OPTION_FAMILY, assert_inventory_current, candidate_targets, catalogs, discover_http, discover_mcp, list_tools,
    inventory_rows, legacy, load_manifest, methods, pending_pairs, remote_paths, source, unclassified,
    validate_manifest,
)


class SportsSurfaceInventoryTests(unittest.TestCase):
    def test_manifest_matches_discovery(self):
        http, mcp = assert_inventory_current(load_manifest())
        self.assertTrue(http)
        self.assertTrue(mcp)

    def test_finite_language_and_conditional_depth_variants_are_registered(self):
        http = discover_http()
        attribute_variants = http[("desktop.local", "/api/careers/{id}/sporting-reports/attributes")]["variants"]
        self.assertTrue(any("format=json" in value and "language=en-GB" in value for value in attribute_variants))
        self.assertIn("format=markdown,language=es-ES,period=month,scope=youth,search=query,view=snapshot",
                      attribute_variants)
        performance = http[("desktop.local", "/api/careers/{id}/sporting-reports")]["variants"]
        self.assertIn("format=json,period=union,view=snapshot", performance)
        mcp = discover_mcp()
        reports = mcp[("evolution.managed.read", "get_sporting_report")]["variants"]
        self.assertIn("language=es-ES,period=month,report=attributes,scope=youth,search=query,section=markdown",
                      reports)
        depth = mcp[("evolution.managed.read", "get_current_squad")]["variants"]
        self.assertTrue(any("section=depth" in value and "position=required" in value for value in depth))

    def test_remote_get_cannot_be_reclassified_as_write(self):
        tree = source("atlas/remote_web.py")
        handler = methods(tree, "RemoteHandler")["do_GET"]
        call = next(node for node in ast.walk(handler) if isinstance(node, ast.Call)
                    and ast.unparse(node.func) == "self._remote_request")
        call.keywords[0].value = ast.Constant(value=True)
        with self.assertRaisesRegex(ValueError, "do_GET"):
            remote_paths(tree)

    def test_match_variants_keep_desktop_filters_out_of_remote_catalog(self):
        http = discover_http()
        path = "/api/snapshots/{id}/matches"
        self.assertIn("fixture_state=scheduled,view=calendar", http[("desktop.local", path)]["variants"])
        self.assertEqual(http[("remote.owner", path)]["variants"], ["view=omitted"])
        self.assertEqual(http[("remote.owner", path)]["denied_views"], ["calendar", "tactics"])
        mcp = discover_mcp()
        self.assertIn("fixture_state=scheduled", mcp[("evolution.managed.read", "list_matches")]["variants"])
        manifest = load_manifest()
        targets = candidate_targets(manifest)
        self.assertIn("mcp:evolution.managed.read:get_tactical_metrics:selection=period",
                      targets[f"http:desktop.local:{path}:view=tactics"])
        self.assertNotIn("mcp:evolution.managed.read:get_tactical_metrics:selection=fixture",
                         targets[f"http:desktop.local:{path}:view=tactics"])

    def test_collective_candidates_match_product_and_window_in_both_directions(self):
        manifest = load_manifest()
        targets = candidate_targets(manifest)
        path = "/api/careers/{id}/sporting-reports/collective"
        http = f"http:desktop.local:{path}:period=disjoint,product=evolution"
        mcp = "mcp:evolution.managed.read:get_sporting_report:period=disjoint,product=evolution,report=performance,section=collective"
        self.assertIn(mcp, targets[http])
        self.assertEqual(targets[mcp], [http])
        self.assertTrue(all("product=evolution" in peer and "period=disjoint" in peer for peer in targets[http]))
        self.assertFalse(any(key.startswith((f"http:remote.owner:{path}:", "mcp:evolution.player."))
                             and (path in key or "section=collective" in key) for key in targets))

    def test_new_intelligence_query_key_causes_manifest_drift(self):
        original_source = source

        def changed(relative):
            tree = original_source(relative)
            if relative == "atlas/server_http.py":
                method = methods(tree, "ApiHandler")["_intelligence"]
                method.body.append(ast.If(test=ast.Compare(
                    left=ast.Constant(value="key"), ops=[ast.In()], comparators=[ast.Name(id="query", ctx=ast.Load())]
                ), body=[ast.Pass()], orelse=[]))
            return tree

        with patch("tests.sports_surface_inventory.source", side_effect=changed):
            with self.assertRaisesRegex(AssertionError, "nested_query_fields"):
                assert_inventory_current(load_manifest())

    def test_get_intelligence_key_behavior_uses_real_dispatch_with_stubbed_service(self):
        handler = object.__new__(ApiHandler)
        handler.remote_request = True
        handler.headers = {}
        handler.server = unittest.mock.Mock()
        service = unittest.mock.Mock()
        service.catalog.return_value = {"fixture": "stub"}
        handler.server.intelligence_service.return_value = service
        handler._json = unittest.mock.Mock()
        handler._api_get("/api/intelligence", {"career_id": ["1"], "key": ["accepted-but-ignored"]})
        service.catalog.assert_called_once_with(1)
        service.detail.assert_not_called()
        handler._json.assert_called_once_with({"fixture": "stub"}, apply_presentation=False)
        edition = "a" * 32
        service.detail.return_value = {"fixture": "edition"}
        handler._api_get(f"/api/intelligence/{edition}", {"career_id": ["1"]})
        service.detail.assert_called_once_with(edition, 1)
        handler._json.assert_called_with({"fixture": "edition"}, apply_presentation=False)

    def test_legacy_protocol_version_removal_causes_manifest_drift(self):
        with patch.object(legacy, "VERSIONS", legacy.VERSIONS[:-1]):
            with self.assertRaisesRegex(AssertionError, "protocol_versions"):
                assert_inventory_current(load_manifest())

    def test_sample_default_contract_reaches_real_get_dispatch(self):
        handler = object.__new__(ApiHandler)
        handler._json = unittest.mock.Mock()
        handler._api_get("/api/indicators/catalog", {})
        value = handler._json.call_args.args[0]
        self.assertIn("indicators", value)
        self.assertFalse(handler._json.call_args.kwargs.get("apply_presentation", True))

    def test_corrupted_tool_metadata_causes_manifest_drift(self):
        original_list = list_tools

        def changed(api, names):
            server, output, descriptors = original_list(api, names)
            if descriptors:
                descriptors[0]["annotations"]["destructiveHint"] = True
            return server, output, descriptors

        with patch("tests.sports_surface_inventory.list_tools", side_effect=changed):
            with self.assertRaisesRegex(AssertionError, "descriptor_hash"):
                assert_inventory_current(load_manifest())

    def test_candidate_refs_resolve_to_authorized_concrete_variants(self):
        manifest = load_manifest()
        rows = {row["id"]: row for row in inventory_rows(manifest)}
        resolved = candidate_targets(manifest)
        for targets in resolved.values():
            for target_id in targets:
                self.assertIn(target_id, rows)
                self.assertTrue(rows[target_id]["profile"])
                self.assertTrue(rows[target_id]["variant"])
        roster = next(row for row in rows.values() if row.get("inventory_id") == "H41" and row["profile"] == "desktop.local"
                      and row["variant"] == "view=roster")
        self.assertFalse(any("get_squad_financial_summary" in target
                             for target in resolved[roster["id"]]))
        finance = next(row for row in rows.values() if row.get("inventory_id") == "M30")
        self.assertNotIn(roster["id"], resolved[finance["id"]])
        foundation = next(row for row in rows.values() if row["operation"] == "fundamento"
                          and "period=month" in row["variant"])
        self.assertTrue(resolved[foundation["id"]])
        self.assertTrue(all("/sporting-reports:format=json,period=month" in target
                            for target in resolved[foundation["id"]]))
        player_tool = next(row for row in rows.values() if row.get("inventory_id") == "M08"
                           and row["profile"] == "evolution.player.read")
        self.assertEqual(resolved[player_tool["id"]], [])
        commission_option = next(row for row in rows.values() if row.get("inventory_id") == "OPTION:comissao")
        self.assertTrue(resolved[commission_option["id"]])

    def test_all_commission_options_are_pending_sports_capabilities(self):
        options = [row for row in inventory_rows(load_manifest()) if row["profile"] == "commission.agent"]
        self.assertEqual({row["operation"] for row in options}, set(OPTION_FAMILY))
        self.assertTrue(all(row["family"] in set("ABCDEF") and row["state"] == "pending" for row in options))

    def test_manifest_validation_rejects_bad_references_fields_exclusions_and_proofs(self):
        base = load_manifest()
        cases = []
        changed = copy.deepcopy(base)
        changed["mcp"][0]["candidate_refs"] = ["H99"]
        changed["mcp"][0]["contracts"][0]["candidate_refs"] = ["H99"]
        cases.append((changed, "unknown candidate reference"))
        changed = copy.deepcopy(base)
        changed["http"][0]["contracts"][0]["profiles"] = []
        cases.append((changed, "empty profiles or variants"))
        changed = copy.deepcopy(base)
        changed["mcp"][0].update(family="A", state="excluded", exclusion="incorrect exclusion")
        cases.append((changed, "sports capability excluded"))
        changed = copy.deepcopy(base)
        changed["mcp"][0]["proof"] = "tests.test_missing.Test.invalid"
        cases.append((changed, "invalid proof"))
        for change, error in (
            ({"family": "F"}, "seed family mismatch"),
            ({"inventory_id": "H99"}, "unknown inventory id"),
            ({"key": []}, "invalid key"),
            ({"origin": None}, "invalid origin"),
            ({"cut_policy": None}, "invalid cut_policy"),
            ({"order": None}, "invalid order"),
            ({"exceptions": None}, "invalid exceptions"),
        ):
            changed = copy.deepcopy(base)
            status = next(record for record in changed["http"] if record["operation"] == "/api/status")
            status.update(change)
            cases.append((changed, error))
        for manifest, expected in cases:
            with self.subTest(expected=expected):
                self.assertTrue(any(expected in error for error in validate_manifest(manifest)))

    def test_inventory_cannot_mark_a_pair_verified_without_functional_proof(self):
        manifest = load_manifest()
        rows = list(inventory_rows(manifest))
        manifest["verified_pairs"] = [{
            channel: next(row["id"] for row in rows if row["channel"] == channel and row["state"] == "pending")
            for channel in ("http", "mcp")
        }]
        with self.assertRaisesRegex(AssertionError, "functional proof"):
            assert_inventory_current(manifest)
        with self.assertRaisesRegex(ValueError, "functional proof"):
            pending_pairs(manifest)

    def test_cannot_exclude_sports_by_reusing_another_operations_seed_id(self):
        for channel, operation, borrowed_id in (
            ("http", "/api/status", "H05"),
            ("mcp", "get_sporting_report", "M02"),
        ):
            with self.subTest(channel=channel):
                manifest = load_manifest()
                record = next(row for row in manifest[channel] if row["operation"] == operation)
                record.update(inventory_id=borrowed_id, family="O", state="excluded", exclusion="incorrect")
                with self.assertRaisesRegex(AssertionError, "seed operation mismatch"):
                    assert_inventory_current(manifest)

    def test_new_and_retired_variants_in_each_channel(self):
        for channel in ("http", "mcp"):
            with self.subTest(channel=channel):
                retained = f"{channel}:squad:depth"
                retired = f"{channel}:squad:full"
                added = f"{channel}:squad:roster"
                self.assertEqual(unclassified({retained, added}, {retained, retired}),
                                 ({added}, {retired}))

    def test_player_profile_cannot_list_private_or_unbound_tools(self):
        for profile, api, names in catalogs():
            if profile not in {"evolution.player.read", "legacy.player"}:
                continue
            with self.subTest(profile=profile):
                self.assertNotIn("get_player_financial_profile", names)
                self.assertNotIn("get_squad_financial_summary", names)
                if profile == "evolution.player.read":
                    self.assertNotIn("get_squad_financial_summary", names)
                    self.assertIn("get_player_profile", names)
                    denied = api.call("get_player_financial_profile", {}, Event())
                    self.assertEqual(denied["status"], "error")
                    self.assertEqual(denied["error"]["code"], "invalid_arguments")

    def test_stdio_denies_direct_private_calls_for_managed_and_player_profiles(self):
        for profile, api, names in catalogs():
            if profile not in {"evolution.managed.read", "evolution.player.read"}:
                continue
            with self.subTest(profile=profile):
                server, output, _ = list_tools(api, names)
                listed = json.loads(output.getvalue().splitlines()[-1])["result"]["tools"]
                listed_names = {item["name"] for item in listed}
                for private_name in ("get_player_financial_profile", "get_squad_financial_summary"):
                    self.assertNotIn(private_name, listed_names)
                    server.message({"jsonrpc": "2.0", "id": 3, "method": "tools/call",
                                    "params": {"name": private_name, "arguments": {}}})
                    response = json.loads(output.getvalue().splitlines()[-1])
                    self.assertEqual(response["error"]["code"], -32602)
