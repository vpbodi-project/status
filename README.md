# Development Status Generator

An automatic PNG status card grouped by native GitHub Milestones, powered by
GitHub Projects v2, Python, Pillow and GitHub Actions.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="examples/status.png">
  <img alt="Example development status design" src="examples/status-light.png">
</picture>

The example contains illustrative values. The public image is
`output/status.png` (dark theme) and `output/status-light.png` (light theme), initialized with an "Awaiting project data" placeholder
until the first successful live sync.

## 1. Configure your GitHub Project

The supplied `status.json` is already configured for
[the vPBodi Project](https://github.com/orgs/vpbodi-project/projects/1).

1. Create native **Milestones** in the repositories containing your issues:
   **Issues → Milestones → New milestone**.
2. Assign each issue to a milestone and add the issue to the GitHub Project.
3. In the Project, use its existing `Status` single-select field with the
   completion option `Done`.

You can display the built-in Milestone field in the Project table. No custom
Component field is needed. The generator automatically reads the issue's
milestone from the GraphQL API. Suggested milestones are Protocol Specification,
Core Runtime, SDK, Reference Renderer and Documentation, but any names work.

Milestones are repository-scoped on GitHub. Within this card, identical
milestone titles across repositories are deliberately merged into one row.
Use distinct milestone titles if you want distinct rows. Only milestones with
at least one included item in the linked Project appear. Issues in other
repositories or milestones that are not on the Project are not counted.

Items without milestones, including drafts, count as `Unassigned`. Convert
drafts into issues and assign a milestone to move them into a specific row.

## 2. Deploy or upgrade

1. Extract the archive into the root of your public status repository. Include
   hidden directories such as `.github`. Replace the previous generator and
   configuration when upgrading.
2. If you already created the `PROJECT_TOKEN` repository secret, keep it.
   Otherwise create a [classic personal access token](https://github.com/settings/tokens)
   with the `read:project` scope and an expiration. The account must have read
   access to the project and its issues. Private items may require additional
   repository read access; organization policies or SSO may require approval.
   Add the token to **Settings → Secrets and variables → Actions** as
   `PROJECT_TOKEN`. Never commit the token.
3. Commit and push to the default branch. The workflow uses the built-in
   `GITHUB_TOKEN` separately to commit the changed image.
4. Under **Actions → Generate development status → Run workflow**, run on the
   default branch. Check the execution log and `output/status.png`.

The workflow syncs approximately every 30 minutes (minute 17 and 47 each hour),
on changes to generator source/configuration, and manually. Scheduled GitHub
Actions are not guaranteed to run at exact times; public repositories may have
scheduled workflows disabled after prolonged inactivity. Repository branch
rules may prevent the bot's direct push.

If authentication or the API fails, the workflow fails without overwriting the
last PNG. No fallback to fabricated values occurs. A successful empty board
renders 0% and "No active project tasks".

**Privacy:** The resulting PNG is public. It shows milestone titles and counts,
not individual task titles. Be aware of this if sourcing a private board.

See [GitHub Projects API authentication](https://docs.github.com/en/issues/planning-and-tracking-with-projects/automating-your-project/using-the-api-to-manage-projects).

## 3. Embed it in your organization README

In `.github/profile/README.md`:

```html
<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/vpbodi-project/status/main/output/status.png">
    <img src="https://raw.githubusercontent.com/vpbodi-project/status/main/output/status-light.png" alt="Development Status" width="700">
  </picture>
</p>
```

This assumes the public repository is named `status` and the default branch is
`main`. Adjust the URL if necessary. GitHub's image proxy may delay updates.
If upgrading, the dark image URL remains unchanged; replace the original image markup with the picture element above for automatic theme selection based on the preferred color scheme.

## 4. Configuration and progress

No manual percentages or custom Component field are required. The Project
settings in `status.json` are:

```json
{
  "project": {
    "owner": "vpbodi-project",
    "number": 1,
    "status_field": "Status",
    "done_statuses": ["Done"],
    "include_archived": false,
    "include_pull_requests": false,
    "weighting": "tasks",
    "default_weight": 10
  },
  "milestone_weights": {
    "Protocol Specification": 30,
    "Core Runtime": 25,
    "SDK": 15,
    "Reference Renderer": 20,
    "Documentation": 10
  }
}
```

This is a partial example; retain the full file to preserve the visual design.

- **Milestone progress:** number of included items with a configured done status
  divided by number of included items assigned to the milestone. Both the
  percentage and completed/total count appear in the card.
- **Overall, default `tasks`:** completed items across all milestones / all
  included items. Every task has equal weight.
- **Overall, optional `milestones`:** change `weighting` to `milestones` for
  manually weighted milestone percentages. The mapping `milestone_weights`
  determines the weight and display order of known milestone titles; other
  titles use `default_weight`. Weights need not sum to 100. At least one included
  milestone needs positive weight. Weights do not affect task counts.
- Completion follows the **Project Status** field, not the native repository
  issue closed state. If you want closed issues to count as Done automatically,
  configure your Project's built-in status automation accordingly.
- Drafts are included. Pull requests and archived items are excluded by default.
  Change their options to true if desired. Archived completed items may change
  the totals when excluded. The query pages through every matching Project item,
  rather than applying a view filter.
- Missing status means incomplete. Configured completion names are
  case-insensitive.
- Texts, colors and stage remain configurable. The 1440-pixel-wide PNG has a
  dynamic height and truly transparent background and border. The `colors` object controls the default dark theme; `light_colors` overrides it for the light theme. The `background` and `border` support the value `transparent` or any six-digit hex color. Percentages are rounded to the
  nearest whole number; the bars use the unrounded values.

## Local development

Python 3.10+ (CI uses 3.12).

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
```

Set `PROJECT_TOKEN` securely in your local environment for live data, then run:

```bash
python scripts/generate.py --both
```

To test the design offline without accessing GitHub:

```bash
python scripts/generate.py --config examples/status.example.json --output examples/status.png --both
```

The example config is deliberately static and is not used by the live workflow.

## License

The generator and accompanying project files are licensed under
[Apache License 2.0](LICENSE).
The bundled Inter fonts are separately licensed under the
[SIL Open Font License 1.1](assets/fonts/OFL.txt).
