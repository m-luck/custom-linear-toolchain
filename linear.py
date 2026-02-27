#!/usr/bin/env python3
"""Linear CLI - create and manage Linear tickets from the terminal."""

import json
import os
import urllib.request
import urllib.error
from datetime import datetime, timezone
from pathlib import Path

import click

# ---------------------------------------------------------------------------
# Config / auth
# ---------------------------------------------------------------------------

def _load_env() -> dict[str, str]:
    """Load .env from the script's directory or cwd."""
    env: dict[str, str] = {}
    for base in (Path(__file__).parent, Path.cwd()):
        dotenv = base / ".env"
        if dotenv.exists():
            for line in dotenv.read_text().splitlines():
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, _, v = line.partition("=")
                    env[k.strip()] = v.strip()
            break
    return env


def _api_key() -> str:
    env = _load_env()
    key = env.get("LINEAR_API_KEY") or os.environ.get("LINEAR_API_KEY", "")
    if not key:
        raise click.ClickException(
            "No LINEAR_API_KEY found. Set it in .env or as an environment variable."
        )
    return key


# ---------------------------------------------------------------------------
# GraphQL helper
# ---------------------------------------------------------------------------

def _gql(query: str, variables: dict | None = None) -> dict:
    key = _api_key()
    payload = {"query": query}
    if variables:
        payload["variables"] = variables

    req = urllib.request.Request(
        "https://api.linear.app/graphql",
        data=json.dumps(payload).encode(),
        headers={
            "Content-Type": "application/json",
            "Authorization": key,
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req) as resp:
            data = json.loads(resp.read())
    except urllib.error.HTTPError as e:
        body = e.read().decode()
        raise click.ClickException(f"HTTP {e.code}: {body}")

    if "errors" in data:
        msgs = "; ".join(e["message"] for e in data["errors"])
        raise click.ClickException(f"Linear API error: {msgs}")

    return data["data"]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _is_current_cycle(cycle: dict) -> bool:
    """Return True if today falls within the cycle's start/end dates."""
    starts = cycle.get("startsAt")
    ends = cycle.get("endsAt")
    if not starts or not ends:
        return False
    try:
        now = datetime.now(timezone.utc)
        start_dt = datetime.fromisoformat(starts.replace("Z", "+00:00"))
        end_dt = datetime.fromisoformat(ends.replace("Z", "+00:00"))
        return start_dt <= now <= end_dt
    except (ValueError, TypeError):
        return False


def _fmt_date(iso_str: str | None) -> str:
    """Format an ISO datetime string to YYYY-MM-DD, or '-' if None."""
    if not iso_str:
        return "-"
    try:
        dt = datetime.fromisoformat(iso_str.replace("Z", "+00:00"))
        return dt.strftime("%Y-%m-%d")
    except (ValueError, TypeError):
        return iso_str[:10] if iso_str else "-"


def _resolve_project_id(projects: list[dict], project_name: str) -> str:
    """Resolve a project name to its ID from a list of project dicts."""
    matched = [p for p in projects if p["name"].lower() == project_name.lower()]
    if not matched:
        available = [p["name"] for p in projects]
        msg = f"Project '{project_name}' not found."
        if available:
            msg += f"\nAvailable projects: {', '.join(available)}"
        else:
            msg += " No projects found for this team."
        raise click.ClickException(msg)
    return matched[0]["id"]


def _resolve_cycle_id(cycles: list[dict], cycle_ref: str) -> str:
    """Resolve a cycle number or 'current' to its ID."""
    if cycle_ref.lower() == "current":
        current = [c for c in cycles if _is_current_cycle(c)]
        if not current:
            raise click.ClickException("No current cycle found for this team.")
        return current[0]["id"]

    try:
        num = int(cycle_ref)
    except ValueError:
        raise click.ClickException(
            f"--cycle must be a number or 'current', got: '{cycle_ref}'"
        )

    matched = [c for c in cycles if c["number"] == num]
    if not matched:
        available = [str(c["number"]) for c in cycles]
        raise click.ClickException(
            f"Cycle #{num} not found. Available: {', '.join(available) or 'none'}"
        )
    return matched[0]["id"]


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

PRIORITY_MAP = {
    "urgent": 1,
    "high": 2,
    "medium": 3,
    "low": 4,
    "none": 0,
}

# Hardcoded enums for faster CLI and shell completion (update periodically)
# Run `linear.py projects ENG && linear.py list | grep -o ' [A-Za-z].*' | sort -u` to refresh
PROJECTS = [
    "Secure & Throttled Ingestion for NuScale",
    "Intercloud Mechanisms",
    "Productionizing Analytics Dashboard",
    "Productionizing Self-Hosting Datalabs",
    "CI/CD for Github Actions",
    "Public Document Ingestion Rework (Gordian + Revision Metadata)",
    "Real-time Processing / Webhooks",
    "Track Usage Statistics",
    "Auth layer",
    "Add Queue / Traffic Holding",
    "Azure Terraform Automation",
    "Workflows - Initial Batch",
    "SOC 2 Type II Preparation",
    "AI Artifact Editing v1",
    "Internal AI System Enhancements v1",
    "Template Generation / Population v1",
    "Model Management v1",
    "Agentic Chat UX",
    "Artifact UX",
    "ATG Pilot",
    "Building Out Analytics Infrastructure",
    "Chat v2 Analytics",
    "[SCALE] External API Usage",
    "Doc Ingestion - First Enterprise Customer",
    "Doc Upload UX v1",
    "Chat Sources - authoritative sources, hyperlinks",
    "Schematics v1",
    "Async Collaboration",
    "Doc Intelligence v2",
    "Code Health",
    "Citations v2",
    "Gordian Metadata and Revision",
    "SPEAR",
    "Migration to Agentic Chat",
    "Artifact Editing v1",
    "Block Output for Agents",
    "Code Life Cycle Audit",
    "Migration (NextJS -> FastAPI)",
    "Chat Singularity",
    "Observability",
    "E2E Testing",
    "Bill of Materials",
    "Document Upload Enhancements 202512",
    "Document Metadata, Revision, Embeddings",
    "NuScale Analytics",
    "Eng Interview",
    "Internal Tools (Gordian)",
    "Agentic Enhancements v1",
    "Data Ingestion",
    "Document Sets",
]

LABELS = [
    "Alerts",
    "Analytics",
    "Bug",
    "Confirmation",
    "Data Ingestion",
    "Database",
    "Demo",
    "DevOps",
    "Device + Security",
    "Engineering",
    "Evaluation",
    "Evgeny-July-Work",
    "Feature Enhancement",
    "Hotlist",
    "Improvement",
    "Infra",
    "Infra v1.5",
    "Internal Tooling",
    "Migration",
    "Monitoring",
    "New Feature",
    "OCR",
    "Platform",
    "Process",
    "Proof of Concept",
    "Refactoring",
    "Research",
    "SOC-2 Compliance",
    "Search",
    "Security Incident",
    "Spike",
    "System Access",
    "Tech Debt",
    "Tests",
    "UX",
    "Vulnerability",
]

ASSIGNEES = [
    "spencer@everstar.ai",
    "kevin.andrade@everstar.ai",
    "neil@everstar.ai",
    "steve@everstar.ai",
    "michael@everstar.ai",
    "anjali@everstar.ai",
    "christine@everstar.ai",
    "theresa@everstar.ai",
    "zach@everstar.ai",
    "matthuang@everstar.ai",
    "adib@everstar.ai",
    "subh@everstar.ai",
    "sammy@everstar.ai",
    "shihab@everstar.ai",
    "kevin@everstar.ai",
]


@click.group()
def cli():
    """Linear CLI — create and inspect Linear tickets."""


# ── teams ──────────────────────────────────────────────────────────────────

@cli.command("teams")
def list_teams():
    """List all accessible teams."""
    data = _gql("{ teams { nodes { id name key } } }")
    teams = data["teams"]["nodes"]
    if not teams:
        click.echo("No teams found.")
        return
    click.echo(f"{'KEY':<10} {'NAME':<30} ID")
    click.echo("-" * 70)
    for t in teams:
        click.echo(f"{t['key']:<10} {t['name']:<30} {t['id']}")


# ── states ─────────────────────────────────────────────────────────────────

@cli.command("states")
@click.argument("team_key")
def list_states(team_key: str):
    """List workflow states for TEAM_KEY (e.g. ENG)."""
    data = _gql(
        """
        query($key: String!) {
          teams(filter: { key: { eq: $key } }) {
            nodes {
              id name
              states { nodes { id name type position } }
            }
          }
        }
        """,
        {"key": team_key.upper()},
    )
    teams = data["teams"]["nodes"]
    if not teams:
        raise click.ClickException(f"Team '{team_key}' not found.")
    for t in teams:
        click.echo(f"\nTeam: {t['name']}")
        click.echo(f"{'STATE':<25} TYPE")
        click.echo("-" * 45)
        for s in sorted(t["states"]["nodes"], key=lambda x: x["position"]):
            click.echo(f"{s['name']:<25} {s['type']}")


# ── members ────────────────────────────────────────────────────────────────

@cli.command("members")
@click.argument("team_key")
def list_members(team_key: str):
    """List members of TEAM_KEY."""
    data = _gql(
        """
        query($key: String!) {
          teams(filter: { key: { eq: $key } }) {
            nodes {
              members { nodes { id name email } }
            }
          }
        }
        """,
        {"key": team_key.upper()},
    )
    teams = data["teams"]["nodes"]
    if not teams:
        raise click.ClickException(f"Team '{team_key}' not found.")
    members = teams[0]["members"]["nodes"]
    click.echo(f"{'NAME':<30} {'EMAIL':<35} ID")
    click.echo("-" * 80)
    for m in members:
        click.echo(f"{m['name']:<30} {m.get('email',''):<35} {m['id']}")


# ── projects ───────────────────────────────────────────────────────────────

@cli.command("projects")
@click.argument("team_key")
def list_projects(team_key: str):
    """List projects for TEAM_KEY (id, name, state)."""
    data = _gql(
        """
        query($key: String!) {
          teams(filter: { key: { eq: $key } }) {
            nodes {
              projects { nodes { id name state } }
            }
          }
        }
        """,
        {"key": team_key.upper()},
    )
    teams = data["teams"]["nodes"]
    if not teams:
        raise click.ClickException(f"Team '{team_key}' not found.")
    projects = teams[0]["projects"]["nodes"]
    if not projects:
        click.echo("No projects found.")
        return
    click.echo(f"{'NAME':<35} {'STATE':<15} ID")
    click.echo("-" * 85)
    for p in projects:
        click.echo(f"{p['name']:<35} {p.get('state', '-'):<15} {p['id']}")


# ── cycles ─────────────────────────────────────────────────────────────────

@cli.command("cycles")
@click.argument("team_key")
def list_cycles(team_key: str):
    """List cycles for TEAM_KEY (number, name, dates, current indicator)."""
    data = _gql(
        """
        query($key: String!) {
          teams(filter: { key: { eq: $key } }) {
            nodes {
              cycles { nodes { id number name startsAt endsAt } }
            }
          }
        }
        """,
        {"key": team_key.upper()},
    )
    teams = data["teams"]["nodes"]
    if not teams:
        raise click.ClickException(f"Team '{team_key}' not found.")
    cycles = teams[0]["cycles"]["nodes"]
    if not cycles:
        click.echo("No cycles found.")
        return
    click.echo(f"{'#':<6} {'NAME':<25} {'STARTS':<12} {'ENDS':<12} STATUS")
    click.echo("-" * 65)
    for c in sorted(cycles, key=lambda x: x["number"]):
        current_marker = "* current" if _is_current_cycle(c) else ""
        name = (c.get("name") or "")[:24]
        click.echo(
            f"{c['number']:<6} {name:<25} {_fmt_date(c.get('startsAt')):<12} "
            f"{_fmt_date(c.get('endsAt')):<12} {current_marker}"
        )


# ── create ─────────────────────────────────────────────────────────────────

@cli.command("create")
@click.option("--title", "-t", required=True, help="Issue title.")
@click.option("--description", "-d", default="", help="Issue description (markdown). Opens template in $EDITOR if omitted.")
@click.option("--team", required=True, help="Team key, e.g. ENG.")
@click.option(
    "--priority", "-p",
    type=click.Choice(list(PRIORITY_MAP.keys()), case_sensitive=False),
    default="medium",
    show_default=True,
    help="Issue priority.",
)
@click.option(
    "--assignee", "-a",
    type=click.Choice(ASSIGNEES, case_sensitive=False),
    default=None,
    help="Assignee email.",
)
@click.option(
    "--label", "-l",
    type=click.Choice(LABELS, case_sensitive=False),
    multiple=True,
    help="Label name(s). Repeatable.",
)
@click.option("--state", "-s", default=None, help="Workflow state name (defaults to team backlog).")
@click.option("--estimate", "-e", type=int, default=None, help="Story point estimate.")
@click.option(
    "--project", "-P",
    type=click.Choice(PROJECTS, case_sensitive=False),
    default=None,
    help="Project name to assign this issue to.",
)
@click.option("--cycle", "-c", default=None, help="Cycle number or 'current' to assign this issue to.")
@click.option("--due-date", default=None, help="Due date in YYYY-MM-DD format.")
@click.option("--parent", default=None, help="Parent issue identifier (e.g. ENG-42). Makes this a sub-issue.")
@click.option("--dry-run", is_flag=True, help="Print the payload without sending.")
def create_issue(
    title, description, team, priority, assignee, label, state, estimate,
    project, cycle, due_date, parent, dry_run,
):
    """Create a new Linear issue.

    \b
    Examples:
      linear.py create --title "Fix login bug" --team ENG
      linear.py create -t "Add dark mode" -d "Users want dark mode" --team ENG --priority high -l "UI" -l "Feature"
      linear.py create -t "Sub-task" --team ENG --parent ENG-42 --cycle current
    """
    # ── validate due-date format ──
    if due_date:
        try:
            datetime.strptime(due_date, "%Y-%m-%d")
        except ValueError:
            raise click.ClickException("--due-date must be in YYYY-MM-DD format.")

    # ── resolve team id ──
    team_data = _gql(
        """
        query($key: String!) {
          teams(filter: { key: { eq: $key } }) {
            nodes {
              id name
              states { nodes { id name type } }
              members { nodes { id email } }
              labels { nodes { id name } }
            }
          }
        }
        """,
        {"key": team.upper()},
    )
    teams = team_data["teams"]["nodes"]
    if not teams:
        raise click.ClickException(f"Team '{team}' not found. Run `teams` to list available teams.")
    team_obj = teams[0]
    team_id = team_obj["id"]

    # ── fetch projects and cycles separately to avoid query complexity limit ──
    team_extra = _gql(
        """
        query($key: String!) {
          teams(filter: { key: { eq: $key } }) {
            nodes {
              projects { nodes { id name } }
              cycles { nodes { id number name startsAt endsAt } }
            }
          }
        }
        """,
        {"key": team.upper()},
    ) if (project or cycle) else {"teams": {"nodes": [{"projects": {"nodes": []}, "cycles": {"nodes": []}}]}}

    team_obj["projects"] = team_extra["teams"]["nodes"][0]["projects"]
    team_obj["cycles"] = team_extra["teams"]["nodes"][0]["cycles"]

    # ── resolve state id ──
    state_id = None
    if state:
        matched = [s for s in team_obj["states"]["nodes"] if s["name"].lower() == state.lower()]
        if not matched:
            available = [s["name"] for s in team_obj["states"]["nodes"]]
            raise click.ClickException(
                f"State '{state}' not found. Available: {', '.join(available)}"
            )
        state_id = matched[0]["id"]

    # ── resolve assignee id ──
    assignee_id = None
    if assignee:
        members = team_obj["members"]["nodes"]
        matched = [
            m for m in members
            if m.get("email", "").lower() == assignee.lower() or m["id"] == assignee
        ]
        if not matched:
            raise click.ClickException(
                f"Assignee '{assignee}' not found in team. Run `members {team}` to list members."
            )
        assignee_id = matched[0]["id"]

    # ── resolve label ids ──
    label_ids = []
    if label:
        team_labels = team_obj["labels"]["nodes"]
        for lname in label:
            matched = [lb for lb in team_labels if lb["name"].lower() == lname.lower()]
            if not matched:
                available = [lb["name"] for lb in team_labels]
                raise click.ClickException(
                    f"Label '{lname}' not found. Available: {', '.join(available) or 'none'}"
                )
            label_ids.append(matched[0]["id"])

    # ── resolve project id ──
    project_id = None
    if project:
        project_id = _resolve_project_id(team_obj["projects"]["nodes"], project)

    # ── resolve cycle id ──
    cycle_id = None
    if cycle:
        cycle_id = _resolve_cycle_id(team_obj["cycles"]["nodes"], cycle)

    # ── resolve parent id ──
    parent_id = None
    parent_issue = None
    if parent:
        parent_data = _gql(
            "query($id: String!) { issue(id: $id) { id identifier title } }",
            {"id": parent},
        )
        parent_issue = parent_data.get("issue")
        if not parent_issue:
            raise click.ClickException(f"Parent issue '{parent}' not found.")
        parent_id = parent_issue["id"]

    # ── description: open template in $EDITOR if not provided inline ──
    template_path = Path(__file__).parent / "ticket_template.md"
    if not description:
        template = template_path.read_text() if template_path.exists() else ""
        edited = click.edit(template, extension=".md")
        if edited is None:
            raise click.ClickException("Editor closed without saving. Aborted.")
        description = edited if edited.strip() != template.strip() else ""

    # ── build input ──
    issue_input: dict = {
        "title": title,
        "teamId": team_id,
        "priority": PRIORITY_MAP[priority.lower()],
    }
    if description:
        issue_input["description"] = description
    if state_id:
        issue_input["stateId"] = state_id
    if assignee_id:
        issue_input["assigneeId"] = assignee_id
    if label_ids:
        issue_input["labelIds"] = label_ids
    if estimate is not None:
        issue_input["estimate"] = estimate
    if project_id:
        issue_input["projectId"] = project_id
    if cycle_id:
        issue_input["cycleId"] = cycle_id
    if due_date:
        issue_input["dueDate"] = due_date
    if parent_id:
        issue_input["parentId"] = parent_id

    if dry_run:
        click.echo("--- Dry run payload (not sent) ---")
        click.echo(json.dumps(issue_input, indent=2))
        return

    # ── confirm before creating ──
    click.echo("\nAbout to create:")
    click.echo(f"  Title    : {title}")
    click.echo(f"  Team     : {team_obj['name']}")
    click.echo(f"  Priority : {priority}")
    if state:
        click.echo(f"  State    : {state}")
    if assignee:
        click.echo(f"  Assignee : {assignee}")
    if label:
        click.echo(f"  Labels   : {', '.join(label)}")
    if estimate is not None:
        click.echo(f"  Estimate : {estimate}")
    if project:
        click.echo(f"  Project  : {project}")
    if cycle:
        click.echo(f"  Cycle    : {cycle}")
    if due_date:
        click.echo(f"  Due date : {due_date}")
    if parent_issue:
        click.echo(f"  Parent   : [{parent_issue['identifier']}] {parent_issue['title']}")
    if description:
        preview = description[:80] + ("..." if len(description) > 80 else "")
        click.echo(f"  Desc     : {preview}")

    click.confirm("\nCreate this issue?", abort=True)

    result = _gql(
        """
        mutation($input: IssueCreateInput!) {
          issueCreate(input: $input) {
            success
            issue { id identifier title url }
          }
        }
        """,
        {"input": issue_input},
    )
    issue = result["issueCreate"]["issue"]
    click.echo(f"\nCreated: [{issue['identifier']}] {issue['title']}")
    click.echo(f"URL    : {issue['url']}")


# ── view ───────────────────────────────────────────────────────────────────

@cli.command("view")
@click.argument("identifier")
def view_issue(identifier: str):
    """View an issue by its identifier (e.g. ENG-42)."""
    data = _gql(
        """
        query($id: String!) {
          issue(id: $id) {
            identifier title description priority estimate dueDate
            state { name }
            assignee { name email }
            labels { nodes { name } }
            project { name state }
            cycle { number name }
            parent { identifier title }
            url createdAt updatedAt
          }
        }
        """,
        {"id": identifier},
    )
    issue = data.get("issue")
    if not issue:
        raise click.ClickException(f"Issue '{identifier}' not found.")

    priority_names = {0: "None", 1: "Urgent", 2: "High", 3: "Medium", 4: "Low"}
    click.echo(f"\n[{issue['identifier']}] {issue['title']}")
    click.echo(f"State    : {issue['state']['name']}")
    click.echo(f"Priority : {priority_names.get(issue['priority'], '?')}")
    if issue.get("estimate") is not None:
        click.echo(f"Estimate : {issue['estimate']}")
    if issue.get("dueDate"):
        click.echo(f"Due date : {issue['dueDate']}")
    if issue.get("assignee"):
        click.echo(f"Assignee : {issue['assignee']['name']} ({issue['assignee'].get('email','')})")
    labels = [lb["name"] for lb in issue["labels"]["nodes"]]
    if labels:
        click.echo(f"Labels   : {', '.join(labels)}")
    if issue.get("project"):
        p = issue["project"]
        pinfo = p["name"]
        if p.get("state"):
            pinfo += f" ({p['state']})"
        click.echo(f"Project  : {pinfo}")
    if issue.get("cycle"):
        c = issue["cycle"]
        cinfo = f"#{c['number']}"
        if c.get("name"):
            cinfo += f" {c['name']}"
        click.echo(f"Cycle    : {cinfo}")
    if issue.get("parent"):
        p = issue["parent"]
        click.echo(f"Parent   : [{p['identifier']}] {p['title']}")
    click.echo(f"URL      : {issue['url']}")
    if issue.get("description"):
        click.echo(f"\n{issue['description']}")


# ── list ───────────────────────────────────────────────────────────────────

@cli.command("list")
@click.option("--assignee", "-a", default=None, help="Filter by assignee email or user ID.")
@click.option("--state", "-s", default=None, help="Filter by state name.")
@click.option("--label", "-l", default=None, help="Filter by label name.")
@click.option("--project", "-P", default=None, help="Filter by project name.")
@click.option("--team", "-T", default=None, help="Filter by team key.")
def list_issues(assignee, state, label, project, team):
    """List issues. Defaults to current user's open issues.

    \b
    Examples:
      linear.py list
      linear.py list --team ENG --state "In Progress"
      linear.py list --assignee user@example.com --label Bug
    """
    filter_obj: dict = {}

    if not any([assignee, state, label, project, team]):
        # Default: current user's open issues
        viewer_data = _gql("{ viewer { id } }")
        viewer_id = viewer_data["viewer"]["id"]
        filter_obj["assignee"] = {"id": {"eq": viewer_id}}
        filter_obj["state"] = {"type": {"nin": ["completed", "cancelled"]}}

    if team:
        filter_obj["team"] = {"key": {"eq": team.upper()}}

    if assignee:
        if "@" in assignee:
            filter_obj["assignee"] = {"email": {"eq": assignee}}
        else:
            filter_obj["assignee"] = {"id": {"eq": assignee}}

    if state:
        filter_obj["state"] = {"name": {"eq": state}}

    if label:
        filter_obj["labels"] = {"some": {"name": {"eq": label}}}

    if project:
        filter_obj["project"] = {"name": {"eq": project}}

    data = _gql(
        """
        query($filter: IssueFilter) {
          issues(filter: $filter, first: 50) {
            nodes {
              identifier title estimate
              state { name }
              assignee { name }
            }
          }
        }
        """,
        {"filter": filter_obj},
    )

    issues = data["issues"]["nodes"]
    if not issues:
        click.echo("No issues found.")
        return

    id_w, title_w, state_w, assignee_w = 12, 40, 16, 20
    click.echo(
        f"{'IDENTIFIER':<{id_w}} {'TITLE':<{title_w}} {'STATE':<{state_w}} "
        f"{'ASSIGNEE':<{assignee_w}} EST"
    )
    click.echo("-" * (id_w + title_w + state_w + assignee_w + 10))
    for iss in issues:
        title_val = iss["title"]
        title_trunc = title_val[: title_w - 1] + ("…" if len(title_val) >= title_w else "")
        state_name = iss["state"]["name"] if iss.get("state") else "-"
        assignee_name = iss["assignee"]["name"] if iss.get("assignee") else "-"
        est = str(iss["estimate"]) if iss.get("estimate") is not None else "-"
        click.echo(
            f"{iss['identifier']:<{id_w}} {title_trunc:<{title_w}} "
            f"{state_name:<{state_w}} {assignee_name:<{assignee_w}} {est}"
        )


# ── update ─────────────────────────────────────────────────────────────────

@cli.command("update")
@click.argument("identifier")
@click.option("--title", "-t", default=None, help="New issue title.")
@click.option("--state", "-s", default=None, help="New workflow state name.")
@click.option(
    "--priority", "-p",
    type=click.Choice(list(PRIORITY_MAP.keys()), case_sensitive=False),
    default=None,
    help="New priority.",
)
@click.option("--assignee", "-a", default=None, help="New assignee email or user ID.")
@click.option("--estimate", "-e", type=int, default=None, help="New story point estimate.")
@click.option("--label", "-l", multiple=True, help="Replace all labels with these. Repeatable.")
@click.option("--project", "-P", default=None, help="New project name.")
@click.option("--cycle", "-c", default=None, help="New cycle number or 'current'.")
def update_issue(identifier, title, state, priority, assignee, estimate, label, project, cycle):
    """Update an existing issue by its identifier (e.g. ENG-42).

    \b
    Examples:
      linear.py update ENG-42 --state "In Progress" --estimate 3
      linear.py update ENG-42 --priority high --assignee user@example.com
      linear.py update ENG-42 --cycle current --project "Q1 Launch"
    """
    # ── fetch issue + team data for resolution ──
    issue_data = _gql(
        """
        query($id: String!) {
          issue(id: $id) {
            id identifier title
            team {
              id key name
              states { nodes { id name type } }
              members { nodes { id email name } }
              labels { nodes { id name } }
              projects { nodes { id name } }
              cycles { nodes { id number name startsAt endsAt } }
            }
          }
        }
        """,
        {"id": identifier},
    )
    issue = issue_data.get("issue")
    if not issue:
        raise click.ClickException(f"Issue '{identifier}' not found.")

    issue_id = issue["id"]
    team_obj = issue["team"]

    # ── build update input ──
    update_input: dict = {}

    if title:
        update_input["title"] = title

    if priority is not None:
        update_input["priority"] = PRIORITY_MAP[priority.lower()]

    if state:
        matched = [s for s in team_obj["states"]["nodes"] if s["name"].lower() == state.lower()]
        if not matched:
            available = [s["name"] for s in team_obj["states"]["nodes"]]
            raise click.ClickException(
                f"State '{state}' not found. Available: {', '.join(available)}"
            )
        update_input["stateId"] = matched[0]["id"]

    if assignee:
        members = team_obj["members"]["nodes"]
        matched = [
            m for m in members
            if m.get("email", "").lower() == assignee.lower() or m["id"] == assignee
        ]
        if not matched:
            raise click.ClickException(
                f"Assignee '{assignee}' not found in team. "
                f"Run `members {team_obj['key']}` to list members."
            )
        update_input["assigneeId"] = matched[0]["id"]

    if estimate is not None:
        update_input["estimate"] = estimate

    if label:
        team_labels = team_obj["labels"]["nodes"]
        label_ids = []
        for lname in label:
            matched = [lb for lb in team_labels if lb["name"].lower() == lname.lower()]
            if not matched:
                available = [lb["name"] for lb in team_labels]
                raise click.ClickException(
                    f"Label '{lname}' not found. Available: {', '.join(available) or 'none'}"
                )
            label_ids.append(matched[0]["id"])
        update_input["labelIds"] = label_ids

    if project:
        update_input["projectId"] = _resolve_project_id(team_obj["projects"]["nodes"], project)

    if cycle:
        update_input["cycleId"] = _resolve_cycle_id(team_obj["cycles"]["nodes"], cycle)

    if not update_input:
        raise click.ClickException("No fields to update. Provide at least one option.")

    result = _gql(
        """
        mutation($id: String!, $input: IssueUpdateInput!) {
          issueUpdate(id: $id, input: $input) {
            success
            issue { id identifier title url }
          }
        }
        """,
        {"id": issue_id, "input": update_input},
    )
    updated = result["issueUpdate"]["issue"]
    click.echo(f"Updated: [{updated['identifier']}] {updated['title']}")
    click.echo(f"URL    : {updated['url']}")


if __name__ == "__main__":
    cli()
