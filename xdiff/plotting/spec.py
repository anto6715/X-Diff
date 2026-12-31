"""Backend-agnostic description of what to draw, and the builder that produces it.

All the *logic* of the plot feature lives here — reduction to a plottable slice,
integer-safe differencing, axis pickup, colour limits, and the skip policy. Both
renderers (static matplotlib, interactive server) consume the resulting
:class:`PlotSpec` / :class:`PlotSource` and stay dumb.
"""

from __future__ import annotations

import warnings
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple

import numpy as np

import xdiff.conf as settings
from xdiff.comparators.netcdf import (
    _as_variable_pair,
    _value_kind,
    crop_to_bbox,
    find_time_dims_name,
    get_dataset_variables,
    is_text_or_object,
    load_xarray,
    locate_horizontal_coords,
    variable_label,
)

if TYPE_CHECKING:
    import xarray as xr

    from xdiff.model import BoundingBox


@dataclass(frozen=True)
class VariablePlot:
    """One variable reduced to a ≤2-D slice, ready for any renderer."""

    label: str  # "thetao", "thetao -> votemper", plus "[depth=0]" for collapsed dims
    reference: np.ndarray  # reduced to <=2-D
    comparison: np.ndarray  # same shape as reference (invariant, enforced by the builder)
    difference: np.ndarray  # reference - comparison, in float (integer-underflow-safe)
    lon: np.ndarray | None  # 1-D or 2-D axis coordinates, or None if undetectable
    lat: np.ndarray | None
    diff_limit: float  # DEFAULT symmetric colour limit: robust 99.5th-pct clip of |difference|
    diff_extreme: float  # TRUE symmetric extreme: max(|nanmin|, |nanmax|) of difference
    units: str | None  # from ref_da.attrs.get("units")
    dims: tuple[str, ...]  # reduced dims, for axis labels / 1-D vs 2-D dispatch
    long_name: str | None = None  # from long_name / standard_name, for titles
    # The value each collapsed dim was reduced to, readable: ("2020-01-01 12:00", "deptht 1.02 m")
    context: tuple[str, ...] = ()


@dataclass(frozen=True)
class RegularGrid:
    """1-D axes recovered from 2-D lon/lat coordinates that describe a regular grid.

    ``fill`` marks the coordinate points that are not grid positions but fill values (for
    example NEMO's ``(-1, -1)`` over land-only processor blocks). The axes are valid for a
    slice only if none of those points holds data, which :func:`regular_axes` checks.
    """

    lon: np.ndarray  # 1-D, one value per column (last dim)
    lat: np.ndarray  # 1-D, one value per row (first dim)
    fill: np.ndarray  # 2-D bool, same shape as the coordinates


# A column (row) counts as constant when its longitudes (latitudes) spread by less than
# this fraction of the smallest grid step: far below anything visible on a map.
_REGULAR_GRID_TOLERANCE = 1e-2


def find_regular_grid(lon, lat) -> RegularGrid | None:
    """Recognise a regular lon/lat grid stored as 2-D coordinates, or return None.

    Model output often stores longitude and latitude as 2-D arrays even when the grid is
    regular: longitude depends only on the column and latitude only on the row. Treating
    such a grid as curvilinear is much slower to render and lets fill values leak into
    the mesh. Fill values are found as coordinate pairs that occur more than once (on a
    real grid every position is unique) or are not finite. The remaining points must give
    one longitude per column and one latitude per row, strictly monotonic. Only the usual
    ``(row, column)`` = ``(lat, lon)`` layout is recognised; anything else returns None
    and is drawn as a curvilinear mesh, as before.
    """
    lon = np.asarray(lon, dtype=float)
    lat = np.asarray(lat, dtype=float)
    if lon.ndim != 2 or lon.shape != lat.shape or min(lon.shape) < 2:
        return None

    finite = np.isfinite(lon) & np.isfinite(lat)
    # Pack each (lon, lat) pair into one complex number so a 1-D unique finds repeats.
    _, inverse, counts = np.unique(lon[finite] + 1j * lat[finite], return_inverse=True, return_counts=True)
    repeated = np.zeros(lon.shape, dtype=bool)
    repeated[finite] = counts[inverse.ravel()] > 1
    fill = ~finite | repeated
    if fill.all():
        return None

    lon_axis = _axis_values(lon, ~fill, constant_along=0)
    lat_axis = _axis_values(lat, ~fill, constant_along=1)
    if lon_axis is None or lat_axis is None:
        return None
    return RegularGrid(lon=lon_axis, lat=lat_axis, fill=fill)


