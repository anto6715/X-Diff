# X-Diff

`xdiff` is the CLI for **X-Diff**, a general diff tool name where `X` can stand for different comparison targets.
Today, X-Diff supports detailed comparison of netCDF files and helps users identify differences between datasets stored
in netCDF format.

![Python](https://img.shields.io/badge/Python-3.11--3.14-blue.svg)
[![Tests](https://github.com/anto6715/X-Diff/actions/workflows/tests.yml/badge.svg?branch=master)](https://github.com/anto6715/X-Diff/actions/workflows/tests.yml)
[![Coverage](https://codecov.io/gh/anto6715/X-Diff/graph/badge.svg?branch=master)](https://codecov.io/gh/anto6715/X-Diff)

![Output](https://github.com/anto6715/X-Diff/raw/master/docs/output.png)

## Installation

### Install uv

Follow the official installer:

```shell
curl -LsSf https://astral.sh/uv/install.sh | sh
```

### Install in a local virtual environment (recommended for development)

`xdiff` currently supports Python 3.11 through 3.14. Create the project-local environment and install dependencies from `uv.lock` with:

```shell
uv sync --python 3.14
```

Run the CLI through uv:

```shell
uv run xdiff --help
```

### Install globally with uv tool

The package is published on PyPI as `xdiffly`; it installs the `xdiff` command.

```shell
uv tool install --python 3.14 xdiffly
```

`uv tool install` installs `xdiffly` in uv's global tool environment (similar to `pipx`), not inside this repository's `.venv`. After installation, run it as `xdiff`.

The base install runs serially and is intentionally lightweight. Optional extras add the heavier backends:

| Extra | Adds |
|---|---|
| `dask` | Dask-backed parallel execution (`-w`, `--dask-scheduler`, `--dask-scheduler-file`) |
| `plot` | The `plot` subcommand (matplotlib for static images; holoviews/panel/bokeh/datashader for the live server) |
| `all` | Both of the above |

To install everything:

```shell
uv tool install --python 3.14 "xdiffly[all]"
```

Or pick one, e.g. `"xdiffly[dask]"` or `"xdiffly[plot]"`.

> **Ask for every extra in one command.** Each `uv tool install` replaces the tool's environment, so installing `"xdiffly[plot]"` after `"xdiffly[dask]"` removes Dask. Use `"xdiffly[all]"` or `"xdiffly[dask,plot]"` instead. (`pip install` adds to what is already installed, so it does not have this problem.)

## Usage

From a source checkout, prefix commands with `uv run`. If you installed with `uv tool install`, use `xdiff` directly.

```shell
uv run xdiff [OPTIONS] COMMAND [ARGS]...

  Explore differences between datasets.

Options:
  --version   Show the version and exit.
  -h, --help  Show this message and exit.

Commands:
  dirs   Compare two directories of datasets.
  files  Compare two dataset files directly, even if their filenames differ.
  plot   Plot where two netCDF files differ (static image or live server).

```

### Reading the result

Each variable compared by value gets one row with the minimum and maximum difference (reference minus comparison), the maximum relative error, and whether the two missing-value masks are equal. The relative error is relative to the reference: the largest `|reference - comparison| / |reference|` among the points that differ. A difference where the reference is `0` shows `inf`, and dates have no relative error: they show `nan` when they differ. A variable **passes only when it is identical on both sides**: same shape and data type, both differences and the relative error `0`, and equal masks. There is no tolerance, so a difference of `1e-12` is reported as a failure. A file pair passes when at least one variable was compared and all of them passed; a file with no counterpart, a file that cannot be read, and a pair with no comparable variables are failures. In `xdiff dirs`, a file found in only one directory fails as `Only in the reference directory` or `Only in the comparison directory`, and a file that cannot be paired one to one, because its name or `--common-pattern` match is shared by several files, fails as `AMBIGUOUS` (see [Filter files](#filter-files)).

By default both files are checked in full, each name against the same name in the other file. Every data variable and every coordinate, including auxiliary ones such as 2-D `nav_lon`/`nav_lat`, is compared by value. Text, booleans, and dates in a non-standard calendar such as `noleap` or `360_day`, have no numeric difference: they are compared for equality, and the report says `equality only` or how many values differ. A dimension with no coordinate variable is compared by size (`size only`). A variable found in only one of the files fails as `Only in the reference file` or `Only in the comparison file`, and a dimension as `Dimension only in the reference file` or `Dimension only in the comparison file`. With `-v`, only the named variables are compared, text included. A name that a file does not have fails as `Not in the reference file`, `Not in the comparison file` or `Not in either file`, so a typo cannot pass unnoticed, and a dimension with no coordinate variable is compared by size, as without `-v`. With `--last-time-step`, a time axis named with `-v` (a time coordinate, or a time dimension with no coordinate variable) fails, because only the last step is compared. In `xdiff dirs`, `-v` applies to every file pair, so a named variable must be in each pair: to check variables kept in different files (`grid_T`, `grid_U`), run once per `--filter`. Not compared: attributes. Two inputs that differ only in attributes still pass.

Exit codes, so `xdiff` can be used directly in scripts and CI jobs:

| Code | Meaning |
|---|---|
| `0` | Every compared pair passed. |
| `1` | A pair failed, nothing was compared (for example no file matched the filter), or the run stopped on an error. |
| `2` | Invalid command-line usage (unknown option, missing path, conflicting options). |

### Select Variables

It is possible to choose which parameter to compare:

```shell
uv run xdiff dirs folder1 folder2 -v votemper -v vosaline
```

![Variables](https://github.com/anto6715/X-Diff/raw/master/docs/variables.png)

To compare variables that are named differently between the two inputs, use `REF=CMP`:

```shell
uv run xdiff files reference.nc comparison.nc -v thetao=votemper -v lon=longitude
```

### Restrict to a lon/lat box

When two inputs share the same grid but cover different extents (e.g. a global file vs a regional subset), crop both to a common `--bbox LON_MIN LON_MAX LAT_MIN LAT_MAX` before comparing. Both 1-D (rectilinear) and 2-D (curvilinear, e.g. NEMO `nav_lon`/`nav_lat`) coordinates are supported. A curvilinear grid is cut to the smallest index rectangle that holds the box; floating-point fields are masked outside the box, while integer, boolean and text variables keep their type and are compared over the whole rectangle:

```shell
uv run xdiff files global.nc regional.nc -v thetao --bbox -6 36 30 46
```

Inputs on *different* grids or resolutions need regridding first — that is out of scope for `--bbox`.

### Plot where two files differ

`xdiff plot` turns the comparison from *numbers* into a *picture* of **where** two files differ. The difference is the focus — drawn on a diverging colormap centered at 0, so red/blue shows the sign of the disagreement. It reuses the comparison options — `-v` (including `REF=CMP`), `--bbox`, and `--last-time-step` — so you plot exactly what you would compare. Requires the [`plot` extra](#install-globally-with-uv-tool).

Both modes draw a plain lon/lat map (no map projection): land is wherever neither file has data, so it always matches the model grid and needs no coastline download. There are two modes, selected by the presence of `-o`:

**Static image** — render the **difference** map (one full-size figure per variable) to a file and exit, for reports and scripting. Each map shows the grid cells as they are, land in grey with a coastline traced from the sea mask, degree axes with a latitude-corrected aspect, a horizontal colour bar, the variable's long name with the date and depth shown, and a footer with min, max, RMS and the share of sea points that differ. The extension picks the format (`.png`, `.pdf`, `.svg`); with multiple variables the label is inserted into the filename (`diff.png` → `diff_thetao.png`, …). A `-v` name that cannot be plotted is listed on stderr as `skipped NAME: reason`: one missing from a file, text or dates in a non-standard calendar (no difference to plot), or a dimension with no coordinate variable.

The colour scale is chosen per variable. When differences are spread over a narrow range, a linear scale is used, with its limit taken from the points that actually differ. When they span many orders of magnitude (typical when only a few points differ, by anything from 1e-6 to several units), a linear scale would draw almost all of them as zero, so a **signed log scale** is used instead. Force either with `--scale linear` or `--scale log`:

```shell
uv run xdiff plot reference.nc comparison.nc -v thetao -o diff.png
uv run xdiff plot reference.nc comparison.nc -v thetao -o diff.png --scale log
```

**Live interactive server** — omit `-o` to start a local server, open the browser, and block until Ctrl-C. A sidebar drives everything: pick any **variable** in the file, step through **time/depth** levels, adjust the **colour limit** and **colormap** live, toggle **smooth ↔ blocks** rendering, and optionally overlay a web-map **basemap** (Carto, OSM, Esri, …; needs internet). The difference map keeps your zoom and pan when you change time/depth, the colours, the rendering or the basemap, and when you switch to another variable on the same grid; its Reset button returns to the whole area that holds data at the current level. Switching variable also keeps the time/depth level you were looking at, when the new variable has it. The difference is shown large and **datashaded**, so it **re-aggregates server-side as you zoom** (scroll to zoom) and scales to large grids; the min/max readout shows the true magnitude and hovering reads off values. The reference and comparison maps sit in a collapsed card at the bottom. Nothing is written to disk; when `xdiff` exits, the server stops.

```shell
uv run xdiff plot reference.nc comparison.nc -v thetao
```

The server binds `localhost` only. On a remote/HPC login node, forward the port over SSH and open the URL locally:

```shell
# on your laptop
ssh -L 5006:localhost:5006 user@login-node
# then, in that session
xdiff plot reference.nc comparison.nc -v thetao --no-open
# finally, open http://localhost:5006 in your local browser
```

Use `--port N` if `5006` is taken (a busy port fails immediately with a clear message — it is never silently moved, which would break the tunnel). `--no-open` skips launching a browser and just prints the URL, for headless sessions.

### Filter files

By default **xdiff** compares the `*.nc` files directly inside **folder1** and **folder2**. Use `-f` to select a subset,
or a pattern with a directory part to look into subdirectories (`**/` also includes the top folder):

```shell
uv run xdiff dirs folder1 folder2 -f "*_grid_T.nc"
uv run xdiff dirs folder1 folder2 -f "**/*.nc"
```

Each file in **folder1** is paired with at most one file in **folder2**, in three steps: by relative path, then by
file name, so that the same file in a different subdirectory is still found, then by `--common-pattern` (see below).
Each step looks only at the files that no earlier step paired or reported. Files sharing a name or a pattern match
pair when there is exactly one on each side; when there are more on either side, none of them is paired: each fails as
`AMBIGUOUS`, naming the files on the other side, and a narrower `-f` or a more specific `--common-pattern` resolves
it. A file left without a counterpart fails the run as `Only in the reference directory` or
`Only in the comparison directory`.

### Compare files with different filenames

It is possible to compare two files with different filenames directly:

```shell
uv run xdiff files a/my-simu_19820101_grid_T.nc b/another-exp_19820101_grid_T.nc
```

For directory comparisons, files with different names can still be matched if they share a common substring.
For example, given:

- `a/my-simu_19820101_grid_T.nc`
- `b/another-exp_19820101_grid_T.nc`

Pass the common part as a regex pattern:

```shell
uv run xdiff dirs folder1 folder2 --common-pattern "\d{8}"
```

The pattern is matched against both filenames using `re.findall`. Two files are considered a pair when the
pattern produces the same match in both names — in this case the shared date `19820101`. It applies only to files with
no counterpart at the same relative path or with the same name, and it must single out one file per folder: if each
date has a `grid_T` and a `grid_U` file, `\d{8}` matches two files on each side and all four fail as `AMBIGUOUS`;
use `"\d{8}_grid_[TU]"` instead.

The pattern is checked before any file is read: one that is not a valid regular expression, or that matches the empty
string (such as `\d*`; use `\d+`), stops the run with a usage error (exit code `2`), even when every file would pair by
path or name. A pattern that finds an empty string only inside a name, such as `\b`, stops the run with an error
(exit code `1`) when a file reaches the pattern step.

### Dask file-level execution

`xdiff` defaults to serial execution. Dask-backed file-level execution is opt-in and requires the optional `dask` extra (`uv tool install "xdiffly[dask]"`, or `uv sync --extra dask` from a source checkout). See [docs/dask.md](docs/dask.md) for local-cluster and external-scheduler examples.

## Testing

GitHub Actions runs the test suite on every pull request and on pushes to `master`. Coverage is uploaded from CI to Codecov, which powers the README coverage badge.

To run the same checks locally, install the project and dev dependencies with a single command:

```shell
uv sync --group dev
```

Then run the suite:

```shell
uv run pytest --cov --cov-report=term-missing --cov-report=xml
```

## Changelog

This repository uses `towncrier` for release notes. Every pull request except release PRs must include a changelog entry under `changes.d/` (CI checks it), for example:

```text
changes.d/123.bugfix.md
changes.d/124.doc.md
changes.d/+internal-cleanup.misc.md
```

Use the pull request number as the filename prefix when you want Towncrier to render a linked PR reference. With the current configuration, `changes.d/123.bugfix.md` will render as `[#123]` in `CHANGES.md`. Use `+` instead of a number when there is no associated PR to link.

Create a changelog entry with the Towncrier CLI:

```shell
uv run towncrier create 123.bugfix.md --content "Improved CLI filtering so directory comparisons skip unrelated files more reliably."
```

Create an orphan entry when there is no associated PR:

```shell
uv run towncrier create +internal-cleanup.misc.md --content "Cleaned up internal comparison helpers and simplified related tests."
```

If you omit `--content`, `towncrier create` will open your editor so you can write the entry interactively.

Validate or preview changelog entries locally with:

```shell
uv run towncrier build --draft --version X.Y.Z
```

To mirror the CI-style branch check after committing or staging your changelog entry:

```shell
git fetch origin master:refs/remotes/origin/master
uv run towncrier check --compare-with origin/master --staged
```

In normal feature work, contributors create entries with `towncrier create` and optionally preview them with `towncrier build --draft`. The final `towncrier build --yes` is done by the release workflow.

### Releasing

There is no `develop` branch: feature and fix branches are cut from `master` and merged back into it. To release what is on `master`:

1. In the repository's **Actions** tab, run the **Release** workflow ([`.github/workflows/release.yml`](.github/workflows/release.yml)) from `master` with the version, written as `X.Y.Z`.
2. The workflow creates `release/X.Y.Z` with one commit (the version in `pyproject.toml`, the regenerated `uv.lock`, and `CHANGES.md` built from `changes.d/`), and opens a pull request into `master`.
3. GitHub holds the tests of a pull request opened by the workflow until a maintainer approves them: on the pull request, click **Approve and run workflows**. They run the full Python matrix on the release commit. Merge the pull request once its checks are green.
4. Publish a GitHub Release tagged `X.Y.Z` (no `v` prefix). That uploads the package to PyPI.

## Author

- Antonio Mariani (antonio.mariani@cmcc.it)

## Contributing

Contributions are welcome! Please open an issue or submit a pull request for any improvements or bug fixes.

## Contact

For any questions or suggestions, please open an issue on the project's GitHub repository.
