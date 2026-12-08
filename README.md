<a id="readme-top"></a>

<!-- PROJECT SHIELDS -->
[![Contributors][contributors-shield]][contributors-url]
[![Forks][forks-shield]][forks-url]
[![Stargazers][stars-shield]][stars-url]
[![Issues][issues-shield]][issues-url]
[![MIT License][license-shield]][license-url]
[![LinkedIn][linkedin-shield]][linkedin-url]

<!-- TABLE OF CONTENTS -->
<details>
  <summary>Table of Contents</summary>
  <ol>
    <li>
      <a href="#about-the-project">About The Project</a>
      <ul>
        <li><a href="#description">Description</a></li>
        <li><a href="#planned-features">Planned Features</a></li>
        <li><a href="#built-with">Built With</a></li>
      </ul>
    </li>
    <li>
      <a href="#getting-started">Getting Started</a>
      <ul>
        <li><a href="#prerequisites">Prerequisites</a></li>
        <li><a href="#installation">Installation</a></li>
        <li><a href="#configuration">Configuration</a></li>
        <li><a href="#usage">Usage</a></li>
        <li><a href="#ai-code-workflows">AI Code Workflows</a></li>
        <li><a href="#changelog-workflow">Changelog &amp; Tag Backfill</a></li>
        <li><a href="#dependency-maintenance">Dependency Maintenance</a></li>
        <li><a href="#code-coverage">Code Coverage</a></li>
        <li><a href="#governance-and-templates">Governance &amp; Templates</a></li>
        <li><a href="#tests">Tests</a></li>
      </ul>
    </li>
    <li>
      <a href="#contributing">Contributing</a>
      <ul>
        <li><a href="#license">License</a></li>
        <li><a href="#contact">Contact</a></li>
      </ul>
    </li>
  </ol>
</details>

<!-- ABOUT THE PROJECT -->
<a id="about-the-project"></a>
# 🧠 About The Project — Dev Tools

<p align="center">
  <a href="https://github.com/nlabrazi/dev-tools">
    <img src="public/assets/images/screenshot.png" alt="Dev Tools workflow menu in dry-run mode" width="100%" />
  </a>
</p>

<a id="description"></a>
### ℹ️ Description

Dev Tools is a Python CLI control deck designed to automate local Git, dependency maintenance, code coverage, and repository governance workflows across multiple repositories. It guides each workflow in the terminal, supports `--dry-run` simulation, and asks for explicit confirmation before mutating files or Git references.

