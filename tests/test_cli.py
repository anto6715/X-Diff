import importlib
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from click.testing import CliRunner

from xdiff.conf import settings
from xdiff.management.cli import cli
from xdiff.model import CompareMode
from xdiff.model.report import ComparisonReport

cli_module = importlib.import_module("xdiff.management.cli")


def test_root_help_lists_subcommands():
    runner = CliRunner()

    result = runner.invoke(cli, ["--help"])

    assert result.exit_code == 0
    assert "dirs" in result.output
    assert "files" in result.output


def test_root_command_without_subcommand_shows_help():
    runner = CliRunner()

    result = runner.invoke(cli, [])

    assert result.exit_code == 0
    assert "Commands:" in result.output


def test_dirs_command_builds_directory_request(monkeypatch):
    runner = CliRunner()
    report = object()
    captured = {}

    def fake_execute(**kwargs):
        captured["kwargs"] = kwargs
        return report

    monkeypatch.setattr(cli_module.formatter, "print_report", lambda value: captured.setdefault("rendered", value))
    monkeypatch.setattr(cli_module.core, "execute", fake_execute)

    with runner.isolated_filesystem():
        ref_dir = Path("ref")
        cmp_dir = Path("cmp")
        ref_dir.mkdir()
        cmp_dir.mkdir()

        result = runner.invoke(
            cli,
            [
                "dirs",
                str(ref_dir),
                str(cmp_dir),
                "--filter",
                "*_grid_T.nc",
                "--common-pattern",
                r"\d{8}_grid_T\.nc",
                "-v",
                "votemper",
                "-v",
                "vosaline",
                "--last-time-step",
            ],
        )

    assert result.exit_code == 0
    assert captured["rendered"] is report
    assert captured["kwargs"]["reference_path"] == Path("ref")
    assert captured["kwargs"]["comparison_path"] == Path("cmp")
    assert captured["kwargs"]["input_mode"] is CompareMode.DIRECTORIES
    assert captured["kwargs"]["filter_name"] == "*_grid_T.nc"
    assert captured["kwargs"]["common_pattern"] == r"\d{8}_grid_T\.nc"
    assert captured["kwargs"]["variables"] == ("votemper", "vosaline")
    assert captured["kwargs"]["last_time_step"] is True
    assert captured["kwargs"]["dask_scheduler"] is None
    assert captured["kwargs"]["dask_scheduler_file"] is None
    assert captured["kwargs"]["dask_workers"] is None


def test_files_command_builds_file_request_for_different_filenames(monkeypatch):
    runner = CliRunner()
    report = object()
    captured = {}

    def fake_execute(**kwargs):
        captured["kwargs"] = kwargs
        return report

    monkeypatch.setattr(cli_module.formatter, "print_report", lambda value: captured.setdefault("rendered", value))
    monkeypatch.setattr(cli_module.core, "execute", fake_execute)

    with runner.isolated_filesystem():
        ref_file = Path("reference.nc")
        cmp_file = Path("another-name.nc")
        ref_file.write_text("placeholder")
        cmp_file.write_text("placeholder")

        result = runner.invoke(
            cli,
            [
                "files",
                str(ref_file),
                str(cmp_file),
                "-v",
                "thetao",
                "--last-time-step",
            ],
        )

    assert result.exit_code == 0
    assert captured["rendered"] is report
    assert captured["kwargs"]["reference_path"] == Path("reference.nc")
    assert captured["kwargs"]["comparison_path"] == Path("another-name.nc")
    assert captured["kwargs"]["input_mode"] is CompareMode.FILES
    assert captured["kwargs"]["filter_name"] == settings.DEFAULT_NAME_TO_COMPARE
    assert captured["kwargs"]["common_pattern"] is settings.DEFAULT_COMMON_PATTERN
    assert captured["kwargs"]["variables"] == ("thetao",)
    assert captured["kwargs"]["last_time_step"] is True
    assert captured["kwargs"]["dask_scheduler"] is None
    assert captured["kwargs"]["dask_scheduler_file"] is None
    assert captured["kwargs"]["dask_workers"] is None


