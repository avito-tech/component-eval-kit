# Component Eval Kit

Read the relevant `skills/<name>/SKILL.md` before working on an evaluation.
Resolve references and bundled scripts from that skill's directory. Run project
commands at the root of the project being evaluated. Use the same kit for
related skills, including when a client has multiple versions installed.

| Task | Skill |
| --- | --- |
| Set up or check shared evaluation tools | [eval-setup](skills/eval-setup/SKILL.md) |
| Document the architecture and runtime risks | [eval-map-components](skills/eval-map-components/SKILL.md) |
| Build an evaluation for a component | [eval-create-suite](skills/eval-create-suite/SKILL.md) |
| Document scoring and check risk coverage | [eval-document-metrics](skills/eval-document-metrics/SKILL.md) |
| Add cases or promote reviewed expectations | [eval-curate-dataset](skills/eval-curate-dataset/SKILL.md) |
| Compare prompt changes and review regressions | [eval-tune-prompt](skills/eval-tune-prompt/SKILL.md) |

Keep new cases as `candidate` until their expectations have been reviewed.
Keep private traces, secrets, generated reports and local databases out of Git.

When maintaining the kit, edit shared files in `skills/eval-setup/assets/offline/`.
Follow [the sync and test instructions](CONTRIBUTING.md) to update the demo.