def _axis_values(coordinate: np.ndarray, trusted: np.ndarray, *, constant_along: int) -> np.ndarray | None:
    """One value per line of ``coordinate``, if it is constant along ``constant_along``."""
    masked = np.where(trusted, coordinate, np.nan)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)  # all-NaN lines are handled below
        low = np.nanmin(masked, axis=constant_along)
        high = np.nanmax(masked, axis=constant_along)
    if not np.all(np.isfinite(low)):
        return None  # a line with no trusted point: its position is unknown
    values = (low + high) / 2.0
    steps = np.diff(values)
    if not (np.all(steps > 0) or np.all(steps < 0)):
        return None
    if np.max(high - low) > _REGULAR_GRID_TOLERANCE * np.min(np.abs(steps)):
        return None
    return values


def regular_axes(lon, lat, has_data: np.ndarray, cache: dict | None = None, key=None):
    """``(lon, lat)`` as 1-D axes when they describe a regular grid for this slice, else unchanged.

    ``has_data`` marks the points holding data in either file. The coordinate analysis is
    the same for every slice of a dataset, so it is stored in ``cache`` under ``key``.
    """
    if lon is None or lat is None or np.ndim(lon) != 2:
        return lon, lat
    if cache is not None and key in cache:
        grid = cache[key]
    else:
        grid = find_regular_grid(lon, lat)
        if cache is not None:
            cache[key] = grid
    if grid is None or grid.fill.shape != np.shape(has_data) or np.any(grid.fill & has_data):
        return lon, lat
    return grid.lon, grid.lat


@dataclass(frozen=True)
class SkippedVariable:
    """A variable that could not be plotted, recorded rather than raised."""

    label: str
    reason: str


@dataclass(frozen=True)
class PlotSpec:
    """Everything the renderers need for one file pair."""

    reference_path: Path
    comparison_path: Path
    variables: list[VariablePlot]
    skipped: list[SkippedVariable]


class _PlotContext(NamedTuple):
    """Both datasets prepared for plotting, plus what was discovered about them."""

    reference_ds: xr.Dataset
    comparison_ds: xr.Dataset
    longitude_name: str | None
    latitude_name: str | None
    horizontal_dims: set[str]
    candidate_pairs: list[tuple[str, str]]


def _prepare_plot_context(reference_raw, comparison_raw, variables, bbox) -> _PlotContext:
    """Crop to the bbox, locate lon/lat and select the candidate variable pairs.

    Shared by the static and the live entry points so they agree on what is plottable.
    """
    reference_ds = crop_to_bbox(reference_raw, bbox) if bbox is not None else reference_raw
    comparison_ds = crop_to_bbox(comparison_raw, bbox) if bbox is not None else comparison_raw

    longitude_name, latitude_name = locate_horizontal_coords(reference_ds)
    horizontal_dims = _horizontal_dims(reference_ds, longitude_name, latitude_name)

    candidate_pairs = get_dataset_variables(reference_ds, variables)
    # Text and other objects (cftime dates) have no difference field to plot.
    candidate_pairs = [pair for pair in candidate_pairs if not is_text_or_object(reference_ds[pair[0]])]
    if variables is None:
        # "All variables" also returns dims/coords (lon/lat/time); plotting those as
        # difference fields is meaningless, so keep only the actual data variables.
        candidate_pairs = [pair for pair in candidate_pairs if pair[0] not in reference_ds.coords]

    return _PlotContext(
        reference_ds=reference_ds,
        comparison_ds=comparison_ds,
        longitude_name=longitude_name,
        latitude_name=latitude_name,
        horizontal_dims=horizontal_dims,
        candidate_pairs=candidate_pairs,
    )