def test_files_command_rejects_non_netcdf_inputs():
    runner = CliRunner()

    with runner.isolated_filesystem():
        ref_file = Path("reference.txt")
        cmp_file = Path("comparison.txt")
        ref_file.write_text("placeholder")
        cmp_file.write_text("placeholder")

        result = runner.invoke(cli, ["files", str(ref_file), str(cmp_file)])

    assert result.exit_code != 0
    assert "only .nc files are supported" in result.output


def test_dirs_command_enables_dask_with_workers(monkeypatch):
    runner = CliRunner()
    report = object()
    captured = {}

    def fake_execute(**kwargs):
        captured["kwargs"] = kwargs
        return report

    monkeypatch.setattr(cli_module.formatter, "print_report", lambda value: captured.setdefault("rendered", value))
    monkeypatch.setattr(cli_module.core, "execute", fake_execute)

    with runner.isolated_filesystem():
        ref_dir = Path("ref")
        cmp_dir = Path("cmp")
        ref_dir.mkdir()
        cmp_dir.mkdir()

        result = runner.invoke(
            cli,
            [
                "dirs",
                str(ref_dir),
                str(cmp_dir),
                "--dask-workers",
                "4",
            ],
        )

    assert result.exit_code == 0
    assert captured["rendered"] is report
    assert captured["kwargs"]["dask_workers"] == 4
    assert captured["kwargs"]["dask_scheduler"] is None


def test_dirs_command_rejects_scheduler_with_local_workers():
    runner = CliRunner()

    with runner.isolated_filesystem():
        ref_dir = Path("ref")
        cmp_dir = Path("cmp")
        ref_dir.mkdir()
        cmp_dir.mkdir()

        result = runner.invoke(
            cli,
            [
                "dirs",
                str(ref_dir),
                str(cmp_dir),
                "--dask-scheduler",
                "tcp://scheduler:8786",
                "--dask-workers",
                "2",
            ],
        )

    assert result.exit_code != 0
    assert "external Dask scheduler" in result.output


def test_dirs_command_returns_non_zero_when_report_has_failures(monkeypatch):
    runner = CliRunner()

    failing_report = ComparisonReport(request=object(), comparisons=[])

    monkeypatch.setattr(cli_module.formatter, "print_report", lambda value: None)
    monkeypatch.setattr(cli_module.core, "execute", lambda **kwargs: failing_report)

    with runner.isolated_filesystem():
        ref_dir = Path("ref")
        cmp_dir = Path("cmp")
        ref_dir.mkdir()
        cmp_dir.mkdir()

        result = runner.invoke(
            cli,
            [
                "dirs",
                str(ref_dir),
                str(cmp_dir),
            ],
        )

    assert result.exit_code == 1
    # The report is mocked away, so nothing at all may be printed: in particular the exit
    # must not be reported as an error message ("Error: 1").
    assert result.output == ""


def test_dirs_command_reports_runtime_errors_as_click_errors(monkeypatch):
    runner = CliRunner()

    def failing_execute(**kwargs):
        raise RuntimeError("boom")

    monkeypatch.setattr(cli_module.formatter, "print_report", lambda value: None)
    monkeypatch.setattr(cli_module.core, "execute", failing_execute)

    with runner.isolated_filesystem():
        Path("ref").mkdir()
        Path("cmp").mkdir()

        result = runner.invoke(cli, ["dirs", "ref", "cmp"])

    # A real error is still turned into a clean message, not a traceback.
    assert result.exit_code == 1
    assert isinstance(result.exception, SystemExit)
    assert "Error: boom" in result.output


def test_dirs_command_builds_progress_reporter(monkeypatch):
    runner = CliRunner()
    report = object()
    captured = {}

    class FakeReporter:
        def __enter__(self):
            captured["entered"] = True
            return self

        def __exit__(self, exc_type, exc, tb):
            captured["exited"] = True
            return False

    fake_reporter = FakeReporter()

    def fake_create_progress_reporter(*, disabled=False):
        captured["disabled"] = disabled
        return fake_reporter

    def fake_execute(**kwargs):
        captured["kwargs"] = kwargs
        return report

    monkeypatch.setattr(cli_module.progress, "create_progress_reporter", fake_create_progress_reporter)
    monkeypatch.setattr(cli_module.formatter, "print_report", lambda value: captured.setdefault("rendered", value))
    monkeypatch.setattr(cli_module.core, "execute", fake_execute)

    with runner.isolated_filesystem():
        ref_dir = Path("ref")
        cmp_dir = Path("cmp")
        ref_dir.mkdir()
        cmp_dir.mkdir()

        result = runner.invoke(cli, ["dirs", str(ref_dir), str(cmp_dir)])

    assert result.exit_code == 0
    assert captured["disabled"] is False
    assert captured["kwargs"]["progress_reporter"] is fake_reporter
    assert captured["entered"] is True
    assert captured["exited"] is True
    assert captured["rendered"] is report


