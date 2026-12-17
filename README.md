# Development Status Generator

A generic, configurable PNG progress card for GitHub repository and organization READMEs.
Powered by Python, Pillow and GitHub Actions. No external API, logo, server or credentials required.

![Development Status preview](output/status.png)

The initial percentages are illustrative, not measurements of a real project.

## Set up on GitHub

1. Extract this archive into the root of your status repository. Include the hidden
   `.github` directory and the bundled fonts.
2. Change `status.json` to reflect your project.
3. Commit and push the contents to the default branch (usually `main`).
4. Enable GitHub Actions if necessary. Under **Settings → Actions → General**,
   ensure the workflow can write repository contents. The included workflow requests
   only `contents: write` for its generation job.
5. Open **Actions → Generate development status → Run workflow** on the default
   branch if you need to trigger the initial generation manually.

The workflow runs automatically when the configuration, generator, tests, fonts,
dependencies or workflow file change on the default branch. It tests the generator,
renders the PNG, and commits only `output/status.png` when its content changed.
No personal access token or scheduled job is necessary.

The generated commit uses GitHub's built-in token. Repository rulesets, branch
protection or organization policies may block direct pushes by Actions. If so,
adjust the narrowly scoped repository policy or use a manual pull request for
the generated PNG instead. Do not disable protections on unrelated repositories.

## Embed in a GitHub organization README

In your organization's public `.github` repository, edit `profile/README.md`.
Use a public status repository so the image can be retrieved without authentication.

```markdown
![Development Status](https://raw.githubusercontent.com/ORG/STATUS-REPO/main/output/status.png)
```

Replace `ORG`, `STATUS-REPO`, and `main` (if your default branch differs).
You can also center it and set its display width:

```html
<p align="center">
  <img src="https://raw.githubusercontent.com/ORG/STATUS-REPO/main/output/status.png" alt="Development Status" width="720">
</p>
```

The URL stays the same when the PNG is updated. GitHub's image proxy may cache the
old image for a while; the organization README does not need to be updated on
every change.

## Configuration

Edit `status.json`; no Python changes are required.

| Key | Purpose |
| --- | --- |
| `title` | Card title, defaults to Development Status |
| `stage` | Top-right stage label; empty string hides it |
| `overall_label` | Caption above the overall percentage |
| `target` | Target version/milestone; empty string hides it |
| `target_label` | Prefix for the target |
| `footer` | Right-hand footer; empty string hides it |
| `colors` | Background, border, text, muted, accent, track and divider as #RRGGBB |
| `components` | Ordered list of 1–50 components |

Example component:

```json
{"name": "Core Runtime", "progress": 20, "weight": 25}
```

- `progress` is a number from 0 to 100.
- `weight` is a non-negative number up to 1,000,000; at least one must be positive.
- Weights do not have to add up to 100. A zero-weight component remains visible but
  does not affect the overall progress.
- Decimal values are accepted. Displays are rounded to the nearest whole percentage
  (half up), while the bars use the unrounded values.
- Labels wrap automatically; height grows with the number and length of components.
  The output is 1440 pixels wide with transparent outer corners and a dark card.

The overall progress is calculated as:

```text
sum(progress_i × weight_i) / sum(weight_i)
```

For the included configuration, the exact result is 25.75%, displayed as 26%.
The progress inputs are maintained manually in JSON; generation and publishing
are automated. Issues, milestones and GitHub Projects are not queried.

## Local development

Requires Python 3.10+ (CI uses 3.12).

```bash
python -m venv .venv
source .venv/bin/activate
# Windows PowerShell: .venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python scripts/generate.py
python -m unittest discover -s tests -v
```

Use a different config or output location:

```bash
python scripts/generate.py --config status.json --output output/status.png
```

The bundled Inter fonts allow consistent rendering without relying on system
fonts. Their glyph coverage is primarily Latin/Greek/Cyrillic; other scripts
or emoji may require substituting a compatible font.

## License

The generator and its accompanying project files are licensed under
[Apache License 2.0](LICENSE).
The bundled Inter typefaces are separately licensed under the
[SIL Open Font License 1.1](assets/fonts/OFL.txt).
