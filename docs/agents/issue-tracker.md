# Issue tracker: Linear

Issues for agent work live in Linear, team CHR, project "Manx Speech Corpus" (D46). GitHub issues are for the public, the
monthly job and the link checker.

**Symphony is not connected to this project yet** (there is no `WORKFLOW.md`), so moving an issue to Todo starts nothing. The
checklist is in `docs/UPGRADE.md`, "Before the first unattended ticket".

## Access

No MCP tool in interactive sessions. Load `~/symphony/job-callback.py` via importlib and call
`gql(query, vars)` (key from `~/symphony/.env`; returns the `data` object). Inside a Symphony agent run, use the
`linear_graphql` MCP tool instead. Never claim Linear is unreachable.

## Conventions

- **Only for agent work.** Don't open issues for interactive-session work unless Chris asks.
- **Create**: `issueCreate` in **Backlog**, never Todo, with the project's id (`projects(filter: { name: { eq: "Manx Speech Corpus" } })`).
- **Spec and tickets**: the spec is the parent issue and its tickets are sub-issues (`issueCreate` with `parentId`).
- **Blocking**: `issueRelationCreate(input: { issueId: <blocker>, relatedIssueId: <blocked>, type: blocks })`.
- **Read**: `issue(id: "CHR-123") { identifier title description state { name } labels { nodes { name } } comments { nodes { body } } }`.
- **List**: `issues(filter: { project: { name: { eq: "Manx Speech Corpus" } }, state: { name: { eq: "Backlog" } } })`.
- **Comment**: `commentCreate(input: { issueId, body })`.
- **Labels**: `issueUpdate(id, input: { labelIds })` (look up ids via `issueLabels`).
- **Dispatch an agent**: only Chris moves an issue to Todo. One agent at a time.
- **Close**: move to Done (or Canceled for wontfix), with a comment.
- **Privacy**: this repo is public. Speakers' names and guesses at them never go in an issue, commit or pull request; use their IDs (D180).

## When a skill says "publish to the issue tracker"

Create a Linear issue in Backlog as above.

## When a skill says "fetch the relevant ticket"

Read it as in **Read** above.