def _unplottable_selection(reference_ds, comparison_ds, variables) -> list[SkippedVariable]:
    """The ``-v`` names that never become candidates, each with the reason.

    ``get_dataset_variables`` drops a name the reference has no variable for, and
    ``_prepare_plot_context`` leaves out text and objects. Without ``-v`` that is quiet;
    a name asked for is reported here, so a mistyped one cannot disappear without a
    word. A name missing from the comparison file only is caught later, while plotting it.
    """
    if variables in (None, settings.DEFAULT_VARIABLES_TO_CHECK):
        return []
    skipped: list[SkippedVariable] = []
    for item in variables:
        reference_name, comparison_name = _as_variable_pair(item)
        if reference_name in reference_ds.variables:
            field = reference_ds[reference_name]
            if not is_text_or_object(field):
                continue
            reason = f"{_describe_values(field)}, no difference to plot"
        elif reference_name in reference_ds.sizes:
            reason = "a dimension without coordinate variable, no values to plot"
        elif comparison_name in comparison_ds.variables or comparison_name in comparison_ds.sizes:
            reason = "not in the reference file"
        else:
            reason = "not in either file"
        skipped.append(SkippedVariable(label=variable_label(reference_name, comparison_name), reason=reason))
    return skipped


def _describe_values(field: xr.DataArray) -> str:
    """What a text or object variable holds, for a skip reason: ``text``, ``dates in the noleap calendar``."""
    kind = _value_kind(field)
    if kind in ("str", "bytes"):
        return "text"
    if kind is not None and kind.startswith("cftime "):
        return f"dates in the {kind.removeprefix('cftime ')} calendar"
    return "object values"


def build_plot_spec(
    reference_path: Path,
    comparison_path: Path,
    variables,  # normalized (ref, cmp) pairs or None, same shape as CompareRequest.variables
    *,
    last_time_step: bool,
    bbox: BoundingBox | None,
) -> PlotSpec:
    """Open both files, reduce each selected variable to a plottable slice, diff them.

    Variables that cannot be plotted (shape mismatch after reduction, no horizontal
    dims, all-NaN difference, or any per-variable error) are recorded on
    ``PlotSpec.skipped`` instead of raising, so one bad variable never aborts the
    whole plot.
    """
    xr = load_xarray()
    plots: list[VariablePlot] = []
    skipped: list[SkippedVariable] = []
    grid_cache: dict = {}

    with xr.open_dataset(reference_path) as reference_raw, xr.open_dataset(comparison_path) as comparison_raw:
        reference_ds, comparison_ds, longitude_name, latitude_name, horizontal_dims, candidate_pairs = (
            _prepare_plot_context(reference_raw, comparison_raw, variables, bbox)
        )
        skipped.extend(_unplottable_selection(reference_ds, comparison_ds, variables))

        for reference_name, comparison_name in candidate_pairs:
            label = variable_label(reference_name, comparison_name)
            try:
                plots.append(
                    _build_variable_plot(
                        reference_ds,
                        comparison_ds,
                        reference_name,
                        comparison_name,
                        label,
                        longitude_name,
                        latitude_name,
                        horizontal_dims,
                        last_time_step=last_time_step,
                        grid_cache=grid_cache,
                    )
                )
            except Exception as exc:  # noqa: BLE001 — errors are data past this seam
                skipped.append(SkippedVariable(label=label, reason=str(exc)))

    return PlotSpec(
        reference_path=Path(reference_path),
        comparison_path=Path(comparison_path),
        variables=plots,
        skipped=skipped,
    )


