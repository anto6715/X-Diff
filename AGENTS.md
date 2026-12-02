# Repository Guidelines

## Project Overview
`xdiff` is a general-purpose tool for exploring differences between datasets (PyPI distribution `xdiffly`, CLI command and import package `xdiff`). netCDF is the only comparator today; the architecture is format-agnostic (see "adding a new artifact type"). It discovers artifacts in two directory trees, pairs them by relative path, file name or a common regex pattern, and produces a rich terminal report with per-variable numeric metrics. Python 3.11–3.14 is supported; the local environment pins 3.14.6 (see `.python-version`).

## Project Structure & Module Organization

```
xdiff/
├── management/      CLI argument parsing and entrypoints (Click-based)
├── core/
│   ├── main.py      Public facade: execute() and build_request() helpers
│   ├── service.py   ComparisonService: orchestrates discovery → matching → comparison
│   └── dask_runtime.py  Dask client helpers (lazy import, used only when a Dask option is given)
├── comparators/
│   ├── base.py      ArtifactComparator ABC (artifact_kind + compare())
│   └── netcdf.py    NetcdfComparator: xarray-backed numeric comparison
├── compare/
│   └── ncdiff.py    Legacy compatibility proxy → comparators.netcdf (keep but do not extend)
├── discovery/
│   └── filesystem.py  FileSystemArtifactDiscovery: glob-based artifact discovery
├── matching/
│   └── default.py   DefaultArtifactMatcher: pairs one to one by relative path, then file name, then common pattern; unpaired or ambiguous files become one-sided matches
├── exceptions/      Domain exceptions: AmbiguousMatch, LastTimestepTimeCheckException,
│                    NoMatchFound, UnsupportedArtifactTypeError
├── model/           Result objects: Artifact, ArtifactKind, ArtifactMatch, BoundingBox, CompareMode,
│                    CompareRequest, CompareResult, Comparison, ComparisonReport
├── plotting/
│   ├── spec.py      PlotSpec / PlotSource builders: all the plot logic (slicing, differencing, skips)
│   └── renderers/   matplotlib_renderer.py (static -o FILE) and server.py (live Panel/Bokeh server)
├── printlib/
│   ├── formatter.py Rich-based report renderer
│   └── progress.py  ProgressReporter hierarchy (RichProgressReporter, TextProgressReporter,
│                    NullProgressReporter) + create_progress_reporter() factory
├── utils/
│   ├── log.py       Logging configuration helper
│   └── regex.py     common_pattern_key() / common_pattern_exists() for filename matching
└── conf/
    └── global_settings.py  Default settings (DEFAULT_NAME_TO_COMPARE, DEFAULT_COMMON_PATTERN, …)
```

Root files `pyproject.toml`, `uv.lock`, and `README.md` define packaging and user-facing behavior. `docs/` stores screenshot assets and feature guides. No sample data is tracked (`*.nc` is gitignored). `changes.d/` holds towncrier changelog fragments.

## CLI Commands

The installed script is `xdiff` (defined in `pyproject.toml` under `[project.scripts]`).

```
xdiff dirs <REFERENCE_PATH> <COMPARISON_PATH> [OPTIONS]   # compare two directories
xdiff files <REFERENCE.nc> <COMPARISON.nc> [OPTIONS]      # compare two files directly
xdiff plot <REFERENCE.nc> <COMPARISON.nc> [OPTIONS]       # plot where two files differ
```

Key options across the subcommands (`-v`, `--last-time-step`, `--bbox` apply to `plot` too; `-f`, `--common-pattern` and the Dask options are for `dirs`/`files` only):

| Option | Description |
|---|---|
| `-f / --filter` | Glob filter for files (default `*.nc`) |
| `--common-pattern` | Regex identifying a common substring between filenames (e.g. `\d{8}`) |
| `-v / --variables` | Variable(s) to compare; repeatable. `NAME` compares the same name on both sides; `REF=CMP` maps differently-named variables (e.g. `thetao=votemper`) |
| `--last-time-step` | Compare only the last time step |
| `--bbox LON_MIN LON_MAX LAT_MIN LAT_MAX` | Crop both inputs to a lon/lat box before comparing (same-grid inputs of different extent; supports 1-D and 2-D lon/lat coords) |
| `-w / --dask-workers N` | Run in parallel on a local Dask cluster with N workers (enables Dask) |
| `--dask-scheduler` | Attach to an external Dask scheduler by address |
| `--dask-scheduler-file` | Attach to an external Dask scheduler via scheduler file |
| `--no-progress` | Disable live progress bar |

Exit code 0 = all comparisons passed; exit code 1 = one or more failures, nothing was compared, or the run stopped on an error; exit code 2 = invalid command-line usage.

`plot`-specific options (needs the `plot` extra):