def test_dirs_command_supports_no_progress(monkeypatch):
    runner = CliRunner()
    report = object()
    captured = {}

    class FakeReporter:
        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

    def fake_create_progress_reporter(*, disabled=False):
        captured["disabled"] = disabled
        return FakeReporter()

    monkeypatch.setattr(cli_module.progress, "create_progress_reporter", fake_create_progress_reporter)
    monkeypatch.setattr(cli_module.formatter, "print_report", lambda value: None)
    monkeypatch.setattr(cli_module.core, "execute", lambda **kwargs: report)

    with runner.isolated_filesystem():
        ref_dir = Path("ref")
        cmp_dir = Path("cmp")
        ref_dir.mkdir()
        cmp_dir.mkdir()

        result = runner.invoke(cli, ["dirs", str(ref_dir), str(cmp_dir), "--no-progress"])

    assert result.exit_code == 0
    assert captured["disabled"] is True


@pytest.mark.parametrize("package", ["holoviews", "panel", "bokeh"])
def test_plot_live_server_reports_missing_plot_extra_cleanly(monkeypatch, tmp_path, package):
    # A None entry in sys.modules makes Python treat the package as not installed, so this
    # exercises the real check and the real install hint. bokeh is checked too because the
    # port check imports it before anything else from the plotting stack.
    monkeypatch.setitem(sys.modules, package, None)
    reference = tmp_path / "reference.nc"
    comparison = tmp_path / "comparison.nc"
    reference.touch()
    comparison.touch()

    result = CliRunner().invoke(cli, ["plot", str(reference), str(comparison), "--no-open"])

    # A clean click error (SystemExit), not the RuntimeError escaping as a traceback.
    assert result.exit_code == 1
    assert isinstance(result.exception, SystemExit)
    assert "xdiffly[plot]" in result.output


def test_shared_option_help_names_the_right_action_for_each_command():
    runner = CliRunner()

    for command, verb in (("dirs", "compare"), ("files", "compare"), ("plot", "plot")):
        result = runner.invoke(cli, [command, "--help"])
        help_text = " ".join(result.output.split())  # undo click's line wrapping

        assert result.exit_code == 0
        assert f"Variables to {verb}. Repeat the option to {verb} multiple variables." in help_text
        assert f"Use REF=CMP to {verb} differently-named variables" in help_text
        assert f"If enabled, {verb} only the last time step available in each file." in help_text


def test_empty_dirs_summary_agrees_with_exit_code(tmp_path):
    (tmp_path / "ref").mkdir()
    (tmp_path / "cmp").mkdir()

    result = CliRunner().invoke(cli, ["dirs", str(tmp_path / "ref"), str(tmp_path / "cmp"), "--no-progress"])

    # End to end, with the real formatter: nothing was compared, so the run exits 1 and
    # the summary must not claim it passed.
    assert result.exit_code == 1
    assert "NO COMPARISONS" in result.output
    assert "PASSED" not in result.output


def test_dirs_fails_on_a_file_only_in_the_comparison_directory(tmp_path):
    import xarray as xr

    for side in ("ref", "cmp"):
        (tmp_path / side).mkdir()
        xr.Dataset({"temp": ("x", [1.0, 2.0])}).to_netcdf(tmp_path / side / "a.nc")
    xr.Dataset({"temp": ("x", [1.0, 2.0])}).to_netcdf(tmp_path / "cmp" / "extra.nc")

    result = CliRunner().invoke(
        cli,
        ["dirs", str(tmp_path / "ref"), str(tmp_path / "cmp"), "--no-progress"],
        env={"COLUMNS": "200"},  # keep the table cells on one line
    )

    # The extra file used to be ignored and the run exited 0.
    assert result.exit_code == 1
    assert "ONLY IN COMPARISON" in result.output
    assert "Only in the comparison directory" in result.output
    assert "1 passed, 1 failed" in result.output