def reduce_to_plottable(
    field: xr.DataArray,
    horizontal_dims: set,
    *,
    last_time_step: bool,
    selection_override: dict[str, int] | None = None,
) -> tuple[xr.DataArray, dict[str, int]]:
    """Collapse a field to ≤2-D, keeping the horizontal dims.

    Every non-horizontal dim is selected down to a single index. ``selection_override``
    (used by the live server's time/depth controls) pins specific indices; otherwise the
    time dim (per ``find_time_dims_name``) goes to its last step when ``last_time_step``
    else its first, and any other extra dim (e.g. depth) to index 0. Returns the reduced
    array and a ``{dim: selected_index}`` map of what was collapsed.
    """
    time_name = find_time_dims_name(field.dims, field.coords.values())
    selection: dict[str, int] = {}
    for dim in field.dims:
        if dim in horizontal_dims:
            continue
        if selection_override is not None and dim in selection_override:
            index = int(selection_override[dim])
        elif dim == time_name and last_time_step:
            index = int(field.sizes[dim]) - 1
        else:
            index = 0
        selection[dim] = max(0, min(index, int(field.sizes[dim]) - 1))  # clamp to valid range
    reduced = field.isel(selection) if selection else field
    return reduced, selection


def _build_variable_plot(
    reference_ds: xr.Dataset,
    comparison_ds: xr.Dataset,
    reference_name: str,
    comparison_name: str,
    label: str,
    longitude_name,
    latitude_name,
    horizontal_dims: set,
    *,
    last_time_step: bool,
    selection_override: dict[str, int] | None = None,
    decorate_label: bool = True,
    grid_cache: dict | None = None,
) -> VariablePlot:
    if comparison_name not in comparison_ds:
        raise ValueError("not in the comparison file")

    reference_field = reference_ds[reference_name]
    comparison_field = comparison_ds[comparison_name]

    reference_reduced, collapsed = reduce_to_plottable(
        reference_field, horizontal_dims, last_time_step=last_time_step, selection_override=selection_override
    )
    comparison_reduced, _ = reduce_to_plottable(
        comparison_field, horizontal_dims, last_time_step=last_time_step, selection_override=selection_override
    )

    if reference_reduced.ndim == 0 or reference_reduced.ndim > 2:
        raise ValueError(f"no horizontal dims to plot (reduced to {reference_reduced.ndim}-D)")

    reference_values = np.asarray(reference_reduced.values)
    comparison_values = np.asarray(comparison_reduced.values)
    if reference_values.shape != comparison_values.shape:
        raise ValueError(f"shape {reference_values.shape} vs {comparison_values.shape}")

    if reference_values.dtype.kind == "b":
        # numpy refuses to subtract booleans, and so do the renderers (HoloViews pads a
        # 1-D axis by subtracting its limits): plot the flags as 0/1, their difference as
        # -1/0/1. The report compares them for equality instead.
        reference_values = reference_values.astype(np.float64)
        comparison_values = comparison_values.astype(np.float64)

    # Integer dtypes wrap on subtraction (uint8: 10 - 12 -> 254); promote to float
    # first, mirroring compare_variables so the picture matches the numbers.
    if reference_values.dtype.kind in "iu":
        difference = reference_values.astype(np.float64) - comparison_values.astype(np.float64)
    else:
        difference = reference_values - comparison_values

    absolute_difference = np.abs(np.asarray(difference, dtype=np.float64))
    if not np.any(np.isfinite(absolute_difference)):
        raise ValueError("all-NaN difference (no overlapping valid points)")

    diff_extreme = float(np.nanmax(absolute_difference))
    diff_limit = float(np.nanpercentile(absolute_difference, 99.5))
    if not np.isfinite(diff_limit) or diff_limit == 0.0:
        # A degenerate limit (all-equal or single outlier at 0) would collapse the
        # diverging colormap; fall back to the true extreme, then to a unit range.
        diff_limit = diff_extreme if diff_extreme > 0.0 else 1.0

    if collapsed and decorate_label:
        label = f"{label} [{', '.join(f'{dim}={index}' for dim, index in collapsed.items())}]"

    units = reference_field.attrs.get("units")
    long_name = reference_field.attrs.get("long_name") or reference_field.attrs.get("standard_name")
    context = tuple(_describe_selection(reference_field, dim, index) for dim, index in collapsed.items())
    has_data = np.isfinite(np.asarray(reference_values, dtype=float)) | np.isfinite(
        np.asarray(comparison_values, dtype=float)
    )
    lon, lat = regular_axes(
        _coordinate_values(reference_reduced, longitude_name),
        _coordinate_values(reference_reduced, latitude_name),
        has_data,
        grid_cache,
        key=(longitude_name, latitude_name, reference_reduced.shape),
    )

    return VariablePlot(
        label=label,
        reference=reference_values,
        comparison=comparison_values,
        difference=difference,
        lon=lon,
        lat=lat,
        diff_limit=diff_limit,
        diff_extreme=diff_extreme,
        units=units,
        dims=tuple(str(dim) for dim in reference_reduced.dims),
        long_name=str(long_name).replace("_", " ") if long_name else None,
        context=context,
    )


