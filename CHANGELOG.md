# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- Calibrate Renovate 45.6.1 Dependency Dashboard parser for multi-target updates, Docker tag suffixes, manager/manifest nesting, deprecations/replacements, and separation of `Pending Approval` vs `Pending Status Checks`.
- Display Renovate `Auto`/`Manuel` mode badges, live Jenkins commit status in the CI column, per-repo major count, and a deduplicated fleet major-updates table in `[7] Dependency Maintenance` (`ALL`).
- Export a compact, deterministic JSON snapshot (`dev-skills/.local/pending-majors.json`) from `[7] ALL` and non-interactively via `--export-majors` (`--output`, `DEVTOOLS_MAJORS_EXPORT_PATH`).

### Changed

- Use a single continuous fleet progress bar in `[7] ALL` and filter out repositories without Renovate configuration instead of flagging false `RENOVATE ABSENT` errors.
- Remove legacy Mend wording in maintenance warnings and documentation.

## [v1.23.0] - 2026-12-08

### Changed

- Keep results on screen until Enter returns to the menu. Move workflow descriptions and aliases into `?` help.
- Use labeled, color-coded feedback for Git workflows and a short, optional typing effect for the main menu, workflow headings and previews.
- Outline the Review Result panel in green. Points to check appear in yellow and risks in red.
- Remove the ASCII-art banners and the pyfiglet dependency.

## [v1.21.0] - 2026-11-24

### Added

- Redesign maintenance and main console into compact interactive Amstrad prompt
- Introduce retro Amstrad console theme, compact headers, and command prompt helpers

### Fixed

- Run stack-aware check/test validations and auto-format edited JSON with Biome
- Detect workspace lockfile drift and Renovate Detected Dependencies updates

## [v1.19.0] - 2026-11-20

### Added

- Add clear screen functionality and integrate into coverage and maintenance workflows

## [v1.18.0] - 2026-11-20

### Added

- Add support for running coverage on all repos with skip confirm option

## [v1.17.4] - 2026-11-19

### Fixed

- Update coverage report to fail under 70%

## [v1.17.3] - 2026-11-19

### Changed

- Add comprehensive tests for maintenance workflow

## [v1.17.2] - 2026-11-19

### Changed

- Add comprehensive tests for sync workflow functions

## [v1.17.1] - 2026-11-18

### Changed

- Refactor coverage command finding and script analysis logic

## [v1.17.0] - 2026-11-18

### Added

- Add code coverage support and update dependencies

## [v1.16.0] - 2026-11-18

### Added

- Add live progress bar, timeout, and fast path for unity projects

### Fixed

- Restrict default roots strictly to code directories

## [v1.15.0] - 2026-11-17

### Added

- Integrate code coverage audit, test execution, and gitignore workflows

### Changed

- Extract data-driven menu structure and deduplicate repo collection

### Fixed

- Skip virtualenv and speech directories from project search

## [v1.14.1] - 2026-11-16

### Fixed

- Remove --only-explicit flag from bundle outdated command

## [v1.14.0] - 2026-11-16

### Added

- Add ruby gem update support to maintenance workflow

## [v1.13.3] - 2026-11-15

### Fixed

- Restore package.json files on npm install failure

## [v1.13.2] - 2026-11-15

### Changed

- Enhance npm package.json handling and installation logic

## [v1.13.1] - 2026-11-15

### Changed

- Improve npm update logic with better semver handling

## [v1.13.0] - 2026-11-14

### Added

- Add direct staging updates functionality
- Add support for nlabrazi config packages

## [v1.12.1] - 2026-11-13

### Fixed

- Fix staging fast-forward sync, add progress bar and improve UI spacing

## [v1.12.0] - 2026-11-13

### Added

- Add automated renovate onboarding workflow per project
- Add concise decision dashboard and readable risk cards

## [v1.11.0] - 2026-11-13

### Added

- Track and resume maintenance operations
- Prepare deployment and rollback checks
- Inspect configured production environments
- Connect maintenance to git workflows
- Run and report migration validations
- Prepare controlled migration changes
- Add migration and risk assessment models with planner and reporter integration
- Add analyzer module with risk assessment capabilities
- Add audit reporting and analysis capabilities
- Add renovate PR analysis and dependency dashboard inspection
- Add detector module with git and renovate inspection capabilities
- Add dependency maintenance functionality

### Changed

- Add renovate configuration file

### Fixed

- Handle git fetch commands properly in dry-run mode

## [v1.10.2] - 2026-09-20

### Changed

- Use virtual environment for python dependencies and tests

## [v1.10.1] - 2026-09-19

### Changed

- Add Jenkinsfile for CI pipeline
- Sort repositories case insensitively in picker

## [v1.9.1] - 2026-06-12

### Changed

- Replace rich components with custom ui utilities

## [v1.9.0] - 2026-06-12

### Added

- Add AI-assisted code review and comment workflows with Ollama integration

## [v1.8.0] - 2026-06-12

### Added

- Add comment application functionality with dry-run support

## [v1.7.0] - 2026-06-11

### Added

- Add code review functionality with French JSON output

## [v1.6.0] - 2026-06-11

### Added

- Implement repository picker and review target selection for code review workflow

## [v1.5.0] - 2026-06-11

### Added

- Add AI-powered code comment generation with Ollama integration

## [v1.4.0] - 2026-06-11

### Added

- Implement review context collection with git target support

## [v1.3.0] - 2026-06-11

### Added

- Add main menu with workflow options and interactive prompts

## [v1.2.0] - 2026-06-10

### Added

- Update default model to qwen3-coder:30b and add model resolution logic

## [v1.1.2] - 2026-04-10

### Added

- Ajout de fonctionnalités pour la génération assistée des messages de commit et de PR

### Changed

- Refactoring of git utilities and common functions
- Refactoring and adding tests for dev-tools
- Refactor core/commit and tests

## [v1.1.1] - 2026-04-10

### Changed

- Refactoring git utils functions to be more modular and reusable
- Refactoring and adding new utilities for handling environment variables and git operations

## [v1.1.0] - 2026-04-10

### Added

- Add release endpoint, guard empty jobs

## [v1.0.2] - 2026-04-10

### Changed

- Refactoring of git diff and filenames handling in utils/common.py
- Refactor conventional_commits.py and formatters.py
- Refactor git status and commit functions to improve modularity and readability

## [v1.0.1] - 2026-03-08

### Changed

- Update config file to reflect new directory structure

## [v1.0.0] - 2026-03-08

### Changed

- Refactor core scripts for improved readability and maintainability
- Refactoring of sync.py to include more functions for fetching, branch checking and pulling

## [v0.2.3] - 2026-03-02

### Changed

- Refactoring of core functionalities in dev-tools

## [v0.2.2] - 2026-03-01

### Changed

- Update ollama.py to use environment variables for optional parameters and improve error handling

## [v0.2.1] - 2026-03-01

### Added

- Update core/commit.py and core/formatters.py (2026-03-01 00:15)

### Changed

- Refactored commit.py and formatters.py to improve code readability and maintainability

## [v0.1.0] - 2025-06-12

### Changed

- Refactor into core modules and improve CLI UX

### Fixed

- Typo into commit regarding color