| Option | Description |
|---|---|
| `-o / --output FILE` | Write a static image; the extension picks the format (`.png`/`.pdf`/`.svg`). Omit for the live interactive server. |
| `--scale auto\|linear\|log` | Colour scale of the static image (default `auto`): linear, or a signed log scale for differences spanning many orders of magnitude. Ignored without `-o`. |
| `--port N` | Port for the live server (default `5006`; fails fast if busy, never auto-incremented). Ignored with `-o`. |
| `--no-open` | Do not auto-open a browser; print the URL (for headless / `ssh -L` sessions). |

Without `-o`, `plot` starts a Panel/Bokeh server bound to `localhost` and blocks until Ctrl-C (exit 0) — a sidebar-driven app to browse every variable, step through time/depth, adjust colour limit/colormap/smooth-blocks live, and optionally overlay a web-map basemap. With `-o` it renders one full-size difference image per variable and exits.

## Build, Test, and Development Commands

Use `uv` for all local setup and execution:

- `uv sync`: create the virtual environment and install runtime + dev dependencies (the default `dev` group pulls in the `all` extra, so the full toolchain is present).
- `uv sync --no-default-groups`: install only the base runtime — serial execution, no Dask. This mirrors what PyPI users get from `pip install xdiffly`.
- `uv sync --no-default-groups --extra dask`: base runtime plus the optional Dask backend (`dask`, `distributed`, `bokeh`); this is what `pip install "xdiffly[dask]"` provides.
- `uv sync --no-default-groups --extra plot`: base runtime plus the optional plotting backend (`matplotlib` for static images; `holoviews`, `panel`, `bokeh`, `datashader` for the live server); this is what `pip install "xdiffly[plot]"` provides. Required for the `plot` subcommand. No cartopy/geoviews — maps are plain lon/lat with the data's NaN mask as land; the live server can optionally overlay holoviews' built-in web-map tiles (Carto/OSM/Esri) when online.
- `uv sync --no-default-groups --extra all`: base runtime plus every optional backend (`pip install "xdiffly[all]"`). `uv sync` and `uv tool install` install exactly what one command asks for and drop extras you leave out, so request every extra you need in a single command. When adding a new extra, also list it in `all` (`tests/test_packaging.py` enforces this).
- `uv run xdiff files <ref.nc> <cmp.nc>` / `uv run xdiff dirs <ref_dir> <cmp_dir>`: run the CLI against your own netCDF files.
- `uv run xdiff --help`: verify argument parsing and exposed options.
- `uv build`: create wheel and sdist artifacts in `dist/`.
- `uv run python -m compileall xdiff`: quick syntax check before opening a PR.

CI mirrors the same commands (see `.github/workflows/tests.yml`):

- `uv sync --group dev`: install runtime + dev dependencies.
- `uv run ruff check xdiff tests` and `uv run ruff format --check xdiff tests`: lint and format checks (a dedicated `lint` job).
- `uv run pytest --cov --cov-report=term-missing`: run tests with coverage. Everyday PRs use Python 3.11 and 3.14; `release/X.Y.Z` PRs and pushes to `master` use the full 3.11–3.14 matrix.
- `uv sync --python 3.11 --group dev --upgrade --resolution lowest-direct` then `uv run --no-sync pytest`: the tests again on Python 3.11 with the lowest allowed versions of the direct dependencies (a `lowest-dependencies` job, on PRs only). Run it on a copy of the repository, not in your checkout: `--upgrade` rewrites `uv.lock`. Without `--python 3.11`, uv uses `.python-version` (3.14) and resolves other versions than CI.
- `uv run towncrier check --compare-with origin/<base>`: validate changelog entries on non-release PRs.

## Coding Style & Naming Conventions

Target Python 3.11+ and follow the existing style: four-space indentation, `snake_case` for modules/functions/variables, and `PascalCase` for classes (e.g. `ComparisonService`, `NetcdfComparator`). Keep imports grouped cleanly, prefer `pathlib.Path` over raw path strings, and preserve explicit type hints in public code paths. Use `from __future__ import annotations` at the top of new modules. Ruff is configured in `pyproject.toml` (line length 120; `E`/`W`/`F`/`I`/`UP`/`B` rules) and enforced in CI — run `uv run ruff check` and `uv run ruff format` before opening a PR, and avoid unrelated reformatting.

When adding a new artifact type: create a `comparators/<type>.py` implementing `ArtifactComparator`, add a new `ArtifactKind` value in `model/artifact.py`, update `infer_artifact_kind()`, and register the comparator in `service.load_default_comparators()`.

## Testing Guidelines

The repository runs `pytest` in CI on pull requests and pushes to `master`. Test files live under `tests/` and follow the naming pattern `test_<module>.py` (e.g. `test_service.py`, `test_ncdiff.py`). The one exception is `tests/smoke_base_install.py`: it is a plain script, deliberately not named `test_*.py` so pytest does not collect it, because it runs in an environment that has neither pytest nor the extras. Keep fixtures small and deterministic. Run the full suite locally with:

```
uv run pytest --cov --cov-report=term-missing
```

Every non-release PR must include at least one towncrier changelog fragment under `changes.d/` using the format `<PR number>.<type>.md`, where `<type>` is one of `feature`, `bugfix`, `doc`, or `misc`. The CI `towncrier check` will fail otherwise.