def _describe_selection(field: xr.DataArray, dim, index: int) -> str:
    """A readable description of the value ``dim`` was reduced to, for titles.

    Times read as a date and time (``2020-01-01 12:00``); other coordinates as name, value and
    units (``deptht 1.02 m``); a dimension without a coordinate as its index.
    """
    if dim not in field.coords or field.coords[dim].ndim != 1:
        return f"{dim} index {index}"
    coordinate = field.coords[dim]
    value = coordinate.values[index]
    if np.issubdtype(np.asarray(value).dtype, np.datetime64):
        return str(np.datetime_as_string(value, unit="m")).replace("T", " ")
    try:
        number = f"{float(value):.4g}"
    except (TypeError, ValueError):  # e.g. cftime dates from non-standard calendars
        return str(value)
    units = coordinate.attrs.get("units")
    return f"{dim} {number} {units}" if units else f"{dim} {number}"


def valid_extent(variable: VariablePlot) -> tuple[float, float, float, float] | None:
    """``(lon_min, lon_max, lat_min, lat_max)`` over the cells that actually hold data.

    NEMO ``nav_lon``/``nav_lat`` carry fill values on masked cells, so the raw coordinate
    min/max would stretch a map far past the real domain (e.g. all of the Sahara under a
    Mediterranean field). Restrict the box to where the difference is finite. Returns
    ``None`` when coordinates are absent or nothing is finite.
    """
    if variable.lon is None or variable.lat is None:
        return None
    valid = np.isfinite(np.asarray(variable.difference, dtype=float))
    if not valid.any():
        return None
    lon = np.asarray(variable.lon, dtype=float)
    lat = np.asarray(variable.lat, dtype=float)
    if lon.ndim == 1 and lat.ndim == 1:
        columns = valid.any(axis=0)
        rows = valid.any(axis=1)
        return (float(lon[columns].min()), float(lon[columns].max()), float(lat[rows].min()), float(lat[rows].max()))
    return (float(lon[valid].min()), float(lon[valid].max()), float(lat[valid].min()), float(lat[valid].max()))


def _horizontal_dims(dataset: xr.Dataset, longitude_name, latitude_name) -> set:
    """The set of dims spanned by the lon/lat coordinates (the ones to keep)."""
    dims: set = set()
    for name in (longitude_name, latitude_name):
        if name is not None and name in dataset.variables:
            dims.update(dataset[name].dims)
    return dims


def _coordinate_values(reduced_field: xr.DataArray, name) -> np.ndarray | None:
    if name is None or name not in reduced_field.coords:
        return None
    return np.asarray(reduced_field.coords[name].values)