- 🖥️ **Terminal navigation** keeps the current action and its result on screen until you press Enter to return. Type `?` for command descriptions and aliases. Cyan identifies navigation and information, green marks success, yellow flags warnings and confirmations, and red signals errors or danger. Status labels also work in monochrome.
- 🔧 **`[1] Auto Commit`**: interactive staging, commit, and push on the configured integration branch (`staging`) with message preview and Ollama/heuristic Conventional Commit generation.
- 🔁 **`[2] Merge`**: Pull Request creation and auto-merge between integration and base branches via `gh`, with automatic post-merge `staging` synchronization.
- 🔎 **`[3] Review Code`** & 💬 **`[4] Comment Code`**: read-only Ollama-assisted code explanations in French and conservative, preview-confirmed source comment suggestions.
- 📝 **`[5] Changelog`**: [Keep a Changelog 1.1.0](https://keepachangelog.com/en/1.1.0/) + [SemVer 2.0.0](https://semver.org/spec/v2.0.0.html) generation from Conventional Commits with automatic security routing, deduplication, and full SemVer tag backfill when `CHANGELOG.md` is missing.
- ⏳ **`[6] Sync`**: safe fast-forward synchronization of local base branches with `origin/HEAD` resolution and override support.
- 📦 **`[7] Dependency Maintenance`**: single-repo or `ALL` audit with Decision Dashboard, Renovate `Auto`/`Manuel` badges, Jenkins & GHA CI status, fleet major updates view, compact JSON snapshot export (`--export-majors`), npm Workspaces lockfile drift detection, Renovate lookup warnings, Ollama-assisted PR risk analysis, stack-aware validations, and production rollback checklist.
- 📊 **`[8] Code Coverage`**: multi-repo coverage audit (JS/TS, Python, Ruby), test runner & provider discovery, single-repo or `ALL` coverage execution, and automated `.gitignore` hardening for coverage artefacts.
- 📄 **`[9] Governance & Templates`**: cross-repo audit of `README.md`, `CHANGELOG.md`, `LICENSE`, and `package.json` `"license"` consistency, plus interactive scaffolding from canonical `dev-platform/templates/` (`DEVTOOLS_TEMPLATES_DIR`).
- 🔒 **Security guardrails** preventing unintended transmission of Git diffs or files to remote Ollama hosts without explicit opt-in.

---

<a id="planned-features"></a>
## 🚀 Planned Features

- 📦 Add a true non-interactive mode for CI usage and fully scripted routines.
- 🎯 Allow repository filtering by name, root directory, or execution step.
- 📊 Produce structured final reporting for completed actions, skips, and errors.
- 🔌 Extend integrations beyond GitHub CLI for PR and release workflows.
- ⚙️ Introduce configuration profiles to chain multiple execution strategies depending on the context.

---

<a id="built-with"></a>
### 🏗️ Built With

* [![Python][Python.io]][Python-url]
* [![Git][Git.io]][Git-url]
* [![GitHub CLI][GitHubCLI.io]][GitHubCLI-url]
* [![Ollama][Ollama.io]][Ollama-url]
* [![Rich][Rich.io]][Rich-url]

<p align="right">(<a href="#readme-top">back to top</a>)</p>

<!-- GETTING STARTED -->
<a id="getting-started"></a>
# ✅ Getting Started

<a id="prerequisites"></a>
### 📋 Prerequisites

- **Python 3.11+** with `venv` and `pip`
- **Git** (`git`)
- **GitHub CLI (`gh`)** authenticated for Pull Request creation, merge, and Renovate inspection
- **Ollama** *(optional)* for AI-assisted commit/PR messages, code reviews, comment suggestions, and Renovate PR analysis

<a id="installation"></a>
### 💻 Installation

```bash
# Clone the repository
git clone https://github.com/nlabrazi/dev-tools.git
cd dev-tools

# Create and activate a virtual environment
python3 -m venv .venv
source .venv/bin/activate  # On Windows use `.venv\Scripts\activate`

# Install dependencies
python3 -m pip install --upgrade pip
python3 -m pip install -r requirements.txt

# Set up environment variables
cp .env.example .env
# Update .env with your local repositories, branches, templates path, and Ollama settings
```

<a id="configuration"></a>
### 🧩 Configuration

[`run.py`](run.py) automatically loads a `.env` file from the project root when present (see [`.env.example`](.env.example)). Environment variables already defined in your shell take precedence.

Minimal example:

```dotenv
DEVTOOLS_ROOT_DIRS=/home/you/code/pers:/home/you/code/bricolage
DEVTOOLS_HEAD_BRANCH=staging
DEVTOOLS_REMOTE=origin
DEVTOOLS_TEMPLATES_DIR=/home/you/code/bricolage/dev-platform/templates
OLLAMA_HOST=http://localhost:11434
```

Key environment variables:

- `DEVTOOLS_ROOT_DIRS`: root directories to scan (separated by `:` on Linux/macOS or `;` on Windows).
- `DEVTOOLS_HEAD_BRANCH`: integration branch targeted by auto-commits and merges (default: `staging`).
- `DEVTOOLS_BASE_BRANCH`: forces a base branch instead of resolving `origin/HEAD` with `master` fallback.
- `DEVTOOLS_REMOTE`: default Git remote (default: `origin`).
- `DEVTOOLS_TEMPLATES_DIR`: canonical templates directory consumed by `[9] Governance & Templates` (default: `../dev-platform/templates`).
- `DEVTOOLS_GIT_TIMEOUT` / `GH_PR_MERGE_TIMEOUT`: Git command timeout (`60s`) and PR merge confirmation timeout (`90s`).
- Set `DEVTOOLS_NO_CLEAR=1` to keep a continuous transcript and skip return prompts and text animations. Redirected input or output also uses this behavior.
- Set `DEVTOOLS_NO_ANIMATION=1` for instant text while keeping the interactive screens. Each time the main menu opens, its workflow names appear in order with a typing effect that takes about 0.3 seconds in total. Command help appears immediately. Workflow headings and Git previews reveal their opening characters in up to four 25 ms steps.
- `ENABLE_OLLAMA`: `1` enabled, `0` disabled.
- `OLLAMA_HOST`, `OLLAMA_MODEL`, `OLLAMA_TIMEOUT`, `OLLAMA_NUM_CTX`: Ollama connection and model configuration.
- `OLLAMA_MAX_REVIEW_DIFF_CHARS` (`12000`) & `OLLAMA_MAX_REVIEW_FILE_CHARS` (`14000`): context limits for review prompts.
- `OLLAMA_ALLOW_REMOTE` & `OLLAMA_ALLOW_REMOTE_CONTEXT`: explicit security opt-in required to send diffs or summaries to a non-local Ollama host.

<a id="usage"></a>
### ▶️ Usage

```bash
# Simulate all actions without modifying repositories
python3 run.py --dry-run

# Execute the real workflow
python3 run.py --prod

# Show CLI help and resolved defaults
python3 run.py --help
```

Execution rules & command prompt:

- `--dry-run` and `--prod` are mutually exclusive; one of them is required.
- At the `dev-tools>` prompt, enter a number (`1`–`9`, `q`) or an alias: `commit`, `merge`/`pr`, `review`, `comment`, `changelog`, `sync`, `maintenance`/`deps`/`bump`, `coverage`/`cov`, `templates`/`docs`/`license`, `quit`/`exit`.
- Auto Commit and Merge let you pick a single repository; Dependency Maintenance and Code Coverage support both single-repository selection and `ALL`.
- Review Code, Governance Audit, and Coverage Audit never modify source files.
- In `--dry-run` mode, file writes, comments, template scaffolding, changelog updates, and report exports are simulated without mutating files or Git references (`git fetch` is also skipped).

<a id="ai-code-workflows"></a>
### 🔎 AI Code Workflows

Both **`[3] Review Code`** and **`[4] Comment Code`** ask you to pick a repository and a code scope:

- **Current changes**: unstaged worktree changes.
- **Staged changes**: changes prepared for the next commit.
- **Compare with branch**: diff between a base branch and `HEAD`.
- **Specific commit/ref**: changes introduced by an older commit or Git ref.
- **Specific file**: current content and worktree diff for one repository-relative file.

#### Review Code

Sends the selected context to Ollama and generates a French explanation covering purpose, technical context, important files, behavior, points to check, and risks. Strictly read-only.

The **Review Result** panel has a green border. When the review identifies points to check or risks, they appear in separate panels with yellow and red borders respectively.

#### Comment Code

Proposes a concise set of high-value source comments (target file, unique anchor, placement, comment text, rationale), displays a full preview, and asks for confirmation (`Apply these comments to source files? (y/N)`) before writing. Application skips missing/ambiguous anchors, deduplicates existing comments, and blocks sensitive files, lockfiles, binaries, and paths outside the repository.

<a id="changelog-workflow"></a>
### 📝 Changelog & Tag Backfill

Selecting **`[5] Changelog`** scans configured repositories and maintains [`CHANGELOG.md`](CHANGELOG.md) in **Keep a Changelog 1.1.0** + **SemVer 2.0.0** format:

- Maps Conventional Commits into standard sections (`Added`, `Changed`, `Deprecated`, `Removed`, `Fixed`, `Security`), routing security-related fixes (`cve`, `xss`, `csrf`, `vuln`, `security`, `sanitize`, `secret`) directly under `### Security`.
- Migrates legacy changelog headers, normalizes/deduplicates entries, and computes the next SemVer label or `[Unreleased]` section automatically.
- **Tag backfill**: when `CHANGELOG.md` is missing in a repository that already has `vX.Y.Z` SemVer tags, offers to backfill all historical release sections from Git tags with their original commit dates.
- Safeguards commit & push by aborting if unrelated staged files are present.

<a id="dependency-maintenance"></a>
### 🛡️ Dependency Maintenance

Selecting **`[7] Dependency Maintenance`** (single repository or `ALL`) renders a **Decision Dashboard** showing project state, Renovate mode (`⚡ Auto` / `🖐 Manuel`), runtime alignment, workspace lockfile drift, Renovate lookup warnings, real CI status (Jenkins commit status + GitHub Actions), and open Renovate PRs with visual risk badges (`🟢 AUCUN RISQUE`, `🟡 À VÉRIFIER`, `🔴 BREAKING CHANGE / BLOQUÉ`). In **`ALL`** mode (or non-interactively via `python3 run.py --prod --export-majors`), non-Renovate repositories are skipped cleanly, a deduplicated fleet major-updates table is rendered, and a compact JSON snapshot (0 LLM tokens) is exported to `dev-skills/.local/pending-majors.json` (overridable via `--output` or `DEVTOOLS_MAJORS_EXPORT_PATH`). Single-repo mode exposes 4 guided workflows:

1. **`[1] 🚀 Déployer / Aligner Renovate`**: switches to `staging` (after confirmation), generates or updates `renovate.json` extending `github>nlabrazi/dev-platform//configs/renovate/base`, aligns CI/Docker runtimes, auto-formats edited JSON with Biome when configured, adapts `deploy.sh` for `uv pip install` when needed, and chains **Auto-Commit** + **Promotion `staging → master/main`**.
2. **`[2] ⚡ Traiter les PRs Renovate (Bump guidé)`**: displays French Ollama-assisted risk analysis per open PR, blocks merges when `CI == FAIL`, pulls `staging`, runs stack-aware local check/test validations separating `PASS`, `FAIL`, `SKIPPED`, `PENDING`, and `UNKNOWN`, and offers `staging → base` promotion.
3. **`[3] 🔍 Inspecter en détail & Exporter`**: inspects any PR number with Ollama, displays rollback plans and detailed tables, or exports `<repo>-maintenance-audit.json` and `.md` (simulated in `--dry-run`).
4. **`[4] 🩺 Checklist Production & Post-déploiement`**: inspects `.venv` symlinks and backup directories, displays instant rollback steps, tracks interrupted sessions in `.git/devtools-maintenance-journal.json`, and keeps `Scheduled jobs: PENDING VERIFICATION` explicit until confirmed in Sentinel.

<a id="code-coverage"></a>
### 📊 Code Coverage

Selecting **`[8] Code Coverage`** opens a dedicated 4-action console across all discovered repositories (supporting JS/TS with `Vitest`, `Jest`, `node:test`, `Playwright`, `@nlabrazi/config-vitest`; Python; and Ruby):

1. **`[1] Audit global`**: summarizes coverage readiness across repositories (`PRÊTS`, `À FINALISER`, `À INSTALLER`, `HORS SCOPE`).
2. **`[2] Audit détaillé`**: shows installed versions, transitive coverage providers, detected runners, and E2E suites.
3. **`[3] Lancer le coverage`**: runs the coverage suite for a selected repository or `ALL` measurable repositories.
4. **`[4] Sécuriser les .gitignore`**: detects tracked coverage artefacts and appends missing ignore rules (`coverage/`, `htmlcov/`, `.coverage`, `lcov.info`, etc.) automatically.

<a id="governance-and-templates"></a>
### 📄 Governance & Templates

Selecting **`[9] Governance & Templates`** consumes the canonical templates from `dev-platform/templates/` (via `DEVTOOLS_TEMPLATES_DIR`) and provides two actions:

1. **`[1] Audit all repos`**: prints a governance table verifying `README.md` presence and valid license links, Keep a Changelog `CHANGELOG.md` compliance, `LICENSE` type (`mit` / `proprietary`), and `package.json` `"license"` alignment (`MIT` vs `UNLICENSED`).
2. **`[2] Scaffold LICENSE/CHANGELOG/README for one repo`**: renders `LICENSE`, starter `CHANGELOG.md`, and/or `README.md` with visibility-aware shields (`public` vs `private`), license-aware Contributing/License sections, and strict placeholder validation (fully respecting `--dry-run`).

<a id="tests"></a>
### 🧪 Tests

The suite currently runs **240 unit tests** across `core/`, `utils/`, and `run.py`, and CI ([`Jenkinsfile`](Jenkinsfile)) enforces a **70% minimum coverage threshold**.

```bash
# Run the full Rich test runner (240 tests)
python3 -m tests

# Run a targeted test module
python3 -m tests tests.test_templates

# Stop on first failure
python3 -m tests --failfast

# Standard unittest discovery
python3 -m unittest discover -s tests -v

# Run tests with coverage enforcement (matching CI)
python3 -m coverage run --source=core,utils,run -m tests
python3 -m coverage report --fail-under=70
```

<p align="right">(<a href="#readme-top">back to top</a>)</p>

<!-- CONTRIBUTING -->
<a id="contributing"></a>
# 🙌 Contributing

Contributions are welcome, especially on a tool that orchestrates sensitive Git and maintenance workflows. Keep changes focused, documented, and backed by tests.

1. Fork the repository
2. Create a feature branch (`git checkout -b feat/my-feature`)
3. Commit using [Conventional Commits](https://www.conventionalcommits.org/) (`git commit -m "feat: add my feature"`)
4. Run `python3 -m tests` and verify coverage before pushing
5. Push your branch (`git push origin feat/my-feature`)
6. Open a Pull Request

See [`CHANGELOG.md`](CHANGELOG.md) for release history.

<p align="right">(<a href="#readme-top">back to top</a>)</p>

<!-- LICENSE -->
<a id="license"></a>
### 📄 License

Distributed under the **MIT License**. See [`LICENSE`](LICENSE) for full terms.

<p align="right">(<a href="#readme-top">back to top</a>)</p>

<!-- CONTACT -->
<a id="contact"></a>
### 📬 Contact

- 💼 [LinkedIn][linkedin-url]
- 📨 [Open an issue][issues-url]
- 🌐 [Portfolio](https://www.nabster.dev/)

<p align="right">(<a href="#readme-top">back to top</a>)</p>

<!-- MARKDOWN LINKS & IMAGES -->
[contributors-shield]: https://img.shields.io/github/contributors/nlabrazi/dev-tools.svg?style=for-the-badge
[contributors-url]: https://github.com/nlabrazi/dev-tools/graphs/contributors
[forks-shield]: https://img.shields.io/github/forks/nlabrazi/dev-tools.svg?style=for-the-badge
[forks-url]: https://github.com/nlabrazi/dev-tools/network/members
[stars-shield]: https://img.shields.io/github/stars/nlabrazi/dev-tools.svg?style=for-the-badge
[stars-url]: https://github.com/nlabrazi/dev-tools/stargazers
[issues-shield]: https://img.shields.io/github/issues/nlabrazi/dev-tools.svg?style=for-the-badge
[issues-url]: https://github.com/nlabrazi/dev-tools/issues
[license-shield]: https://img.shields.io/badge/license-MIT-green?style=for-the-badge
[license-url]: LICENSE
[linkedin-shield]: https://img.shields.io/badge/-LinkedIn-black.svg?style=for-the-badge&logo=linkedin&colorB=555
[linkedin-url]: https://www.linkedin.com/in/nabil-labrazi/
[Python.io]: https://img.shields.io/badge/Python_3.11+-3670A0?style=for-the-badge&logo=python&logoColor=ffdd54
[Python-url]: https://www.python.org/
[Git.io]: https://img.shields.io/badge/Git-F05032?style=for-the-badge&logo=git&logoColor=white
[Git-url]: https://git-scm.com/
[GitHubCLI.io]: https://img.shields.io/badge/GitHub%20CLI-181717?style=for-the-badge&logo=github&logoColor=white
[GitHubCLI-url]: https://cli.github.com/
[Ollama.io]: https://img.shields.io/badge/-Ollama-000000?style=for-the-badge&logo=ollama&logoColor=white
[Ollama-url]: https://ollama.com/
[Rich.io]: https://img.shields.io/badge/Rich-FAA61A?style=for-the-badge&logo=rich&logoColor=white
[Rich-url]: https://github.com/Textualize/rich
