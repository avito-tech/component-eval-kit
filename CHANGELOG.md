# Changelog

All notable changes to Component Eval Kit will be documented in this file.

## [Unreleased]

## [0.2.1] - 2026-12-18

### Added

- A README animation showing how the six Agent Skills work together.

### Changed

- Replaced the Pizza Counter animation with a diagram of the failing test.

## [0.2.0] - 2026-12-17

### Added

- A README animation showing how component evaluation works.

### Changed

- PR summaries now fail when the `stable` pass rate falls below
  `pass_threshold` or the paired bootstrap detects a significant drop.
  Passing summaries warn about individual regressions.
- `pass_threshold` must be a YAML number from 0 to 1. Remove quotes around
  values like `0.75`.

### Fixed

- Missing PyYAML type stubs in GitHub Actions.

### Upgrading from 0.1.0

- Update the skills and run `eval-setup` in `sync` mode.
- Set `pass_threshold: 1.0` to require all stable cases to pass.

## [0.1.0] - 2026-12-16

Initial public release.

### Added

- Six portable Agent Skills for setting up and running offline evaluations.
- Component-level evaluation with deterministic metrics.
- Dataset management with `candidate` and `stable` cases.
- Paired prompt comparisons with bootstrap confidence intervals.
- Pull request impact analysis and regression reporting.
- Interactive HTML reports for evaluation runs and comparisons.
- Pizza Counter, a sample chatbot with a local LLM and five synthetic test cases.
- Project-level skill installation and template synchronization.

[Unreleased]: https://github.com/avito-tech/component-eval-kit/compare/v0.2.1...HEAD
[0.2.1]: https://github.com/avito-tech/component-eval-kit/compare/v0.2.0...v0.2.1
[0.2.0]: https://github.com/avito-tech/component-eval-kit/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/avito-tech/component-eval-kit/releases/tag/v0.1.0