# --------------------------------------------------------------------------- live (sliceable) source


@dataclass(frozen=True)
class DimControl:
    """One selectable non-horizontal dimension (e.g. time or depth) of a variable."""

    name: str
    size: int
    labels: tuple[str, ...]  # human labels per index (coordinate values, or "0".."n-1")
    default: int  # initial index (last step for time under --last-time-step, else 0)


@dataclass(frozen=True)
class VariableHandle:
    """A plottable variable in a :class:`PlotSource`, sliced on demand (no data loaded yet)."""

    label: str  # base name / "ref -> cmp" (no [time=…] decoration; the controls show it)
    is_map: bool  # reduces to 2-D (vs a 1-D profile)
    extra_dims: tuple[DimControl, ...]  # the dims the server exposes as controls


class PlotSource:
    """A live source of plottable slices: keeps both datasets open and re-slices on demand.

    The static renderer consumes an eager :class:`PlotSpec`; the interactive server consumes
    this instead, so time/depth can be chosen without reducing/loading up front. Call
    :meth:`close` when the server stops. :meth:`static` wraps an already-reduced list of
    :class:`VariablePlot` (no open files, no extra dims) for callers/tests that don't slice.
    """

    def __init__(self, reference_path, comparison_path, variables, slicer, skipped=(), closer=None):
        self.reference_path = Path(reference_path)
        self.comparison_path = Path(comparison_path)
        self.variables: list[VariableHandle] = list(variables)
        self.skipped: list[SkippedVariable] = list(skipped)
        self._slicer = slicer
        self._closer = closer

    def slice(self, index: int, selection: dict[str, int]) -> VariablePlot:
        return self._slicer(index, selection)

    def close(self) -> None:
        if self._closer is not None:
            self._closer()

    @classmethod
    def static(cls, reference_path, comparison_path, variables: list[VariablePlot]) -> PlotSource:
        handles = [VariableHandle(label=plot.label, is_map=len(plot.dims) == 2, extra_dims=()) for plot in variables]
        return cls(reference_path, comparison_path, handles, lambda index, _selection: variables[index])


def open_plot_source(
    reference_path: Path,
    comparison_path: Path,
    variables,
    *,
    last_time_step: bool,
    bbox: BoundingBox | None,
) -> PlotSource:
    """Open both files (kept open) and expose their variables for on-demand slicing.

    Mirrors ``build_plot_spec``'s discovery (bbox crop, horizontal-coord location, coord/0-D
    filtering) but does NOT reduce or load data: each variable becomes a :class:`VariableHandle`
    carrying its selectable extra dims. ``PlotSource.slice`` then produces a 2-D VariablePlot for
    a chosen ``{dim: index}``. The caller must ``close()`` the returned source.

    The netCDF chunk cache is enlarged while the source is open (see
    :func:`_enlarged_chunk_cache`), so browsing the levels of a variable decompresses its
    data once instead of on every slice.
    """
    xr = load_xarray()
    restore_chunk_cache = _enlarge_chunk_cache()
    try:
        reference_raw = xr.open_dataset(reference_path)
    except Exception:
        restore_chunk_cache()
        raise
    try:
        comparison_raw = xr.open_dataset(comparison_path)
    except Exception:
        # Do not leave the reference file open when the comparison file cannot be opened.
        reference_raw.close()
        restore_chunk_cache()
        raise
    try:
        reference_ds, comparison_ds, longitude_name, latitude_name, horizontal_dims, candidate_pairs = (
            _prepare_plot_context(reference_raw, comparison_raw, variables, bbox)
        )

        handles: list[VariableHandle] = []
        specs: list[tuple[str, str]] = []
        skipped = _unplottable_selection(reference_ds, comparison_ds, variables)

        for reference_name, comparison_name in candidate_pairs:
            label = variable_label(reference_name, comparison_name)
            field = reference_ds[reference_name]
            map_dims = [dim for dim in field.dims if dim in horizontal_dims]
            if len(map_dims) not in (1, 2):
                skipped.append(SkippedVariable(label=label, reason=f"no horizontal dims to plot ({len(map_dims)}-D)"))
                continue
            if comparison_name not in comparison_ds:
                reason = "not in the comparison file"
                skipped.append(SkippedVariable(label=label, reason=reason))
                continue
            handles.append(
                VariableHandle(
                    label=label,
                    is_map=len(map_dims) == 2,
                    extra_dims=_extra_dim_controls(reference_ds, field, horizontal_dims, last_time_step=last_time_step),
                )
            )
            specs.append((reference_name, comparison_name))
    except Exception:
        reference_raw.close()
        comparison_raw.close()
        restore_chunk_cache()
        raise

    grid_cache: dict = {}

    def slicer(index: int, selection: dict[str, int]) -> VariablePlot:
        reference_name, comparison_name = specs[index]
        return _build_variable_plot(
            reference_ds,
            comparison_ds,
            reference_name,
            comparison_name,
            handles[index].label,
            longitude_name,
            latitude_name,
            horizontal_dims,
            last_time_step=last_time_step,
            selection_override=selection,
            decorate_label=False,
            grid_cache=grid_cache,
        )

    def closer() -> None:
        reference_raw.close()
        comparison_raw.close()
        restore_chunk_cache()

    return PlotSource(reference_path, comparison_path, handles, slicer, skipped, closer)


