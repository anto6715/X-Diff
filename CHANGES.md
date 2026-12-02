# Changelog

All notable changes to this project will be documented in this file.

This repository uses `towncrier` to collect unreleased changes under `changes.d/`.

<!-- towncrier release notes start -->

## __[xdiff-0.5.0](https://github.com/anto6715/X-Diff/tree/0.5.0) - 2026-12-02__

### 🚀 Features

[#81](https://github.com/anto6715/X-Diff/pull/81) - `xdiff plot` recognises a regular lon/lat grid stored as 2-D coordinates (as NEMO/XIOS write them, including fill values over land-only processor blocks) and draws it from 1-D axes. On the MedFS 1/24° grid the live map renders about 12 times faster, and 13 times faster with a basemap.

[#82](https://github.com/anto6715/X-Diff/pull/82) - The live `xdiff plot` server redraws much faster. On MedFS files a depth change drops from about 2.7 s to under 0.1 s: a variable stored as one compressed block is decompressed once instead of on every change, the reference/comparison maps are built only when their card is opened, images are sent as 32-bit floats, and datashader is warmed up in the background when the server starts.

[#83](https://github.com/anto6715/X-Diff/pull/83) - `xdiff plot -o` draws a new difference map: land in grey with a coastline traced from the data's sea mask (land was white before), degree axes, a horizontal colour bar, the variable's long name with the real date and depth, and a footer with min, max, RMS and the share of points that differ. The colour scale is linear, or a signed log scale when the differences span many orders of magnitude; `--scale auto|linear|log` overrides the automatic choice.

[#84](https://github.com/anto6715/X-Diff/pull/84) - Static `xdiff plot -o` images are saved at 300 dpi (was 150 for maps and 100 for line plots), so a zoomed-in image still shows each model grid cell sharply.

[#85](https://github.com/anto6715/X-Diff/pull/85) - The live `xdiff plot` server keeps the map's zoom and pan when you change time or depth, toggle smooth/blocks, turn a basemap on or off, or switch to another variable on the same grid; Reset returns to the area that holds data at the current level. Switching variable also keeps the time/depth level you were looking at (same dimension and coordinate value) instead of going back to the surface, even after passing through a 2-D variable, and sets the colour limit from that level. Once the first page has loaded, datashader is also warmed up for zoomed views and basemaps, so the first zoom and the first basemap after the server starts no longer wait about half a second.

### 🔧 Bugfixes

[#87](https://github.com/anto6715/X-Diff/pull/87) - `xdiff plot` can be started again on the same port right after Ctrl-C. Until now it was refused as "already in use" for about a minute, while the browser connections the stopped server had closed were still in TCP `TIME-WAIT`. A port another server is listening on is still refused, with the same message; on macOS, a server listening on all addresses (`0.0.0.0`) no longer blocks it, since the live server can bind `localhost` beside it. When `localhost` also resolves to IPv6 (`::1`), a server on that address is now reported at once, instead of the live server failing after the files are opened.

[#90](https://github.com/anto6715/X-Diff/pull/90) - `xdiffly[plot]` now requires holoviews 1.19.1 and datashader 0.17.0 or newer. holoviews 1.19.0 and datashader releases before 0.17 import `dask.dataframe` when they load, which needs pyarrow from dask 2025.1 on. With them and a newer dask without pyarrow, `xdiff plot` served an error page instead of the dashboard. A fresh install normally picks newer releases. The problem showed up when xdiffly was installed into an environment that already had the old ones.

[#94](https://github.com/anto6715/X-Diff/pull/94) - `xdiff files` and `xdiff dirs` now check both files in full when no `-v` is given, and compare text and non-standard calendar dates, so more file pairs fail than before. Until now only the reference file's data variables and dimension coordinates were compared, and text was skipped. These are new:
  - A variable found in only one of the two files fails as `Only in the reference file` or `Only in the comparison file`, and a dimension as `Dimension only in the reference file` or `Dimension only in the comparison file`. A variable that exists only in the comparison file used to pass unnoticed.
  - Auxiliary coordinates, such as NEMO's 2-D `nav_lon`/`nav_lat`, are compared like data variables. Two files that differed only in them used to pass.
  - A dimension without a coordinate variable gets its own row, which compares its size (`size only`).
  - Text variables, and dates in a non-standard calendar such as `noleap` or `360_day`, are compared for equality, also when named with `-v`; a failing row says how many values differ. They used to be skipped, so two files whose `noleap` time axis differed still passed.
  - A variable that holds text in one file and numbers in the other fails as a data type mismatch. It used to pass when the text was in the reference file.

  Attributes are still not compared. `xdiff plot` is unchanged.

[#96](https://github.com/anto6715/X-Diff/pull/96) - A variable named with `-v` that a file does not have now fails instead of being dropped, so more runs fail than before. Until now `-v sst -v typo` passed on `sst` alone, and so did a name found only in the comparison file. These are new:
  - A `-v` name missing from a file fails as `Not in the reference file`, `Not in the comparison file` or `Not in either file`. A name missing from the comparison file already failed, but with xarray's error text.
  - A `-v` name that is a dimension without a coordinate variable is compared by size, as without `-v`. It used to be dropped. With `--last-time-step`, a time dimension named this way fails, as a time coordinate does.
  - In `xdiff dirs`, `-v` applies to every file pair, so a variable missing from a pair fails that pair. To check variables kept in different files (`grid_T`, `grid_U`), run once per `--filter`.
  - `xdiff plot -o` lists each `-v` name it cannot plot as `skipped`: one missing from a file, a dimension without values, or a text or non-standard calendar variable. A name missing from the reference file, and text, used to be left out without a word.

[#97](https://github.com/anto6715/X-Diff/pull/97) - Boolean variables are compared again. Two identical ones used to fail with numpy's "boolean subtract is not supported", so the run exited 1. They are now compared for equality, like text: a row says `equality only` or how many values differ. `xdiff plot` draws them as a -1/0/1 map of the flags that differ.

  A `--bbox` crop on a curvilinear grid (for example NEMO `nav_lon`/`nav_lat`) now keeps every variable's data type, so some file pairs fail that used to pass:
  - Integers, booleans and text are no longer turned into floats or object arrays. They are compared over the smallest index rectangle that holds the box; only floating-point fields are masked outside the box.
  - An integer or boolean field against a float field of the same values now fails as a data type mismatch. It used to pass.
  - Variables that are not on the grid, such as time bounds, are no longer broadcast onto it. This lowers memory use.

[#98](https://github.com/anto6715/X-Diff/pull/98) - `xdiff dirs` now fails on a file found only in the comparison directory, so more runs fail than before. Such a file used to be ignored, and two directories that differed only by it passed.
  - It fails as `Only in the comparison directory`, labelled `ONLY IN COMPARISON`, when the pairing described under #101 leaves it without a counterpart.
  - A file found only in the reference directory, which already failed, now reads `Only in the reference directory` and is labelled `ONLY IN REFERENCE` instead of `NO MATCH`.
  - An empty reference directory now reports each comparison file as `ONLY IN COMPARISON` with status `FAILED`, instead of `NO COMPARISONS`. The exit code is 1 either way.
  - If the extra files are expected, narrow the run with `--filter`.

[#99](https://github.com/anto6715/X-Diff/pull/99) - The relative error in the report is now relative to the reference: the largest `|reference - comparison| / |reference|` among the points that differ. It used to divide by the comparison file, so the reported numbers change.
  - A difference where the reference is `0` shows `inf`. Such points used to be left out.
  - Dates have no relative error: they show `nan` when they differ and `0` when identical. They used to get a number with no meaning.
  - Two identical fields holding only zeros and missing values (such as land) now pass. They used to get `nan` and fail.
  - Durations (timedelta64 variables) that differ now show their minimum and maximum difference (in nanoseconds, as for dates) and the ratio to the reference duration. They used to fail with a numpy error message in place of numbers.
  - Python code calling `xdiff.compare.compute_relative_error` must pass the reference field as its second argument.

  Pass/fail is otherwise unchanged. Computing the relative error no longer copies whole fields, so comparing large files takes less memory.

[#101](https://github.com/anto6715/X-Diff/pull/101) - `xdiff dirs` now pairs each file with at most one file in the other directory, so a recursive `--filter` such as `"**/*.nc"` no longer compares a file with every file of the same name. A reference `sub/x.nc` that the comparison directory lacks used to be paired with the comparison `x.nc`, which already had its own pair, and the run could pass (#47).
  - Files pair in three steps: by relative path, then by file name, then by `--common-pattern`. Each step looks only at the files that no earlier step paired or reported, and pairs files sharing a name or match when there is exactly one on each side.
  - When there are more on either side, none of those files is paired: each fails as `AMBIGUOUS`, naming the files on the other side. Narrow the run with `--filter` or make `--common-pattern` more specific (for example `"\d{8}_grid_[TU]"` instead of `"\d{8}"` when each date has a `grid_T` and a `grid_U` file).
  - `--common-pattern` no longer adds pairs for files that already pair by relative path or file name: with `"\d{8}"`, a `grid_T` file is no longer also compared with the `grid_U` file of the same date.
  - With the default `--filter "*.nc"`, which does not look into subdirectories, and no `--common-pattern`, pairing is unchanged.

[#106](https://github.com/anto6715/X-Diff/pull/106) - The report now prints file paths, variable names and failure messages exactly as written. Rich used to read parts of them as formatting codes:
  - A `[/...]` in a path or message, such as a directory `run[` with a subdirectory `b]`, stopped the report with a traceback at the first table showing it: that table, the ones after it, the list of failed comparisons and the summary were not printed. In a terminal, the progress line stopped the run at the first such file.
  - Bracketed text such as `[s]` or `[degC]` was dropped: a data type mismatch between `timedelta64[s]` and `timedelta64[ns]` printed as `timedelta64` twice, and a variable `temp[degC]` as `temp`.
  - A code such as `:x:` in a name was turned into an emoji.

### Miscellaneous

[#74](https://github.com/anto6715/X-Diff/pull/74) - The Release workflow no longer starts a separate test run on the release commit: those results did not count as the release pull request's checks. Instead, a maintainer clicks **Approve and run workflows** on the release pull request, which runs the full test matrix and provides its checks.

[#90](https://github.com/anto6715/X-Diff/pull/90) - Two tests of the live map's zoom failed with HoloViews 1.19, the oldest release the `plot` extra allows, because their pan/zoom helper expected a HoloViews callback to be a coroutine, as it is from 1.20. Only the tests were affected. The `dev` group now requires ruff 0.14.9, the first release whose rules pass on the code.

[#93](https://github.com/anto6715/X-Diff/pull/93) - `.gitignore` now also ignores the per-process coverage data files (`.coverage.*`) that a `pytest --cov` run leaves in the repository root.

[#108](https://github.com/anto6715/X-Diff/pull/108) - The new relative error (#99) marked date variables in the standard or proleptic Gregorian calendar as failed on numpy 1.x, even in identical files, and duration variables too from numpy 1.25. This is fixed before reaching a release, and the comparison no longer uses a form that numpy 2.5 deprecates. A report test also failed with the oldest supported xarray, which reads durations back in nanoseconds whatever unit was written; only the test was affected.

## __[xdiff-0.4.2](https://github.com/anto6715/X-Diff/tree/0.4.2) - 2026-11-12__

### 🔧 Bugfixes

[#58](https://github.com/anto6715/X-Diff/pull/58) - A run that ends with failures no longer prints a spurious `Error: 1` after the summary; the exit code is still 1.

[#59](https://github.com/anto6715/X-Diff/pull/59) - `--last-time-step` now works without `-v`: the time coordinate is left out of the default variable selection instead of failing the run. Requesting it explicitly (`-v time`) still reports that it cannot be compared on a single step.

[#60](https://github.com/anto6715/X-Diff/pull/60) - A run that compared nothing (for example two empty directories) now shows `NO COMPARISONS` in the summary instead of `PASSED`. It already exited with code 1; the summary and the exit code now agree.

[#64](https://github.com/anto6715/X-Diff/pull/64) - Starting the live `xdiff plot` server without the `plot` extra now prints the install hint instead of a traceback.

[#70](https://github.com/anto6715/X-Diff/pull/70) - The `plot` extra now requires panel 1.9 or newer, holoviews 1.19 or newer and bokeh 3.8 or newer. The older versions it used to allow could not start the live `xdiff plot` server.

[#72](https://github.com/anto6715/X-Diff/pull/72) - `numpy` is now a declared dependency (`numpy>=1.23.2,<3.0.0`). xdiff imports it directly but used to receive it only through xarray and pandas, so no minimum version was stated or tested.

### Documentation

[#61](https://github.com/anto6715/X-Diff/pull/61) - The README now explains how to read the result: a pass means the two sides are identical, what is and is not compared by default, and the exit codes (`0`, `1`, `2`). It no longer refers to the retired `develop` branch. The custom-comparator guide states the real pass rule, `AGENTS.md` no longer lists a model that does not exist, and the contributor docs agree that changelog fragments are named after the pull request number.

### Miscellaneous

[#61](https://github.com/anto6715/X-Diff/pull/61) - Remove the stale `requirements.txt`. It was generated from an old lock file, listed packages that are no longer base dependencies, and nothing used it; `uv.lock` and `pyproject.toml` are the source of truth.

[#62](https://github.com/anto6715/X-Diff/pull/62) - Remove unused public names. The CLI behaves the same; code that imports `xdiff` as a library is affected only if it used one of these: the settings `xdiff.conf.DEFAULT_MAXDEPTH`, `DTYPE_NOT_CHECKED`, `TIME_DTYPE` and `LOGGING_CONFIG`; the module `xdiff.utils.module_loading`; `xdiff.utils.regex.find_file_matches`; `Comparison.set_exception`; the constants `xdiff.model.compare_result.PASSED` / `FAILED`; and the `get_version` keyword of `xdiff.core.execute`. `configure_logging` now takes only the logging settings, which must be a `logging.config.dictConfig` dictionary, and xdiff's default logging setup can no longer be switched off or replaced through `LOGGING_CONFIG`. Callers of the legacy `xdiff.compare.compare` that relied on `find_file_matches` now build its `{reference_path: [comparison_paths]}` argument themselves.

[#63](https://github.com/anto6715/X-Diff/pull/63) - Internal cleanup: helpers that were duplicated between the report formatter and the progress reporter, in the plotting code, and in the CLI option declarations now exist once. Output and `--help` text are unchanged for the built-in netCDF comparison. One rule is now applied consistently in the report and the live progress line: a failed result shows its failure reason (`description`) even if it also carries a `note`. `xdiff plot` no longer leaves the reference file open when the comparison file cannot be opened.

[#64](https://github.com/anto6715/X-Diff/pull/64) - CI now also tests a base install with no extras, installed as the built wheel on Python 3.11 and 3.14: the comparison commands must work, and features that need the `dask` or `plot` extra must fail with an install hint.

[#65](https://github.com/anto6715/X-Diff/pull/65) - Add a weekly CI run that re-resolves the dependency ranges instead of using `uv.lock`, testing against the newest allowed versions and against a low resolution of the direct dependencies. A scheduled run that does not succeed opens an issue.

[#71](https://github.com/anto6715/X-Diff/pull/71) - Releases are now prepared by a manually started **Release** workflow: given a version, it creates the `release/X.Y.Z` branch with the version bump, `uv.lock` and `CHANGES.md`, runs the full test matrix on that commit, and opens the pull request. It replaces the previous workflow, which needed a hand-made release branch with an empty commit and never tested the release commit before the merge.

## __[xdiff-0.4.1](https://github.com/anto6715/X-Diff/tree/0.4.1) - 2026-10-28__

### 🔧 Bugfixes

[#31](https://github.com/anto6715/X-Diff/pull/31) - Add an `all` extra (`xdiffly[all]`) that installs both the `dask` and `plot` backends. uv installs exactly what one command asks for, so installing `xdiffly[plot]` after `xdiffly[dask]` (or vice versa) used to drop the first backend; the install docs now say to request every extra at once.

### Miscellaneous

[#30](https://github.com/anto6715/X-Diff/pull/30) - Retire the `develop` branch: feature and fix PRs now target `master` directly. Everyday PRs are tested on Python 3.11 and 3.14; `release/X.Y.Z` PRs and pushes to `master` run the full 3.11–3.14 matrix.

[#32](https://github.com/anto6715/X-Diff/pull/32) - The release workflow now regenerates `uv.lock` after bumping the version, so the lock file no longer keeps the previous release's version.

[#33](https://github.com/anto6715/X-Diff/pull/33) - CI and the release/publish workflows now use uv 0.12.24 (was 0.11.29), the build backend is `uv_build` 0.12, and `pyproject.toml` requires uv >=0.12.22 locally, so local and CI uv write the same `uv.lock` format.

## __[xdiff-0.4.0](https://github.com/anto6715/X-Diff/tree/0.4.0) - 2026-07-17__

### 🚀 Features

[#20](https://github.com/anto6715/X-Diff/pull/20) - Add support for Python 3.14. (The supported range was later narrowed to 3.11–3.14 in this same release — see the Miscellaneous note for [#27].)

[#23](https://github.com/anto6715/X-Diff/pull/23) - `-v/--variables` now accepts `REF=CMP` to compare differently-named variables (e.g. `-v thetao=votemper -v lon=longitude`), on both the `dirs` and `files` commands. Plain `-v NAME` still compares the same name on both sides. Mapped pairs are labelled `ref -> cmp` in the report.

[#24](https://github.com/anto6715/X-Diff/pull/24) - Add `--bbox LON_MIN LON_MAX LAT_MIN LAT_MAX` (on both `dirs` and `files`) to crop both inputs to a longitude/latitude window before comparing, for same-grid inputs of different extent. Both 1-D rectilinear (`.sel`) and 2-D curvilinear (NEMO-style `nav_lon`/`nav_lat`, `.where`) coordinates are supported; coordinates are located via CF `standard_name`/`units` then common names. A box that locates no coordinates or selects no data fails with a clear error rather than silently comparing nothing.

[#26](https://github.com/anto6715/X-Diff/pull/26) - Add `xdiff plot REF CMP -v VAR -o out.png` to render the difference between two netCDF fields to a static PNG/PDF/SVG — one full-size, smoothly shaded map per variable on plain lon/lat axes (latitude-corrected aspect, cropped to the data domain, land drawn from the data's NaN mask), diverging colormap centered at 0 with a robust color limit.

[#27](https://github.com/anto6715/X-Diff/pull/27) - Add the live interactive mode to `xdiff plot`: run it without `-o` to serve the plots on a local Panel/Bokeh server (`--port`, `--no-open`). A sidebar drives a one-variable-at-a-time view — browse every variable in the file, step through time/depth levels, adjust the colour limit and colormap live (zoom preserved), toggle smooth/blocks rendering, and optionally overlay a web-map basemap (Carto/OSM/Esri, online only). The difference is datashaded so it re-aggregates server-side as you zoom (scroll to zoom) and scales to large grids; a min/max readout shows the true magnitude and hover reads off values. Maps are plain lon/lat with land drawn from the data's NaN mask (no cartopy/geoviews). The reference and comparison maps sit in a collapsed card at the bottom.

### 🔧 Bugfixes

[#21](https://github.com/anto6715/X-Diff/pull/21) - Fix silent integer underflow when comparing integer-typed netCDF variables. Subtracting two unsigned/narrow integer fields wrapped around (e.g. `uint8` `10 - 12` became `254`), corrupting the reported min/max difference and relative error. Integer operands are now promoted to float before the difference is computed.

[#22](https://github.com/anto6715/X-Diff/pull/22) - Two variables that are entirely NaN in the same positions are now reported as identical (a passing check with an explanatory note) instead of raising an error. When all differences are NaN but the NaN masks differ, the check still fails, reporting that the valid regions do not overlap. Two empty (zero-size) variables are likewise treated as identical rather than being mislabelled as all-NaN.

[#27](https://github.com/anto6715/X-Diff/pull/27) - Fix the `plot` extra failing to install: `uv`'s universal resolution over the supported Python range backed `datashader`'s transitive `numba` down to 0.53.1 (an sdist that hard-fails to build on any Python ≥3.10), so `uv sync` broke. Pin `numba>=0.60.0,<1.0.0` so the extra resolves to wheels that build on 3.10–3.14. Also derive `validate_runtime`'s rejection message from the supported-version constants instead of a hard-coded string, so `xdiff` no longer misreports its own supported range.

### Miscellaneous

[#19](https://github.com/anto6715/X-Diff/pull/19) - Make the release-changelog workflow idempotent: skip the changelog build when no towncrier fragments remain, so re-triggered runs on a release branch no longer fail after the release commit has already been applied.

[#20](https://github.com/anto6715/X-Diff/pull/20) - Make Dask an optional dependency. The base install is now serial-only and lighter; install the `dask` extra (`uv tool install "xdiffly[dask]"`, or `uv sync --extra dask` from a source checkout) to enable parallel execution. Supplying a Dask backend option without the extra raises a clear, actionable error. Also add ruff lint/format checks to CI and split it into dedicated `lint` and `test` jobs.

[#27](https://github.com/anto6715/X-Diff/pull/27) - Drop Python 3.10 (now 3.11–3.14) and pin the local interpreter to the exact patch `3.14.6`. CPython 3.14.0 has a numpy crash (a `bool |= float32-array == scalar` compare segfaults — exactly the idiom xarray uses to decode fill values), fixed in later 3.14 patches; a bare `3.14` pin floated to the broken 3.14.0. Fetching 3.14.6 needs uv ≥ 0.11, so the CI `setup-uv` pin is bumped too. Dropping 3.10 also lets the `xarray` cap move off the stale `<2025` (3.10 was xarray's blocker — its last 3.10 release is 2025.6.1), so `xarray` now resolves to the current 2026.x line. The other stale calendar/major caps are lifted alongside it — `pandas` (`<3` → `<4`, now 3.0.3) and the `dask`/`distributed` extra pins (`<2025` → `<2027`, now 2026.x).

## __[xdiff-0.3.1](https://github.com/anto6715/X-Diff/tree/0.3.1) - 2026-06-22__

### 🔧 Bugfixes

[#18](https://github.com/anto6715/X-Diff/pull/18) - Comparing netCDF variables no longer fails when dimensions share the same shape but have different names; the name difference is logged at debug instead. Only a true shape (size) mismatch now raises.

## __[xdiff-0.3.0](https://github.com/anto6715/X-Diff/tree/0.3.0) - 2026-06-20__

### 🚀 Features

[#15.dask-files](https://github.com/anto6715/X-Diff/pull/15.dask-files) - Added explicit Dask-backed file-level execution, optional Dask packaging extras, and lazy netCDF imports so CLI startup stays lightweight until an actual comparison begins.

[#15](https://github.com/anto6715/X-Diff/pull/15) - When `xdiff` creates a local Dask cluster via `--dask-workers`, it now prints both the scheduler URL and the browser dashboard link automatically so users can inspect the local cluster without passing an external scheduler.

[#16](https://github.com/anto6715/X-Diff/pull/16) - Added live CLI progress reporting with discovered file counts, scheduled comparison totals, and Rich-based progress updates during long comparison runs.
  Improved the final CLI report with a run summary, an explicit failed-comparisons table, and clearer per-comparison status labels.
  Added per-comparison live result lines during progress reporting so each completed file pair immediately prints a compact PASSED or FAILED outcome before the final summary.

 - Removed the `-m/--execution-mode` option. Dask parallel execution is now enabled implicitly by passing a backend option — `--dask-workers` for a local cluster, or `--dask-scheduler`/`--dask-scheduler-file` for an external one; with no backend option, comparisons run serially. **Breaking change:** `--execution-mode` no longer exists. CLI help text is also target-neutral now ("datasets" instead of "netCDF files") to reflect the tool's general-purpose direction.

### 🔧 Bugfixes

[#15](https://github.com/anto6715/X-Diff/pull/15) - Hardened netCDF comparisons so mismatched dimensions, coordinates, and empty comparison results fail explicitly, fixed `--last-time-step` handling for non-leading time axes, and returned a non-zero CLI status when comparisons fail.

 - Allow netCDF variable comparisons to continue when coordinate metadata differs, comparing values positionally when dimensions and shapes match.

 - Restricted supported Python versions to 3.10 through 3.13, pinned the default local interpreter to Python 3.13, and updated the uv installation examples to avoid creating Python 3.14 environments.

### Miscellaneous

[#14](https://github.com/anto6715/X-Diff/pull/14) - - Rename ncpare to xdiff
  - Adoption of Cclick subcommands
  - Direct support to file comparison
  - Architecture refactoring
  - Added Towncrier-based changelog management, seeded the historical changelog, enforced changelog-entry checks in pull-request CI, and automated release-branch changelog generation for PRs into `master`.

[#15](https://github.com/anto6715/X-Diff/pull/15) - Made `dask`, `distributed`, and `bokeh` regular runtime dependencies so local Dask execution and dashboard support are installed by default.

 - Migrate project configuration, CI, and documentation from Poetry to uv.

 - Published on PyPI under the general-purpose name `xdiffly` (install with `pip install xdiffly` / `uv tool install xdiffly`). The CLI command and import package remain `xdiff`.

## 0.2.5 (2025-12-11)

### 🔧 Bugfixes

- Improved comparison handling so non-comparable variable types are skipped more safely.

## 0.2.2 (2024-08-06)

### Documentation

- Removed the README table of contents and updated image links to point to the GitHub-hosted assets.

## 0.2.1 (2024-08-06)

### 🚀 Features

- Reworked comparison result rendering around the `Comparison` model and the Rich-based terminal table output.

### 🔧 Bugfixes

- Improved variable selection, relative-error handling, and the internal comparison flow performance.

## 0.2.0 (2024-07-30)

### 🚀 Features

- Switched core path handling to `pathlib`.

## 0.1.3 (2024-07-30)

### 🚀 Features

- Introduced the compare result model used by the dataset comparison flow.

## 0.1.2 (2024-07-30)

### Miscellaneous

- Published the 0.1.2 package version update.

## 0.1.1 (2024-07-30)

### 🚀 Features

- Published the first working package release.

## 0.1.0 (2024-07-22)

### 🚀 Features

- Created the initial project skeleton.
