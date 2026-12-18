"""The axis-decoration machinery: ``grid:`` and named ticks, reference-line
positions, and ``decorate_axes``.
"""

from __future__ import annotations

import matplotlib as mpl
import numpy as np

mpl.use("Agg")

import cartopy.crs as ccrs
import matplotlib.pyplot as plt

from ClimateGraph.config.plots import SpatialMapPlot, TimeSeriesPlot
from ClimateGraph.plot.axes import decorate_axes
from ClimateGraph.plot.axes import grid_positions as _grid_positions


class TestGridPositions:
    def test_count_gives_exactly_n_interior_lines(self):
        # N lines evenly dividing the axis, none sitting on the spines.
        pos = _grid_positions(0, 10, 4)
        assert len(pos) == 4
        assert [round(p, 6) for p in pos] == [2.0, 4.0, 6.0, 8.0]

    def test_offset_shifts_by_fraction_of_spacing(self):
        # spacing = 10/(4+1) = 2, so offset 0.5 shifts every line by 1.0.
        pos = _grid_positions(0, 10, 4, offset=0.5)
        assert [round(p, 6) for p in pos] == [3.0, 5.0, 7.0, 9.0]

    def test_ticks_mode_uses_tick_locations(self):
        # Ticks on the spines (0, 10) are dropped so lines never overdraw the frame.
        pos = _grid_positions(0, 10, "ticks", tick_locs=[0, 2, 4, 6, 8, 10])
        assert [round(p, 6) for p in pos] == [2.0, 4.0, 6.0, 8.0]

    def test_ticks_mode_offset_lands_midway_between_ticks(self):
        # The "not over every tick" case: half a tick-gap shifts lines between them.
        pos = _grid_positions(0, 10, "ticks", offset=0.5, tick_locs=[0, 2, 4, 6, 8, 10])
        assert [round(p, 6) for p in pos] == [1.0, 3.0, 5.0, 7.0, 9.0]

    def test_offset_drops_positions_pushed_outside_the_axis(self):
        # A full-spacing shift pushes the last line onto/past the far spine.
        pos = _grid_positions(0, 10, 4, offset=1.0)
        assert [round(p, 6) for p in pos] == [4.0, 6.0, 8.0]

    def test_zero_or_negative_count_draws_nothing(self):
        assert _grid_positions(0, 10, 0) == []
        assert _grid_positions(0, 10, -3) == []


def _cfg(**kw):
    return TimeSeriesPlot(type="timeseries", compare=["d"], **kw)


def _decorate(figure, cfg):
    decorate_axes(figure, cfg.grid, cfg.xticks, cfg.yticks)


class TestGridConfig:
    """``grid:`` and named ticks are fields every plot type takes."""

    def test_absent_by_default(self):
        cfg = _cfg()
        assert cfg.grid is None and cfg.xticks is None and cfg.yticks is None

    def test_true_shorthand_is_one_line_per_major_tick(self):
        # `True` must be handled before the int branch: in Python True == 1.
        cfg = _cfg(grid=True)
        assert (cfg.grid.x, cfg.grid.y) == ("ticks", "ticks")

    def test_false_shorthand_disables(self):
        assert _cfg(grid=False).grid is None

    def test_int_shorthand_applies_to_both_axes(self):
        cfg = _cfg(grid=12)
        assert (cfg.grid.x, cfg.grid.y) == (12, 12)

    def test_dict_form_only_decorates_named_axes(self):
        cfg = _cfg(grid={"x": 5})
        assert cfg.grid.x == 5
        assert cfg.grid.y is None

    def test_style_and_offset_defaults_and_overrides(self):
        assert _cfg(grid=4).grid.offset == 0.0
        cfg = _cfg(grid={"x": 4, "offset": 0.5, "color": "red", "alpha": 0.2})
        assert (cfg.grid.offset, cfg.grid.color, cfg.grid.alpha) == (0.5, "red", 0.2)
        assert cfg.grid.linestyle == "--"

    def test_named_ticks_mapping_parses(self):
        cfg = _cfg(xticks={0: "Surface", 5: "850 hPa"}, yticks={1: "a"})
        assert cfg.xticks == {0.0: "Surface", 5.0: "850 hPa"}
        assert cfg.yticks == {1.0: "a"}

    def test_map_plots_take_the_same_fields(self):
        cfg = SpatialMapPlot(type="map", source="d", grid=5)
        assert cfg.grid.x == 5 and cfg.grid.y == 5


class TestDecorateAxes:
    def test_grid_count_draws_that_many_lines(self, tmp_output_dir):
        cfg = _cfg(grid=4)
        figure = plt.figure()
        ax = figure.add_subplot(1, 1, 1)
        ax.set_xlim(0, 10)
        ax.set_ylim(0, 10)
        before = len(ax.lines)

        _decorate(figure, cfg)

        # 4 vertical + 4 horizontal reference lines.
        assert len(ax.lines) - before == 8
        plt.close(figure)

    def test_grid_only_decorates_the_named_axis(self, tmp_output_dir):
        cfg = _cfg(grid={"x": 3})
        figure = plt.figure()
        ax = figure.add_subplot(1, 1, 1)
        ax.set_xlim(0, 10)
        ax.set_ylim(0, 10)

        _decorate(figure, cfg)

        assert len(ax.lines) == 3  # x only; y left clean
        plt.close(figure)

    def test_style_is_applied_to_the_lines(self, tmp_output_dir):
        cfg = _cfg(grid={"x": 2, "color": "red", "alpha": 0.25})
        figure = plt.figure()
        ax = figure.add_subplot(1, 1, 1)
        ax.set_xlim(0, 10)

        _decorate(figure, cfg)

        line = ax.lines[0]
        assert line.get_alpha() == 0.25
        assert line.get_linestyle() == "--"
        plt.close(figure)

    def test_named_ticks_are_applied(self, tmp_output_dir):
        cfg = _cfg(xticks={0: "Surface", 5: "850 hPa"})
        figure = plt.figure()
        ax = figure.add_subplot(1, 1, 1)
        ax.set_xlim(0, 10)

        _decorate(figure, cfg)

        assert [t.get_text() for t in ax.get_xticklabels()] == ["Surface", "850 hPa"]
        assert list(ax.get_xticks()) == [0.0, 5.0]
        plt.close(figure)

    def test_colorbar_axes_are_skipped(self, tmp_output_dir):
        cfg = _cfg(grid=3)
        figure = plt.figure()
        ax = figure.add_subplot(1, 1, 1)
        mappable = ax.imshow(np.random.rand(4, 4))
        cbar = figure.colorbar(mappable, ax=ax)

        _decorate(figure, cfg)

        # The colorbar's own axes must stay undecorated.
        assert len(cbar.ax.lines) == 0
        plt.close(figure)

    def test_geoaxes_uses_gridlines_without_raising(self, tmp_output_dir):
        # Map axes route through cartopy's graticule instead of axvline/axhline.
        cfg = _cfg(grid=3)
        figure = plt.figure()
        ax = figure.add_subplot(1, 1, 1, projection=ccrs.PlateCarree())
        ax.set_extent([-75, -68, -37, -32], crs=ccrs.PlateCarree())

        _decorate(figure, cfg)  # must not raise

        assert len(ax.lines) == 0  # drawn as gridlines, not plain lines
        plt.close(figure)

    def test_no_config_is_a_no_op(self, tmp_output_dir):
        cfg = _cfg()
        figure = plt.figure()
        ax = figure.add_subplot(1, 1, 1)

        _decorate(figure, cfg)

        assert len(ax.lines) == 0
        plt.close(figure)