# Chunk cache for each variable of a file opened by the live server. HDF5 fills it only
# with chunks actually read, so this is a ceiling, not an allocation.
_LIVE_CHUNK_CACHE_BYTES = 1024**3


def _enlarge_chunk_cache():
    """Raise the netCDF/HDF5 chunk cache for files opened from now on; return a restore function.

    Model output often stores a whole 3-D variable as one compressed chunk (MedFS: all 141
    levels in one chunk of about 280 MB). With the default cache (a few MB) every slice
    decompresses that chunk again: about 1.2 s per depth change for two files. With a cache
    that holds it, the first slice costs the same and later ones take milliseconds. Memory
    grows with the decompressed data of each variable viewed, per file.
    """
    try:
        import netCDF4
    except ImportError:  # pragma: no cover - netCDF4 is a base dependency
        return lambda: None
    previous = netCDF4.get_chunk_cache()
    netCDF4.set_chunk_cache(_LIVE_CHUNK_CACHE_BYTES, 1009, 0.75)
    return lambda: netCDF4.set_chunk_cache(*previous)


def _extra_dim_controls(dataset, field, horizontal_dims, *, last_time_step) -> tuple[DimControl, ...]:
    """The non-horizontal dims of ``field`` (time/depth/…) as selectable controls."""
    time_name = find_time_dims_name(field.dims, field.coords.values())
    controls: list[DimControl] = []
    for dim in field.dims:
        if dim in horizontal_dims:
            continue
        size = int(field.sizes[dim])
        is_time = dim == time_name
        default = size - 1 if (is_time and last_time_step) else 0
        controls.append(DimControl(name=str(dim), size=size, labels=_dim_labels(dataset, dim, size), default=default))
    return tuple(controls)


def _dim_labels(dataset, dim, size) -> tuple[str, ...]:
    """Per-index labels for a dim: its coordinate values (depths, timestamps) when present, else indices."""
    if dim in dataset.coords:
        values = np.asarray(dataset[dim].values)
        if values.ndim == 1 and values.size == size:
            return tuple(_format_coord(value) for value in values)
    return tuple(str(index) for index in range(size))


def _format_coord(value) -> str:
    array = np.asarray(value)
    if np.issubdtype(array.dtype, np.datetime64):
        return str(np.datetime_as_string(array, unit="m"))
    try:
        return f"{float(array):g}"
    except (TypeError, ValueError):
        return str(value)
