"""Read GitHub Projects v2 and calculate per-milestone completion."""
from collections import Counter
from decimal import Decimal
import json
import os
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError

QUERY = """
query($owner: String!, $number: Int!, $cursor: String, $status: String!, $states: [ProjectV2ItemArchivedState!]) {
  organization(login: $owner) {
    projectV2(number: $number) {
      statusField: field(name: $status) {
        ... on ProjectV2SingleSelectField { options { name } }
      }
      items(first: 100, after: $cursor, archivedStates: $states) {
        pageInfo { hasNextPage endCursor }
        nodes {
          id
          type
          isArchived
          status: fieldValueByName(name: $status) {
            ... on ProjectV2ItemFieldSingleSelectValue { name }
          }
          content {
            __typename
            ... on Issue { milestone { title } }
            ... on PullRequest { milestone { title } }
          }
        }
      }
    }
  }
}
"""


def graphql(variables, token):
    request = Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": variables}).encode("utf-8"),
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json",
                 "User-Agent": "development-status-generator"},
        method="POST",
    )
    try:
        with urlopen(request, timeout=30) as response:
            result = json.load(response)
    except HTTPError as exc:
        raise ValueError(f"GitHub API HTTP {exc.code}; check project access, token and rate limits") from None
    except URLError:
        raise ValueError("GitHub API connection failed") from None
    if result.get("errors"):
        # Never log the token or raw payload, which can include private project data.
        raise ValueError("GitHub GraphQL query failed; check project access and configuration")
    project = (((result.get("data") or {}).get("organization") or {}).get("projectV2") or {})
    connection = project.get("items")
    if not isinstance(connection, dict):
        raise ValueError("GitHub Project not found or not accessible")
    options = (project.get("statusField") or {}).get("options")
    if not isinstance(options, list):
        raise ValueError("Configured Status field was not found or is not single-select")
    connection["status_options"] = [option["name"] for option in options]
    return connection


def fetch_items(project, token=None, request=graphql):
    token = token or os.environ.get("PROJECT_TOKEN")
    if not token:
        raise ValueError("PROJECT_TOKEN is required to read GitHub Projects")
    variables = {"owner": project["owner"], "number": project["number"],
                 "status": project["status_field"],
                 "cursor": None, "states": ["NOT_ARCHIVED", "ARCHIVED"] if project["include_archived"] else ["NOT_ARCHIVED"]}
    items = []
    ids = set()
    cursors = set()
    while True:
        page = request(variables.copy(), token)
        if not isinstance(page.get("nodes"), list) or not isinstance(page.get("pageInfo"), dict):
            raise ValueError("Invalid GitHub Project response")
        if "status_options" in page:
            available = {name.casefold() for name in page["status_options"]}
            if not {name.strip().casefold() for name in project["done_statuses"]} <= available:
                raise ValueError("Configured done_statuses do not match the project's Status options")
        for item in page["nodes"]:
            if not isinstance(item, dict) or not item.get("id"):
                raise ValueError("Incomplete project item; no image was updated")
            if item["id"] not in ids:
                items.append(item)
                ids.add(item["id"])
        info = page["pageInfo"]
        if not info.get("hasNextPage"):
            return items
        cursor = info.get("endCursor")
        if not cursor or cursor in cursors:
            raise ValueError("GitHub Project pagination did not advance")
        cursors.add(cursor)
        variables["cursor"] = cursor


def prepare_project(raw):
    source = raw.get("project")
    if not isinstance(source, dict):
        raise ValueError("project must be a configuration object")
    owner, number = source.get("owner"), source.get("number")
    if not isinstance(owner, str) or not owner.strip() or type(number) is not int or number < 1:
        raise ValueError("project.owner and positive integer project.number are required")
    project = dict(source)
    for key, default in [("status_field", "Status")]:
        value = project.setdefault(key, default)
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"project.{key} must be a nonempty string")
    statuses = project.setdefault("done_statuses", ["Done"])
    if not isinstance(statuses, list) or not statuses or not all(isinstance(s, str) and s.strip() for s in statuses):
        raise ValueError("project.done_statuses must contain status names")
    for key in ("include_archived", "include_pull_requests"):
        if type(project.setdefault(key, False)) is not bool:
            raise ValueError(f"project.{key} must be true or false")
    project.setdefault("default_weight", 10)
    if project.setdefault("weighting", "tasks") not in ("tasks", "milestones"):
        raise ValueError("project.weighting must be tasks or milestones")
    return project


def name_of(item, field):
    value = item.get(field)
    return value.get("name") if isinstance(value, dict) else None


def apply_project(raw, items):
    """Output numeric components compatible with the original PNG renderer."""
    project = prepare_project(raw)
    configured = raw.get("milestone_weights", {})
    if not isinstance(configured, dict):
        raise ValueError("milestone_weights must be a name-to-weight object")
    def check_weight(weight):
        if isinstance(weight, bool) or not isinstance(weight, (int, float, Decimal)):
            raise ValueError("Milestone weights must be numbers")
        value = Decimal(str(weight))
        if not value.is_finite() or not 0 <= value <= 1_000_000:
            raise ValueError("Milestone weights must be between 0 and 1,000,000")
        return value
    weights = {name: check_weight(weight) for name, weight in configured.items()}
    default_weight = check_weight(project["default_weight"])
    counts, done = Counter(), Counter()
    done_statuses = {s.strip().casefold() for s in project["done_statuses"]}
    for item in items:
        if item.get("isArchived") and not project["include_archived"]:
            continue
        if item.get("type") == "REDACTED":
            raise ValueError("Some project items are inaccessible; grant the token appropriate read access")
        if item.get("type") == "PULL_REQUEST" and not project["include_pull_requests"]:
            continue
        if item.get("type") not in {"ISSUE", "DRAFT_ISSUE", "PULL_REQUEST"}:
            raise ValueError("Unexpected project item type")
        content = item.get("content")
        if not isinstance(content, dict):
            raise ValueError("Project item content is inaccessible; check token read access")
        milestone = content.get("milestone")
        title = milestone.get("title") if isinstance(milestone, dict) else None
        name = title or "Unassigned"
        counts[name] += 1
        status = name_of(item, "status") or ""
        if status.strip().casefold() in done_statuses:
            done[name] += 1
    names = [name for name in weights if name in counts]
    names += sorted(counts.keys() - weights.keys() - {"Unassigned"}, key=str.casefold)
    if "Unassigned" in counts and "Unassigned" not in names:
        names.append("Unassigned")
    output = dict(raw)
    output["components"] = [{
        "name": name,
        "progress": Decimal(done[name] * 100) / counts[name],
        "weight": counts[name] if project["weighting"] == "tasks" else weights.get(name, default_weight),
        "done": done[name],
        "total": counts[name],
    } for name in names]
    if not counts:
        output["footer"] = "No active project tasks"
        output["components"] = [{"name": "No project tasks", "progress": 0, "weight": 1,
                                 "done": 0, "total": 0}]
    return output
