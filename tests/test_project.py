import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
from decimal import Decimal

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from project import apply_project, fetch_items, prepare_project, graphql
from generate import validate, overall_progress


def item(id, component=None, status=None, kind="ISSUE", archived=False):
    return {"id": id, "type": kind, "isArchived": archived,
            "content": {"milestone": {"title": component} if component else None},
            "status": {"name": status} if status else None}


class ProjectTests(unittest.TestCase):
    def setUp(self):
        self.raw = json.loads((ROOT / "status.json").read_text())

    def test_grouped_weighted_progress(self):
        items = [item("1", "Protocol Specification", "Done"),
                 item("2", "Protocol Specification", "Todo"),
                 item("3", "Core Runtime", "Done"),
                 item("4", "Core Runtime", "Done", kind="PULL_REQUEST"),
                 item("5", "Core Runtime", "Todo", archived=True)]
        result = validate(apply_project(self.raw, items))
        self.assertEqual(result["components"][0]["progress"], Decimal(50))
        self.assertEqual(result["components"][1]["progress"], Decimal(100))
        self.assertEqual(len(result["components"]), 2)
        self.assertEqual(result["components"][0]["done"], 1)
        self.assertEqual(result["components"][0]["total"], 2)
        self.assertEqual(overall_progress(result["components"]), Decimal(200)/Decimal(3))
        self.raw["project"]["weighting"] = "milestones"
        result = validate(apply_project(self.raw, items))
        self.assertEqual(overall_progress(result["components"]), Decimal(4000)/Decimal(55))

    def test_unassigned_and_new_components(self):
        result = validate(apply_project(self.raw, [item("1", None, "Done"), item("2", "New", "Todo")]))
        groups = {c["name"]: c for c in result["components"]}
        self.assertEqual(groups["Unassigned"]["progress"], 100)
        self.assertEqual(groups["New"]["progress"], 0)
        self.assertEqual(overall_progress(result["components"]), 50)

    def test_empty_and_redacted(self):
        result = validate(apply_project(self.raw, []))
        self.assertEqual(overall_progress(result["components"]), 0)
        self.assertEqual(result["footer"], "No active project tasks")
        with self.assertRaises(ValueError):
            apply_project(self.raw, [item("1", kind="REDACTED")])

    def test_pagination_with_duplicates(self):
        seen = []
        def request(variables, token):
            seen.append(variables["cursor"])
            if variables["cursor"] is None:
                return {"nodes": [item("1")], "pageInfo": {"hasNextPage": True, "endCursor": "next"}}
            return {"nodes": [item("1"), item("2")], "pageInfo": {"hasNextPage": False}}
        result = fetch_items(prepare_project(self.raw), token="mock", request=request)
        self.assertEqual(seen, [None, "next"])
        self.assertEqual([x["id"] for x in result], ["1", "2"])

    def test_missing_token(self):
        with patch.dict("os.environ", {}, clear=True), self.assertRaises(ValueError):
            fetch_items(prepare_project(self.raw))

    def test_unknown_done_status(self):
        def request(variables, token):
            return {"nodes": [], "pageInfo": {"hasNextPage": False}, "status_options": ["Todo", "Closed"]}
        with self.assertRaises(ValueError):
            fetch_items(prepare_project(self.raw), token="mock", request=request)

    def test_archived_option(self):
        self.raw["project"]["include_archived"] = True
        def request(variables, token):
            self.assertEqual(variables["states"], ["NOT_ARCHIVED", "ARCHIVED"])
            return {"nodes": [item("1", "SDK", "Done", archived=True)], "pageInfo": {"hasNextPage": False}}
        items = fetch_items(prepare_project(self.raw), token="mock", request=request)
        self.assertEqual(overall_progress(validate(apply_project(self.raw, items))["components"]), 100)

    def test_draft_and_optional_pull_request(self):
        items = [item("1", kind="DRAFT_ISSUE", status="Done"),
                 item("2", "SDK", "Done", kind="PULL_REQUEST"),
                 item("3", "SDK", "Todo")]
        result = validate(apply_project(self.raw, items))
        self.assertEqual(result["components"][0]["total"], 1)
        self.assertEqual(result["components"][1]["name"], "Unassigned")
        self.raw["project"]["include_pull_requests"] = True
        result = validate(apply_project(self.raw, items))
        self.assertEqual(result["components"][0]["total"], 2)
        self.assertEqual(result["components"][0]["progress"], 50)

    def test_inaccessible_content(self):
        row = item("1", "SDK", "Done")
        row["content"] = None
        with self.assertRaises(ValueError):
            apply_project(self.raw, [row])

    def test_invalid_manual_weights(self):
        self.raw["milestone_weights"]["SDK"] = -1
        with self.assertRaises(ValueError):
            apply_project(self.raw, [item("1", "SDK", "Done")])
