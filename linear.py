#!/usr/bin/env python3
"""Linear CLI - create and manage Linear tickets from the terminal."""

import json
import os
import urllib.request
import urllib.error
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
# CLI
# ---------------------------------------------------------------------------

PRIORITY_MAP = {
    "urgent": 1,
    "high": 2,
    "medium": 3,
    "low": 4,
    "none": 0,
}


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


# ── create ─────────────────────────────────────────────────────────────────

@cli.command("create")
@click.option("--title", "-t", required=True, help="Issue title.")
@click.option("--description", "-d", default="", help="Issue description (markdown). Opens template in $EDITOR if omitted.")
@click.option("--team", required=True, help="Team key, e.g. ENG.")
@click.option(
    "--priority",
    "-p",
    type=click.Choice(list(PRIORITY_MAP.keys()), case_sensitive=False),
    default="medium",
    show_default=True,
    help="Issue priority.",
)
@click.option("--assignee", "-a", default=None, help="Assignee email or Linear user ID.")
@click.option("--label", "-l", multiple=True, help="Label name(s). Repeatable.")
@click.option("--state", "-s", default=None, help="Workflow state name (defaults to team backlog).")
@click.option("--estimate", "-e", type=int, default=None, help="Story point estimate.")
@click.option("--dry-run", is_flag=True, help="Print the payload without sending.")
def create_issue(
    title, description, team, priority, assignee, label, state, estimate, dry_run
):
    """Create a new Linear issue.

    \b
    Examples:
      linear.py create --title "Fix login bug" --team ENG
      linear.py create -t "Add dark mode" -d "Users want dark mode" --team ENG --priority high -l "UI" -l "Feature"
    """
    # ── resolve team id ──
    team_data = _gql(
        "query($key: String!) { teams(filter: { key: { eq: $key } }) { nodes { id name states { nodes { id name type } } members { nodes { id email } } labels { nodes { id name } } } } }",
        {"key": team.upper()},
    )
    teams = team_data["teams"]["nodes"]
    if not teams:
        raise click.ClickException(f"Team '{team}' not found. Run `teams` to list available teams.")
    team_obj = teams[0]
    team_id = team_obj["id"]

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
            identifier title description priority
            state { name }
            assignee { name email }
            labels { nodes { name } }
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
    if issue.get("assignee"):
        click.echo(f"Assignee : {issue['assignee']['name']} ({issue['assignee'].get('email','')})")
    labels = [lb["name"] for lb in issue["labels"]["nodes"]]
    if labels:
        click.echo(f"Labels   : {', '.join(labels)}")
    click.echo(f"URL      : {issue['url']}")
    if issue.get("description"):
        click.echo(f"\n{issue['description']}")


if __name__ == "__main__":
    cli()
