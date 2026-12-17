# Contributing

Use the repository’s Issues tab for questions, bugs, and feature proposals.
For a bug, include the component, Python version, command, and a synthetic
case that reproduces the problem. Use the private channel described in
[SECURITY.md](SECURITY.md) for suspected vulnerabilities.

Set up the [Python environment](docs/pizza-counter.md#python-environment).
From the repository root, run the tests before opening a pull request.

```sh
python -m pytest -q
```

Edit skills in [skills/](skills/). Follow the [Agent Skills specification](https://agentskills.io/specification).
Keep each directory name and its `name` field identical. Link optional procedures
from `SKILL.md` using paths relative to that skill. Test discovery copies in
a separate directory with [the installer](README.md#install-for-automatic-discovery).

For shared runners, guides and tests, edit the template under
`skills/eval-setup/assets/offline/` first. Sync the demo and check the
manifest. The demo keeps its own component registrations.

```sh
python skills/eval-setup/scripts/install.py --mode sync
python skills/eval-setup/scripts/install.py --mode check
```

The template inventory in `skills/eval-setup/scripts/template.json` lists the
files that must ship with the setup skill. Update it when adding or retiring
files. For a release, keep its `release`, the six skill metadata versions and
the project version in sync. Record migration steps in [CHANGELOG.md](CHANGELOG.md).

GitHub Actions runs the tests and audits on Python 3.10–3.13 without live
model calls. To repeat the static checks locally, install the development
tools in your virtual environment.

```sh
python -m pip install ruff==0.15.11 mypy==1.19.0 types-PyYAML==6.0.12.20250915
ruff check .
mypy --ignore-missing-imports --follow-imports=silent tests skills/eval-setup/scripts scripts *.py
```

In the pull request, say what changed, how you verified it, and which
instructions or scaffold files it affects. Use synthetic data for new
examples and keep local reports, credentials, and raw traces out of the diff.