def test_dirs_fails_on_a_subdirectory_file_missing_from_the_comparison_directory(tmp_path):
    import xarray as xr

    for directory in ("ref/sub", "cmp"):
        (tmp_path / directory).mkdir(parents=True)
    for path in ("ref/x.nc", "ref/sub/x.nc", "cmp/x.nc"):
        xr.Dataset({"temp": ("x", [1.0, 2.0])}).to_netcdf(tmp_path / path)

    result = CliRunner().invoke(
        cli,
        ["dirs", str(tmp_path / "ref"), str(tmp_path / "cmp"), "-f", "**/*.nc", "--no-progress"],
        env={"COLUMNS": "200"},  # keep the table cells on one line
    )

    # ref/sub/x.nc used to pair with cmp/x.nc by file name, and the run passed.
    assert result.exit_code == 1
    assert "ONLY IN REFERENCE" in result.output
    assert "1 passed, 1 failed" in result.output


def test_dirs_fails_on_an_ambiguous_file_name(tmp_path):
    import xarray as xr

    for directory in ("ref", "cmp/a", "cmp/b"):
        (tmp_path / directory).mkdir(parents=True)
    for path in ("ref/sub/x.nc", "cmp/a/x.nc", "cmp/b/x.nc"):
        (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
        xr.Dataset({"temp": ("x", [1.0, 2.0])}).to_netcdf(tmp_path / path)

    result = CliRunner().invoke(
        cli,
        ["dirs", str(tmp_path / "ref"), str(tmp_path / "cmp"), "-f", "*/*.nc", "--no-progress"],
        env={"COLUMNS": "200"},
    )

    # ref/sub/x.nc used to be compared with both files, and the run passed.
    assert result.exit_code == 1
    assert "AMBIGUOUS" in result.output
    assert "Same file name as 2 files in the comparison directory: a/x.nc, b/x.nc" in result.output
    assert "0 passed, 3 failed" in result.output


def test_files_fails_on_a_variable_only_in_the_comparison_file(tmp_path):
    import xarray as xr

    xr.Dataset({"temp": ("x", [1.0, 2.0])}).to_netcdf(tmp_path / "ref.nc")
    xr.Dataset({"temp": ("x", [1.0, 2.0]), "salt": ("x", [3.0, 4.0])}).to_netcdf(tmp_path / "cmp.nc")

    result = CliRunner().invoke(
        cli,
        ["files", str(tmp_path / "ref.nc"), str(tmp_path / "cmp.nc"), "--no-progress"],
        env={"COLUMNS": "200"},  # keep the table cells on one line
    )

    # The variable the reference lacks used to go unnoticed, and the run exited 0.
    assert result.exit_code == 1
    assert "Only in the comparison file" in result.output


def test_files_fails_on_a_mistyped_v_name(tmp_path):
    import xarray as xr

    dataset = xr.Dataset({"temp": ("x", [1.0, 2.0])})
    dataset.to_netcdf(tmp_path / "ref.nc")
    dataset.to_netcdf(tmp_path / "cmp.nc")

    result = CliRunner().invoke(
        cli,
        ["files", str(tmp_path / "ref.nc"), str(tmp_path / "cmp.nc"), "-v", "temp", "-v", "tmep", "--no-progress"],
        env={"COLUMNS": "200"},  # keep the table cells on one line
    )

    # The name was dropped and the run passed on temp alone.
    assert result.exit_code == 1
    assert "tmep" in result.output
    assert "Not in either file" in result.output


def test_plot_passes_the_scale_to_the_static_renderer(monkeypatch, tmp_path):
    renderer = importlib.import_module("xdiff.plotting.renderers.matplotlib_renderer")
    spec_module = importlib.import_module("xdiff.plotting.spec")
    captured = {}

    monkeypatch.setattr(spec_module, "build_plot_spec", lambda *args, **kwargs: SimpleNamespace(skipped=[]))
    monkeypatch.setattr(
        renderer, "render_to_files", lambda spec, output, *, scale: captured.update(scale=scale) or [output]
    )
    reference = tmp_path / "reference.nc"
    comparison = tmp_path / "comparison.nc"
    reference.touch()
    comparison.touch()

    result = CliRunner().invoke(
        cli, ["plot", str(reference), str(comparison), "-o", str(tmp_path / "diff.png"), "--scale", "log"]
    )

    assert result.exit_code == 0, result.output
    assert captured == {"scale": "log"}


@pytest.mark.parametrize(
    ("comparison_flags", "exit_code", "text"),
    [([True, False, True], 0, "equality only"), ([True, True, True], 1, "1 of 3 values differ")],
)
def test_files_compares_boolean_variables(tmp_path, comparison_flags, exit_code, text):
    import xarray as xr

    xr.Dataset({"flag": ("x", [True, False, True])}).to_netcdf(tmp_path / "ref.nc")
    xr.Dataset({"flag": ("x", comparison_flags)}).to_netcdf(tmp_path / "cmp.nc")

    result = CliRunner().invoke(
        cli,
        ["files", str(tmp_path / "ref.nc"), str(tmp_path / "cmp.nc"), "--no-progress"],
        env={"COLUMNS": "200"},  # keep the table cells on one line
    )

    # Identical flags used to fail with numpy's "boolean subtract is not supported", exit 1.
    assert result.exit_code == exit_code
    assert text in result.output


def test_files_report_shows_bracketed_paths_names_and_reasons(tmp_path):
    import numpy as np
    import xarray as xr

    run = tmp_path / "run[" / "b]"  # the path contains "[/b]"
    run.mkdir(parents=True)
    # Dates, not durations: every supported xarray reads dates back as datetime64[ns], while
    # older ones also turn durations into nanoseconds whatever unit was written.
    when = np.array(["2026-01-01", "2026-01-02"], dtype="datetime64[ns]")
    xr.Dataset({"when": ("n", when), "temp[degC]": ("n", [1.0, 2.0])}).to_netcdf(run / "ref.nc")
    xr.Dataset({"when": ("n", [0.0, 1.0]), "temp[degC]": ("n", [1.0, 3.0])}).to_netcdf(tmp_path / "cmp.nc")

    result = CliRunner().invoke(
        cli,
        ["files", str(run / "ref.nc"), str(tmp_path / "cmp.nc"), "--no-progress"],
        env={"COLUMNS": "400"},  # keep the table cells on one line
    )

    # The report used to abort with a MarkupError traceback on "[/b]", and drop "[ns]" and
    # "[degC]" (#100).
    assert isinstance(result.exception, SystemExit), result.exception  # exit 1, not a traceback
    assert result.exit_code == 1
    assert str(run / "ref.nc") in result.output
    assert "when (Data type mismatch: 'datetime64[ns]' - 'float64'), temp[degC]" in result.output


@pytest.mark.parametrize(
    ("pattern", "reason"),
    [("(", "invalid regular expression '('"), (r"\d*", r"'\d*' can match an empty string")],
)
def test_dirs_rejects_an_unusable_common_pattern_before_reading_any_file(tmp_path, monkeypatch, pattern, reason):
    # same.nc pairs by path, so the pattern was never compiled and the run used to pass.
    for side in ("ref", "cmp"):
        (tmp_path / side).mkdir()
        (tmp_path / side / "same.nc").write_bytes(b"")
    monkeypatch.setattr(cli_module.core, "execute", lambda **kwargs: pytest.fail("the comparison ran"))

    result = CliRunner().invoke(
        cli, ["dirs", str(tmp_path / "ref"), str(tmp_path / "cmp"), "--common-pattern", pattern, "--no-progress"]
    )

    assert result.exit_code == 2  # a usage error, not a traceback
    assert "Invalid value for '--common-pattern'" in result.output
    assert reason in result.output


def test_dirs_fails_cleanly_on_a_common_pattern_that_finds_an_empty_string_in_a_name(tmp_path):
    # \b matches nothing in an empty string, so only the file names reveal its empty matches.
    (tmp_path / "ref").mkdir()
    (tmp_path / "cmp").mkdir()
    (tmp_path / "ref" / "a_20200101.nc").write_bytes(b"")
    (tmp_path / "cmp" / "b_20200101.nc").write_bytes(b"")

    result = CliRunner().invoke(
        cli, ["dirs", str(tmp_path / "ref"), str(tmp_path / "cmp"), "--common-pattern", r"\b", "--no-progress"]
    )

    assert isinstance(result.exception, SystemExit), result.exception  # exit 1, not a traceback
    assert result.exit_code == 1
    assert r"Error: '\b' can match an empty string" in result.output