## Changelog Fragments

Fragment files live in `changes.d/` and follow the pattern `<PR number>.<type>.md` (towncrier renders the number as a link to that pull request; use `+<name>.<type>.md` when there is no PR to link):

| Type | Emoji heading |
|---|---|
| `feature` | 🚀 Features |
| `bugfix` | 🔧 Bugfixes |
| `doc` | Documentation |
| `misc` | Miscellaneous |

Example: `changes.d/17.feature.md` with content `Add support for comparing zarr stores.`

## CI Workflows

- `.github/workflows/tests.yml`: runs on every PR and push to `master`. A `lint` job runs ruff (check + format) and validates changelog entries (skipped on release PRs). A `base-install` job installs the runtime with no extras and no dev tools, as the built wheel (`uv sync --no-default-groups --no-editable`), on Python 3.11 and 3.14, and runs `tests/smoke_base_install.py`: the comparison commands must work and every feature that needs an extra must fail with its install hint. A `test` job runs `pytest --cov` on a Python matrix chosen by `setup-matrix`: the endpoints (3.11 + 3.14) on everyday PRs, the full 3.11–3.14 range on `release/X.Y.Z` PRs and pushes to `master`. Coverage uploads to Codecov once, from the 3.14 job. On PRs only, a `lowest-dependencies` job runs the suite on Python 3.11 with the lowest versions of the direct dependencies that `pyproject.toml` allows (`--resolution lowest-direct`, ignoring `uv.lock`; it does not always reach every lower bound, so check its "Show resolved versions" step), so a change that breaks a lower bound fails before the merge. It is not a required check. Its transitive dependencies resolve to their newest releases, unpinned, so it runs without the uv cache and never on `master`, where it could write the Actions cache other workflows restore. uv dependency caching is enabled on every other job. All workflows pin the same uv version (`version:` on `setup-uv`); bump them together, and keep `[tool.uv] required-version` and the `uv_build` range in `pyproject.toml` on the same series so local and CI uv write the same `uv.lock` format.
- `.github/workflows/dependency-drift.yml`: weekly (and on manual dispatch). Re-resolves the dependency ranges from `pyproject.toml`, ignoring `uv.lock`, and runs the suite against the newest allowed versions (Python 3.14) and a low resolution of the direct dependencies (Python 3.11, `--resolution lowest-direct`; it does not always reach every lower bound, so check the job's "Show resolved versions" step). It never gates a PR. The `lowest-dependencies` job of `tests.yml` runs the same low resolution on every PR, though it is not a required check either; this weekly run also covers the newest versions and catches what a new upstream release breaks between PRs. A scheduled run that does not succeed, including one whose tests hang, opens or updates an issue; a manual run does so only with the `report` input ticked.
- `.github/workflows/release.yml`: started by hand (`workflow_dispatch`) from `master` with a version `X.Y.Z`. Checks the version is new and that `changes.d/` has fragments, creates `release/X.Y.Z` with one commit (version bump in `pyproject.toml` via `sed`, `uv lock`, `towncrier build`), and opens the PR into `master`. Because the github-actions bot opens that PR, GitHub holds its `tests.yml` run until a maintainer clicks **Approve and run workflows** on the PR; that run tests the release commit on the full matrix and provides the required checks. Opening the PR needs the repository setting "Allow GitHub Actions to create and approve pull requests"; without it the workflow prints a link instead.
- `.github/workflows/publish.yml`: triggers when a GitHub Release is published. Checks that the tag matches the package version, builds, and uploads to PyPI with Trusted Publishing.

## Branching & Release Flow

There is no `develop` branch: `master` is the integration branch, and a release is a tag, not a branch state.

1. Branch off `master` (e.g. `feat/...`, `fix/...`, `ci/...`) and open a PR back into `master` with a changelog fragment. Fragments accumulate in `changes.d/` until the next release.
2. To release, run the **Release** workflow from the Actions tab on `master` with the version `X.Y.Z` (or `gh workflow run release.yml -f version=X.Y.Z`). It opens the `release/X.Y.Z` PR with the version bump, `uv.lock` and `CHANGES.md`, Do not create the release branch by hand. On the PR, click **Approve and run workflows** to start its tests (full 3.11–3.14 matrix), and merge once they are green.
3. Publish a GitHub Release tagged `X.Y.Z`, with no `v` prefix (`publish.yml` still accepts one). `.github/workflows/publish.yml` builds and uploads to PyPI.

Avoid pushing directly to `master`: pushes skip the towncrier check.

## Commit & Pull Request Guidelines

Use short, imperative commit subjects (e.g. `add files subcommand`, `fix relative error for time dtype`). Pull requests should state the problem, summarize the fix, list the validation command(s) you ran, include a changelog fragment in `changes.d/`, and update screenshots in `docs/` when terminal output changes. Release PRs are opened by the Release workflow from `release/X.Y.Z` branches into `master`; it handles `pyproject.toml`, `uv.lock` and `CHANGES.md`.
