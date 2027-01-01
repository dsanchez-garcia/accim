"""The figures of the results of ACCIM parametric and optimisation workflows.

This module has the methods that draw the tables of results of a study (``plot_parametric_...``,
``plot_pareto_front``...), and the helpers that they share: filtering the tables, normalizing the
energy outputs, resolving the order of the subplots and naming the files of the figures. The figures
of the hourly results are in ``hourly_plotting``.

Usage
-----
Call the methods ``plot_...`` of a ``ParametricSimulation`` or an ``OptimisationSimulation`` with results.

Examples
--------
sim.plot_parametric_scatter(x='custom_slope', y='Electricity:HVAC')
"""

import os
import re
import warnings
from typing import Literal, Optional
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import matplotlib.cm as cm
from matplotlib.colors import Normalize, to_hex, to_rgb
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
from matplotlib.ticker import MaxNLocator
import seaborn as sns
from accim.data.postprocessing import figure_texts
from accim.parametric_and_optimisation import params_dicts
from accim.parametric_and_optimisation._pareto import valid_rows
from accim.parametric_and_optimisation.utils import (
    apply_data_filter, first_column_with, names_in_the_results, resolve_subplot_orders,
)
from accim.parametric_and_optimisation.analysis import AnalysisMixin, _floor_areas_of_rows
from accim.parametric_and_optimisation.hourly_plotting import (
    GROUP_COLOURS, GROUP_DASHES, GROUP_HATCHES, GROUP_MARKERS, HourlyPlottingMixin, _distinct_colours, _group_colours)


def _levels(values: pd.Series) -> list:
    """Values of a categorical variable in the order of seaborn: its categories, or sorted if they are numbers."""
    if isinstance(values.dtype, pd.CategoricalDtype):
        return list(values.cat.categories)
    levels = [v for v in pd.unique(values) if pd.notna(v)]
    return sorted(levels) if pd.api.types.is_numeric_dtype(values) else levels


def _level_colours(levels: list, palette=None) -> dict:
    """``{level: colour}`` for seaborn: those of ``palette`` (``_group_colours`` if None), without repeating any.

    A list of the user with as many colours as levels is taken as it is; a shorter one is completed with others.
    """
    if isinstance(palette, dict):
        return palette
    n = len(levels)
    if palette is None:
        colours = _group_colours(n)
    elif isinstance(palette, (list, tuple)) and len(palette) < n:
        colours = _distinct_colours(n, base=[*palette, *GROUP_COLOURS])
    else:
        colours = sns.color_palette(palette, n)
        if isinstance(palette, str) and len({to_hex(c) for c in colours}) < n:
            colours = _distinct_colours(n, base=colours)
    return dict(zip(levels, colours))


def _groups(values: pd.Series) -> list:
    """The values of a column that gives groups, if it has two or more; none if they are numbers, which have a scale.

    As seaborn does, a column with only the numbers 0 and 1 gives two groups.
    """
    values = values.dropna().infer_objects()
    numbers = pd.api.types.is_numeric_dtype(values) and not pd.api.types.is_bool_dtype(values)
    levels = [] if numbers and not values.isin([0, 1]).all() else _levels(values)
    return levels if len(levels) > 1 else []


def _hue_groups(kws: dict) -> list:
    """The groups that the arguments of ``_same_in_all_facets`` give to seaborn: none if hue is a scale or one group."""
    return kws['hue_order'] if isinstance(kws.get('palette'), dict) and len(kws.get('hue_order') or ()) > 1 else []


def _second_cue(levels: list, cues) -> dict:
    """``{level: cue}``: the marker, the dash or the hatch that tells each group apart beside its colour."""
    return {level: cues[k % len(cues)] for (k, level) in enumerate(levels)}


def _line_style(dash: tuple):
    """One of GROUP_DASHES as matplotlib writes it."""
    return (0, dash) if dash else '-'


def _fill_colours(levels: list) -> dict:
    """``{level: colour}`` of the boxes and the violins: with 20 % of white, the dark points are seen on them."""
    return {level: tuple(0.2 + 0.8 * part for part in to_rgb(colour))
            for (level, colour) in _level_colours(levels).items()}


def _side_by_side(df: pd.DataFrame, hue: Optional[str], *places) -> bool:
    """Whether the boxes or the violins of the groups of ``hue`` go side by side: only if a tick of a subplot has several
    of them, so not if the groups are those of the axis or of the subplots.

    It is what seaborn chooses for the boxes, but not for the points that are drawn on them.

    :param places: The columns of the axis, the rows and the columns of subplots.
    """
    places = [place for place in dict.fromkeys(places) if place]
    if not hue or hue in places:
        return False
    return bool(df[[*places, hue]].dropna().drop_duplicates().duplicated(places).any())


def _catplot(**kws):
    """``seaborn.catplot``, whose legend can have names as long as those of the models.

    seaborn draws the legend inside the axes first, gives them the room that it leaves, and then takes it out to the
    right (``legend_out``). A name wider than the axes, in a legend that matplotlib had put at their right side, left
    them no room, and seaborn stopped with 'left cannot be >= right'. At their left side, it only takes the room of the
    right, which seaborn sets again. (That layout is not the one of the figure: ``_set_grid_suptitle`` makes it at the
    end.)
    """
    with plt.rc_context({'legend.loc': 'upper left'}), warnings.catch_warnings():
        warnings.filterwarnings('ignore', message='Tight layout not applied')
        return sns.catplot(**kws)


def _set_grid_size(g, figsize: Optional[tuple]) -> None:
    """Give the figure of a grid of seaborn the size asked for (None: its own), with the legend out of the subplots.

    seaborn keeps for the legend at their right the part of the width that it takes in the figure of its own size, which
    is not enough in a narrower one: the legend was drawn over the subplots. It has now the room that it needs; one that
    takes more than a half of the width goes at the right of the figure (the image, which has all that is drawn, is
    wider).
    """
    if figsize is None:
        return
    g.fig.set_size_inches(figsize)
    if g.legend is None or g.legend not in g.fig.legends:  # (inside the first subplot)
        return
    part = g.legend.get_window_extent().width / g.fig.bbox.width
    if part > 0.5:
        g.legend.set_bbox_to_anchor((1.01 + part, 0.5))
        g._tight_layout_rect[2] = 1
    elif part > 1 - g._tight_layout_rect[2]:
        g._tight_layout_rect[2] = 0.99 - part


def _legend_keys(legend) -> list:
    """The keys of a legend; none without it. Before matplotlib 3.7, the attribute was legendHandles."""
    return list(getattr(legend, 'legend_handles', None) or getattr(legend, 'legendHandles', None) or [])


def _colour_the_keys(g, colours: dict) -> None:
    """Give their colours to the keys of the legend of a grid of seaborn, which are in the order of ``colours``: seaborn
    looks for them by the name of their group, and those that it does not find are blank. They are those of the groups
    that are numbers and, since matplotlib leaves them out of the legends, those of the names that begin with ``_``.
    """
    for (colour, key) in zip(colours.values(), _legend_keys(g.legend)):
        if key.get_alpha() == 0:
            key.set(alpha=None, facecolor=colour, edgecolor='0.3', linewidth=1)  # (the edge is near that of seaborn)


def _name_the_groups(g, kws: dict) -> None:
    """Give the groups of an hourly figure the names with which its legend has all of them as they are
    (:func:`accim.data.postprocessing.figure_texts.legend_label`). Those of the subplots stay: their titles name them.

    :param g: The grid of seaborn, before its subplots are drawn.
    :param kws: The arguments of the function that draws them, which are changed.
    """
    hue = kws.get('hue')
    if np.ndim(hue) or hue not in g.data.columns or hue in (g._row_var, g._col_var):
        return
    names = {name: figure_texts.legend_label(name) for name in pd.unique(g.data[hue]) if isinstance(name, str)}
    if all(name == label for (name, label) in names.items()):
        return
    g.data = g.data.assign(**{hue: g.data[hue].map(lambda name: names.get(name, name))})
    for key in ('hue_order', 'style_order'):
        if kws.get(key) is not None:
            kws[key] = [names.get(name, name) for name in kws[key]]
    for key in ('palette', 'markers', 'dashes'):
        if isinstance(kws.get(key), dict):
            kws[key] = {names.get(name, name): look for (name, look) in kws[key].items()}


def _hatch_the_groups(g, colours: dict) -> None:
    """Give the boxes or the violins of each group of a grid of seaborn, and its key in the legend, the hatch of the
    group.

    The artists have no name: their group is that of their colour (the boxes of a boxen plot have several, one of them
    that of the group, rounded).
    """
    of_groups = np.array([to_rgb(colour) for colour in colours.values()])
    of_axes = [artist for ax in g.axes.flat for artist in [*ax.patches, *ax.collections]]
    for artist in [*of_axes, *_legend_keys(g.legend)]:
        faces = np.atleast_2d(artist.get_facecolor())
        if not faces.size:
            continue
        distance = np.abs(faces[:, None, :3] - of_groups[None]).max(axis=2)
        if distance.min() < 0.01:
            artist.set_hatch(GROUP_HATCHES[distance.min(axis=0).argmin() % len(GROUP_HATCHES)] or None)
            if hasattr(artist, 'set_hatch_linewidth'):  # (matplotlib 3.10; before it, that of _THIN_HATCHES when saved)
                artist.set_hatch_linewidth(_THIN_HATCHES['hatch.linewidth'])


def _density_looks(df: pd.DataFrame, hue: str) -> dict:
    """``{group: (colour, dash)}`` for the densities of the groups: numbers have the scale of seaborn, and no dash."""
    kws = _same_in_all_facets(df, {'hue': hue})
    if 'palette' in kws:
        dashes = _second_cue(_hue_groups(kws), GROUP_DASHES)
        return {level: (colour, dashes.get(level)) for (level, colour) in kws['palette'].items()}
    levels = _levels(df[hue])
    colours = sns.color_palette('ch:', as_cmap=True)(Normalize(*kws['hue_norm'])(levels)) if levels else []
    return {level: (tuple(colour), None) for (level, colour) in zip(levels, colours)}


def _draw_group_densities(ax, df: pd.DataFrame, x: str, y: str, hue: str, looks: dict, levels, fill: bool,
                          alpha: float) -> dict:
    """Draw the density of each group with its colour and its dash: that of its contours or, if they are filled, that of
    the outline around them. The simulations of a group without a density are drawn as points.

    seaborn draws nothing for a group whose simulations are fewer than three or are in a line (all with the same energy,
    for example): the legend had its name, and the figure nothing.

    :return: ``{group: why it has no density}``
    """
    markers = _second_cue(list(looks), GROUP_MARKERS)
    as_points = {}
    for (level, (colour, dash)) in looks.items():
        of_group = df[df[hue] == level].dropna(subset=[x, y])
        if of_group.empty:
            continue
        kws = dict(data=of_group, x=x, y=y, ax=ax, warn_singular=False)
        look = dict(fill=True) if fill else dict(linestyles=[_line_style(dash)])
        (n_artists, why) = (len(ax.collections), f"{len(of_group)} simulation{'s' if len(of_group) > 1 else ''}")
        if len(of_group) > 2:
            try:
                sns.kdeplot(**kws, **look, color=colour, levels=levels, alpha=alpha)
                if fill and dash is not None:
                    lowest = 0.05 if np.ndim(levels) == 0 else min(levels)  # (that of seaborn for a number of levels)
                    sns.kdeplot(**kws, color='0.15', levels=[lowest], linestyles=[_line_style(dash)], linewidths=1.2)
            except Exception as error:
                why = str(error)
        if len(ax.collections) == n_artists:
            ax.scatter(of_group[x], of_group[y], color=[colour], marker=markers[level], edgecolor='0.15',
                       linewidths=0.6, s=26, zorder=3)
            as_points[level] = why
    return as_points


def _legend_at_the_right(fig, *keys, **kws) -> None:
    """Draw the legend of a figure at the right of its layout (after ``tight_layout``): it hides nothing of the axes nor
    takes their room, whatever the length of its names, and the image, which has all that is drawn, is wider."""
    right = max(1, fig.get_tightbbox().x1 / fig.get_figwidth())  # (the names of the metrics of a small radar go beyond)
    fig.legend(*keys, loc='center left', bbox_to_anchor=(right, 0.5), frameon=False, **kws)


def _density_legend(fig, hue: str, looks: dict, fill: bool, as_points) -> None:
    """The legend of the densities of the groups; the key of those that have points in some subplot has one too."""
    markers = _second_cue(list(looks), GROUP_MARKERS)
    keys = []
    for (level, (colour, dash)) in looks.items():
        style = _line_style(dash)
        key = (Patch(facecolor=colour, edgecolor='none' if dash is None else '0.15', linestyle=style) if fill
               else Line2D([], [], color=colour, linestyle=style))
        point = Line2D([], [], color=colour, marker=markers[level], markeredgecolor='0.15', markeredgewidth=0.6,
                       markersize=5, linestyle='')
        keys.append((key, point) if level in as_points else key)
    if keys:
        _legend_at_the_right(fig, keys, [str(level) for level in looks], title=hue)


def _same_in_all_facets(df: pd.DataFrame, kws: dict) -> dict:
    """Arguments that give each value of hue, style and size the same aspect in all the facets of a figure.

    A function of seaborn that draws a facet only has the data of that facet: without these arguments, the first
    group that each facet has takes the first colour, and the legend is that of the last facet that has the group.
    """
    out = {}
    (hue, style, size) = (kws.get(name) if np.ndim(kws.get(name)) == 0 else None for name in ('hue', 'style', 'size'))
    palette = kws.get('palette')
    if hue in df.columns and 'hue_norm' not in kws:
        if pd.api.types.is_numeric_dtype(df[hue]) and not pd.api.types.is_bool_dtype(df[hue]) and (
                palette is None or isinstance(palette, str) and palette not in sns.palettes.QUAL_PALETTES):
            if kws.get('hue_order') is None:
                out['hue_norm'] = (df[hue].min(), df[hue].max())
        else:
            out['hue_order'] = _levels(df[hue]) if kws.get('hue_order') is None else list(kws['hue_order'])
            out['palette'] = _level_colours(out['hue_order'], palette)
    if style in df.columns and 'style_order' not in kws:
        out['style_order'] = _levels(df[style])
    if size in df.columns and 'size_order' not in kws and 'size_norm' not in kws:
        if pd.api.types.is_numeric_dtype(df[size]):
            out['size_norm'] = (df[size].min(), df[size].max())
        else:
            out['size_order'] = _levels(df[size])
    return out


#: The lines of the hatches of the groups: thinner than those of matplotlib, not to hide the points over them
_THIN_HATCHES = {'hatch.linewidth': 0.6}

# The dominated solutions of an optimisation: a grey that is seen on white (3.3 to 1), smaller than the front, under it
# and without its black edge. The white edge tells apart those of a dense cloud.
_DOMINATED_COLOUR = '#868e96'
_DOMINATED_POINTS = dict(c=_DOMINATED_COLOUR, s=20, edgecolors='white', linewidths=0.4, zorder=1)


def _colour_range(low: float, high: float) -> tuple:
    """Lowest and highest value of a colour scale: that of a single value is opened by 10 % at each side of it."""
    margin = 0 if low != high else 0.1 * abs(low) or 0.1
    return low - margin, high + margin


def _contour_levels(low: float, high: float, number: int) -> list:
    """The levels that matplotlib chooses for ``number`` contours between two values: round numbers around them."""
    (low, high) = _colour_range(low, high)
    levels = MaxNLocator(number + 1, min_n_ticks=1).tick_values(low, high)
    (first, last) = (np.searchsorted(levels, low, side='right') - 1, np.searchsorted(levels, high, side='left') + 1)
    inside = levels[max(first, 0):last]
    return list(inside if len(inside) > 2 else levels)


class PlottingMixin(HourlyPlottingMixin):
    """Shared plotting helpers used by simulation classes.
    
        The mixin centralizes dataframe selection/filtering, filename resolution,
        and subplot-order utilities so higher-level plotting methods stay concise.
        It inherits the hourly analysis and plotting methods of
        :class:`accim.parametric_and_optimisation.hourly_plotting.HourlyPlottingMixin`
        (``compute_hourly_indicators``, ``plot_comfort_screening``,
        ``plot_hourly_heatmaps``, ``plot_hourly_period``,
        ``plot_hourly_binned_response``, ``plot_load_duration_curves``,
        ``plot_adaptive_comfort_chart``, ``plot_hourly_scatter_matrix``,
        ``plot_results_scatter_matrix`` and ``plot_monthly_distributions``).
    
    Usage
    -----
    Use `PlottingMixin` within ACCIM parametric and optimisation workflows.
    
    Examples
    --------
    obj = PlottingMixin()
    """

    @staticmethod
    def _safe_plot_token(value: str) -> str:
        """Convert arbitrary values into filename-safe tokens.

        Parameters
        ----------
        value : str
            Raw value to sanitize.

        Returns
        -------
        str
            Safe token containing only letters, digits, `_`, `-`, and `.`.

        Usage
        -----
        Internal helper for deterministic plot filenames and placeholders.

        Examples
        --------
        token = PlottingMixin._safe_plot_token('Sydney 2024.epw')
        """
        token = re.sub(r'[^A-Za-z0-9_.-]+', '_', str(value).strip())
        return token.strip('_') or 'unknown'

    @staticmethod
    def _summarise_placeholder_values(values: list) -> str:
        """Summarize multiple placeholder values into one compact token.

        Parameters
        ----------
        values : list
            Distinct candidate values from a dataframe column.

        Returns
        -------
        str
            Concise token suitable for filename placeholders.

        Usage
        -----
        Used when one placeholder must represent multiple filtered categories.

        Examples
        --------
        label = PlottingMixin._summarise_placeholder_values(['Seville', 'Sydney'])
        """
        tokens = []
        for value in values:
            token = PlottingMixin._safe_plot_token(value)
            if token not in tokens:
                tokens.append(token)

        if len(tokens) == 0:
            return 'na'
        if len(tokens) <= 4:
            return '_'.join(tokens)
        return '_'.join(tokens[:4]) + f'_plus{len(tokens) - 4}'

    def _get_mapping_placeholder_columns(self, df: pd.DataFrame) -> list:
        """Collect dataframe columns eligible as mapping-based placeholders.

        Parameters
        ----------
        df : pd.DataFrame
            Filtered dataframe used to resolve available placeholders.

        Returns
        -------
        list
            Ordered placeholder column names found in `df`.

        Usage
        -----
        Internal helper used by filename-template context generation.

        Examples
        --------
        cols = self._get_mapping_placeholder_columns(df)
        """
        df_attrs = getattr(df, 'attrs', {}) if hasattr(df, 'attrs') else {}

        epw_rules = {}
        idf_rules = {}

        for rules in [
            getattr(self, 'epw_mapping_rules', None),
            df_attrs.get('epw_mapping_rules') if isinstance(df_attrs, dict) else None,
        ]:
            if isinstance(rules, dict):
                epw_rules.update(rules)

        for rules in [
            getattr(self, 'idf_mapping_rules', None),
            df_attrs.get('idf_mapping_rules') if isinstance(df_attrs, dict) else None,
        ]:
            if isinstance(rules, dict):
                idf_rules.update(rules)

        epw_categories = [str(category) for category in epw_rules.keys()]
        idf_categories = [str(category) for category in idf_rules.keys()]
        collisions = set(epw_categories) & set(idf_categories)

        candidates = []
        for category in epw_categories:
            collision_safe_name = f'epw_{category}' if category in collisions else category
            candidates.append(collision_safe_name)
            candidates.append(category)
        candidates.extend(idf_categories)

        available_columns = {str(col) for col in df.columns}
        placeholder_columns = []
        seen = set()
        for column_name in candidates:
            if column_name in available_columns and column_name not in seen:
                placeholder_columns.append(column_name)
                seen.add(column_name)

        return placeholder_columns

    def _build_filename_template_context(
            self,
            df: Optional[pd.DataFrame] = None,
            extra_context: Optional[dict] = None,
    ) -> dict:
        """Build a sanitized context dictionary for filename templates.

        Parameters
        ----------
        df : Optional[pd.DataFrame]
            Optional dataframe used to infer mapping-category placeholders.
        extra_context : Optional[dict]
            Extra key/value pairs injected into template context.

        Returns
        -------
        dict
            Placeholder dictionary safe for `str.format` rendering.

        Usage
        -----
        Called before resolving plot output filenames from templates.

        Examples
        --------
        ctx = self._build_filename_template_context(df=df, extra_context={'plot': 'pareto'})
        """
        context = {}
        for (key, value) in (extra_context or {}).items():
            context[str(key)] = self._safe_plot_token(value)

        if df is None:
            return context

        for column_name in self._get_mapping_placeholder_columns(df=df):
            unique_values = list(pd.unique(df[column_name].dropna()))
            context[column_name] = self._summarise_placeholder_values(unique_values)

        return context

    def _resolve_output_filename(
            self,
            out_dir: str,
            default_filename: str,
            filename_template: Optional[str] = None,
            template_context: Optional[dict] = None,
            context: str = 'plot',
    ) -> str:
        """Resolve final output path from default name or filename template.

        Parameters
        ----------
        out_dir : str
            Base output directory.
        default_filename : str
            Fallback filename when no template is provided.
        filename_template : Optional[str]
            Optional `str.format` template for output naming.
        template_context : Optional[dict]
            Context values used to render `filename_template`.
        context : str
            Label used in error messages.

        Returns
        -------
        str
            Resolved output file path.

        Usage
        -----
        Internal helper used by all plot save operations.

        Examples
        --------
        path = self._resolve_output_filename('plots', 'default.png', '{plot}_{epw}.png', {'plot': 'pf', 'epw': 'sev'})
        """
        filename = default_filename
        if filename_template is not None:
            template = str(filename_template).strip()
            if len(template) == 0:
                raise ValueError(f'{context}: filename_template cannot be empty.')

            try:
                filename = template.format(**(template_context or {}))
            except KeyError as err:
                missing_key = str(err).strip("'")
                available_placeholders = sorted((template_context or {}).keys())
                raise ValueError(
                    f"{context}: filename_template uses unknown placeholder '{missing_key}'. "
                    f'Available placeholders: {available_placeholders}'
                ) from err
            except Exception as err:
                raise ValueError(f'{context}: invalid filename_template. {err}') from err

            filename = str(filename).strip()
            if len(filename) == 0:
                raise ValueError(f'{context}: filename_template rendered an empty filename.')
            if not filename.lower().endswith('.png'):
                filename = f'{filename}.png'

        return os.path.join(out_dir, filename)

    @staticmethod
    def _ensure_unique_output_path(output_path: str, seen_output_paths: set, context: str) -> None:
        """Validate that a generated output path is unique in current run.

        Parameters
        ----------
        output_path : str
            Candidate output path.
        seen_output_paths : set
            Set of already-resolved normalized paths.
        context : str
            Label used in raised error messages.

        Returns
        -------
        None
            Adds path to `seen_output_paths` or raises on duplicate.

        Usage
        -----
        Used by plotting methods that save one file per subgroup.

        Examples
        --------
        PlottingMixin._ensure_unique_output_path(path, seen, 'plot_pareto_front')
        """
        normalised_path = os.path.normcase(os.path.abspath(output_path))
        if normalised_path in seen_output_paths:
            raise ValueError(
                f"{context}: filename_template produced duplicate output path '{output_path}'. "
                "Include placeholders that vary per generated figure (for example: {epw_tag}, {y_var})."
            )
        seen_output_paths.add(normalised_path)

    @staticmethod
    def _is_energy_like_column(column_name: str) -> bool:
        """Identify energy columns: by their unit, or by their name when they have none.

        Those that ``AnalysisMixin.normalize_outputs`` converts to kWh/m2 (see
        ``AnalysisMixin._is_energy_column``: in J, by their unit in square brackets or by the words of
        their name), and those that it has converted. Until 2026-12-29 the figures had a rule of
        their own, which took the setpoints, the rates and the hours of heating or cooling for energy.

        Parameters
        ----------
        column_name : str
            Column label to evaluate.

        Returns
        -------
        bool
            `True` when the column appears energy-like.

        Usage
        -----
        Internal helper used before unit conversion/normalization.

        Examples
        --------
        ok = PlottingMixin._is_energy_like_column('Heating:Electricity [J](Annual)')
        """
        return (PlottingMixin._is_normalised_name(column_name)
                or AnalysisMixin._is_energy_column(column_name))

    @staticmethod
    def _is_normalised_name(column_name: str) -> bool:
        """Whether a column has one of the names that ``AnalysisMixin.normalize_outputs`` gives to the energy in kWh/m2.

        Parameters
        ----------
        column_name : str
            Column label to evaluate.

        Returns
        -------
        bool
            `True` for 'Heating:Electricity_kWh/m2' and 'Heating:Electricity [kWh/m2](Hourly)'.

        Usage
        -----
        Internal helper: the state of the normalisation is not in the files of the results, and the names are.

        Examples
        --------
        PlottingMixin._is_normalised_name('Heating:Electricity_kWh/m2')
        """
        return '[kWh/m2]' in str(column_name) or str(column_name).endswith('_kWh/m2')

    @staticmethod
    def _per_m2_divisors(df: pd.DataFrame, area_attr, base_divisor: float, table_name: str):
        """``base_divisor`` times the floor area of the IDF of each row of ``df``.

        A ValueError explains when the floor areas cannot be applied (an IDF without area, or
        several areas and no 'idf' column); before, those rows were divided by 1 m2 or by the
        area of the first IDF.
        """
        idf_labels = df['idf'] if 'idf' in df.columns else None
        return base_divisor * _floor_areas_of_rows(idf_labels, area_attr, table_name)

    def _get_plot_source_df(self, df_source: str = 'parametric') -> pd.DataFrame:
        """Select and copy the dataframe identified by a source alias.

        Parameters
        ----------
        df_source : str
            Data source alias (`parametric`, `optimisation`, hourly variants).

        Returns
        -------
        pd.DataFrame
            Selected results dataframe copy.

        Usage
        -----
        Internal helper used as first step in plotting pipelines.

        Examples
        --------
        df = self._get_plot_source_df('optimisation')
        """
        source_map = {
            'parametric': 'outputs_param_simulation',
            'optimisation': 'outputs_optimisation',
            'parametric_hourly': 'outputs_param_simulation_hourly',
            'optimisation_hourly': 'outputs_optimisation_hourly',
        }
        if df_source not in source_map:
            allowed = ', '.join([f"'{k}'" for k in source_map.keys()])
            raise ValueError(f'df_source must be one of: {allowed}')
        df = getattr(self, source_map[df_source], None)
        if df is None or df.empty:
            raise ValueError(f'No results found for {df_source}. Please run the simulation first.')
        return df.copy()

    @staticmethod
    def _apply_plot_data_filter(
            df: pd.DataFrame,
            data_filter: Optional[dict] = None,
            data_filter_case_sensitive: bool = False,
            data_filter_strict: bool = True,
            data_filter_on_empty: Literal['error', 'warn', 'ignore'] = 'error',
            context: str = 'Plot data filter',
    ) -> tuple[pd.DataFrame, dict]:
        """Apply unified dataframe filtering settings for plotting methods.

        Parameters
        ----------
        df : pd.DataFrame
            Source dataframe to filter.
        data_filter : Optional[dict]
            Column/value filtering definition.
        data_filter_case_sensitive : bool
            Whether string matching should be case-sensitive.
        data_filter_strict : bool
            When `True`, unknown columns/values raise immediately.
        data_filter_on_empty : Literal['error', 'warn', 'ignore']
            Behavior when filtering yields no rows.
        context : str
            Label attached to filter diagnostics.

        Returns
        -------
        tuple[pd.DataFrame, dict]
            Filtered dataframe plus metadata from filter operation.

        Usage
        -----
        Thin wrapper around `apply_data_filter` to standardize options.

        Examples
        --------
        df_f, meta = PlottingMixin._apply_plot_data_filter(df, {'epw': 'Seville'})
        """
        return apply_data_filter(
            df=df,
            data_filter=data_filter,
            case_sensitive=data_filter_case_sensitive,
            strict=data_filter_strict,
            on_empty=data_filter_on_empty,
            context=context,
        )

    def get_filtered_results_table(
            self,
            df_source: str = 'parametric',
            data_filter: Optional[dict] = None,
            columns: Optional[list] = None,
            data_filter_case_sensitive: bool = False,
            data_filter_strict: bool = True,
            data_filter_on_empty: Literal['error', 'warn', 'ignore'] = 'error',
    ) -> pd.DataFrame:
        """Build a filtered results table ready for display or export.
        
        Parameters
        ----------
        df_source : Any
            Input dataframe used by this routine.
        data_filter : Any
            Rows to use: a dict with any of the keys 'include' and 'exclude' ({column: value, list of values or dict
            of operators such as 'between', 'ge' or 'contains'}) and 'query' (one or several expressions of
            DataFrame.query). None (default) uses all.
        columns : Any
            Names of the columns to return, in order; None (default) returns all.
        data_filter_case_sensitive : Any
            If True, the texts of data_filter must match the case of the data (False by default).
        data_filter_strict : Any
            If True (default), a column of data_filter that is not in the data raises a KeyError; if False, it is
            ignored.
        data_filter_on_empty : Any
            What to do if no row is left: 'error' (default, a ValueError), 'warn' (a printed message) or 'ignore'.
        
        Usage
        -----
        Use `PlottingMixin.get_filtered_results_table` within ACCIM parametric and optimisation workflows.
        
        Examples
        --------
        result = self.get_filtered_results_table(df_source=..., data_filter=..., columns=..., ...)
        """
        df = self._get_plot_source_df(df_source=df_source)
        (df, _) = self._apply_plot_data_filter(
            df=df,
            data_filter=data_filter,
            data_filter_case_sensitive=data_filter_case_sensitive,
            data_filter_strict=data_filter_strict,
            data_filter_on_empty=data_filter_on_empty,
            context=f'get_filtered_results_table[{df_source}]',
        )

        if columns is not None:
            missing_cols = [c for c in columns if c not in df.columns]
            if missing_cols:
                raise KeyError(
                    f"Columns from 'columns' not found in dataframe: {missing_cols}. "
                    f'Available columns: {list(df.columns)}'
                )
            df = df[list(columns)].copy()

        return df.reset_index(drop=True)

    def _is_plot_source_normalized(self, df_source: Optional[str]) -> bool:
        """Tell whether `normalize_outputs` already converted the plotted table to kWh/m2.

        Parameters
        ----------
        df_source : Optional[str]
            Table being plotted (for example ``'parametric'`` or ``'optimisation_hourly'``).

        Returns
        -------
        bool
            Normalisation state of that table. Without ``df_source``, or for objects that do not
            keep the state of each table, the global ``outputs_normalized`` flag is used.

        Usage
        -----
        Internal helper of the plotting methods. The global flag is False while any loaded table
        is not normalised, so it cannot tell whether the plotted table is.

        Examples
        --------
        already_per_m2 = self._is_plot_source_normalized('parametric')
        """
        is_df_type_normalized = getattr(self, '_is_df_type_normalized', None)
        if df_source is not None and callable(is_df_type_normalized):
            return bool(is_df_type_normalized(df_source))
        return bool(getattr(self, 'outputs_normalized', False))

    def _is_in_kwh_per_m2(self, column: str, df_source: Optional[str]) -> bool:
        """Whether the values of an energy column are already in kWh/m2.

        Parameters
        ----------
        column : str
            Name of the energy column.
        df_source : Optional[str]
            Table that has it (see ``_is_plot_source_normalized``).

        Returns
        -------
        bool
            What its name says, if it has the unit: a table that ``normalize_outputs`` converted, saved and loaded in
            another session, is still in kWh/m2 (until 2026-12-31 the figures divided it by 3.6e6 again), and a column
            in [J] added to it is not. A name without unit is in the unit of its table.

        Usage
        -----
        Internal helper of ``_plot_units`` and ``_in_plot_unit``.

        Examples
        --------
        self._is_in_kwh_per_m2('Heating:Electricity_kWh/m2', 'parametric')
        """
        return self._is_normalised_name(column) or (
            '[J]' not in str(column) and self._is_plot_source_normalized(df_source))

    def _plot_units(self, df: pd.DataFrame, columns: list, normalize_per_m2: bool, df_source: Optional[str]) -> dict:
        """The unit in which a figure draws each column.

        Parameters
        ----------
        df : pd.DataFrame
            Results to plot.
        columns : list
            Columns to look at; those that ``df`` has not are left out.
        normalize_per_m2 : bool
            Whether the energy in J is drawn in kWh/m2, and not in kWh. It has no effect without floor area, which a
            message says.
        df_source : Optional[str]
            Table that the results come from.

        Returns
        -------
        dict
            ``{column: unit}``, with 'kWh/m2' or 'kWh' for the energy and None for everything else, and for the
            parameters of the study.

        Usage
        -----
        Internal helper; ``_in_plot_unit`` converts the values.

        Examples
        --------
        units = self._plot_units(df, ['Heating:Electricity'], normalize_per_m2=True, df_source='parametric')
        """
        columns = [column for column in dict.fromkeys(columns) if column in df.columns]
        parameters = params_dicts.study_parameter_names(self, df)
        energy = [column for column in columns if column not in parameters and self._is_energy_like_column(column)
                  and pd.api.types.is_numeric_dtype(df[column].infer_objects())]
        in_joules = [column for column in energy if not self._is_in_kwh_per_m2(column, df_source)]
        if normalize_per_m2 and not in_joules and (energy or self._is_plot_source_normalized(df_source)):
            print(f'[!] Warning: the {df_source or "plotted"} outputs are already normalized. '
                  'The argument normalize_per_m2=True will have no effect.')
        elif normalize_per_m2 and not getattr(self, 'building_floor_area', None):
            print('[!] normalize_per_m2 is True but building_floor_area is not set. '
                  'Call set_building_floor_area() first. Falling back to kWh.')
            normalize_per_m2 = False
        return {column: None if column not in energy else 'kWh' if column in in_joules and not normalize_per_m2
                else 'kWh/m2' for column in columns}

    def _in_plot_unit(self, df: pd.DataFrame, column: str, unit: Optional[str], df_source: Optional[str],
                      table_name: str) -> pd.Series:
        """The values of a column in the unit that ``_plot_units`` gives.

        Parameters
        ----------
        df : pd.DataFrame
            Rows to convert, with the 'idf' column if the IDFs have different floor areas.
        column : str
            Column to convert.
        unit : Optional[str]
            'kWh/m2', 'kWh', or None for what is not energy.
        df_source : Optional[str]
            Table that the rows come from.
        table_name : str
            Name of the rows, for the error of an IDF without floor area.

        Returns
        -------
        pd.Series
            Its values, or their conversion if they are in J.

        Usage
        -----
        Internal helper of the figures.

        Examples
        --------
        heating = self._in_plot_unit(df, 'Heating:Electricity', 'kWh', 'optimisation', 'the optimisation results')
        """
        if unit is None:
            return df[column]
        values = df[column].infer_objects()
        if self._is_in_kwh_per_m2(column, df_source):
            return values
        if unit == 'kWh':
            return values / 3600000.0
        return values / self._per_m2_divisors(df, self.building_floor_area, 3600000.0, table_name)

    def _normalise_plot_columns(
            self,
            df: pd.DataFrame,
            columns: list,
            normalize_per_m2: bool = False,
            df_source: Optional[str] = None,
    ) -> tuple[pd.DataFrame, dict]:
        """Normalize selected energy-like columns and report output units.

        Parameters
        ----------
        df : pd.DataFrame
            Dataframe containing plot columns.
        columns : list
            Candidate columns to normalize when energy-like.
        normalize_per_m2 : bool
            Whether values should be converted to per-area basis.
        df_source : Optional[str]
            Table the dataframe comes from; its normalisation state decides whether the
            values of a column without unit in its name are already in kWh/m2.

        Returns
        -------
        tuple[pd.DataFrame, dict]
            Updated dataframe and unit map (`column -> unit or None`).

        Usage
        -----
        Internal helper used by generic scatter/line plot wrappers.

        Examples
        --------
        df_n, unit_map = self._normalise_plot_columns(df, [x, y], normalize_per_m2=True, df_source='parametric')
        """
        units = self._plot_units(df, columns, normalize_per_m2, df_source)
        for (column, unit) in units.items():
            if unit is not None:
                df[column] = self._in_plot_unit(df, column, unit, df_source, 'the plotted results')
        return (df, units)

    def _heating_and_cooling_columns(self, df: pd.DataFrame) -> list:
        """The first column of heating and the first one of cooling, for the methods whose ``y_vars`` is None.

        Parameters
        ----------
        df : pd.DataFrame
            Results to plot.

        Returns
        -------
        list
            Up to two columns: those of energy first; if there is none, another output with 'Heating' or 'Cooling' in
            its name, in any capitals. The parameters of the study are not outputs.

        Usage
        -----
        Internal helper. The first column with 'Heating' in its name may be a setpoint temperature.

        Examples
        --------
        y_vars = self._heating_and_cooling_columns(df)
        """
        parameters = params_dicts.study_parameter_names(self, df)
        outputs = [c for c in df.columns if c not in parameters and pd.api.types.is_numeric_dtype(df[c])]
        energy = [c for c in outputs if self._is_energy_like_column(c)]
        others = [c for c in outputs if c not in energy]
        found = [first_column_with(energy, name) or first_column_with(others, name) for name in ('Heating', 'Cooling')]
        return list(dict.fromkeys(c for c in found if c is not None))

    def _resolve_plot_axis_column(self, requested_name: Optional[str], available_columns: list) -> Optional[str]:
        """Resolve a requested axis/column name against available columns.

        Falls back to the energy-aware fuzzy matcher `_resolve_output_columns`
        (already used by optimisation/Pareto plotting) so callers can keep
        referring to a "logical" output name (for example ``'Electricity:HVAC'``)
        even after :meth:`normalize_outputs` has renamed the column (for
        example to ``'Electricity:HVAC_kWh/m2'``).

        Parameters
        ----------
        requested_name : Optional[str]
            Column name requested by the caller (``x``, ``y``, or an item of
            ``y_vars``). ``None`` is returned unchanged.
        available_columns : list
            Columns actually present in the dataframe about to be plotted.

        Returns
        -------
        Optional[str]
            ``requested_name`` unchanged when it already matches (or cannot be
            resolved); otherwise the resolved column name actually present in
            the dataframe. Validation right after this call still raises a
            clear ``KeyError`` when no match is found at all.

        Usage
        -----
        Internal helper used by `plot_parametric_scatter`, `plot_parametric_ecdf`,
        and `plot_parametric_distributions` before validating required columns.

        Examples
        --------
        x = self._resolve_plot_axis_column(x, list(df.columns))
        """
        if requested_name is None or requested_name in available_columns:
            return requested_name
        if not hasattr(self, '_resolve_output_columns'):
            return requested_name
        try:
            resolved = self._resolve_output_columns([requested_name], available_columns, strict=False)
        except Exception:
            return requested_name
        if len(resolved) == 1 and resolved[0] != requested_name:
            print(
                f"  [info] Resolved plot column '{requested_name}' -> '{resolved[0]}' "
                "(likely renamed by normalize_outputs())."
            )
            return resolved[0]
        return requested_name

    @staticmethod
    def _filter_epw_rows(df: pd.DataFrame, epw_filter=None) -> pd.DataFrame:
        """Filter dataframe rows by EPW substring(s).

        Parameters
        ----------
        df : pd.DataFrame
            Input dataframe that may include an `epw` column.
        epw_filter : Any
            String or iterable of strings used as case-insensitive substrings.

        Returns
        -------
        pd.DataFrame
            Filtered dataframe copy.

        Usage
        -----
        Internal helper for hourly plots that support EPW filtering.

        Examples
        --------
        df_epw = PlottingMixin._filter_epw_rows(df, epw_filter=['Seville', 'Sydney'])
        """
        if epw_filter is None:
            return df.copy()
        if 'epw' not in df.columns:
            raise KeyError("Column 'epw' is required when epw_filter is used.")
        filters = [epw_filter] if isinstance(epw_filter, str) else list(epw_filter)
        filters = [str(f).strip().lower() for f in filters if str(f).strip()]
        if len(filters) == 0:
            return df.copy()
        mask = df['epw'].astype(str).str.lower().apply(lambda x: any((flt in x for flt in filters)))
        return df.loc[mask].copy()

    @staticmethod
    def _find_first_column_contains(columns: list, pattern: str):
        """Find the first column whose name contains the requested pattern.

        Parameters
        ----------
        columns : list
            Candidate column labels.
        pattern : str
            Case-insensitive substring pattern.

        Returns
        -------
        Any
            First matching column value, or `None` when no match exists.

        Usage
        -----
        Used to auto-detect RMOT-like columns for hourly visualizations.

        Examples
        --------
        rmot_col = PlottingMixin._find_first_column_contains(df.columns, 'Running Average')
        """
        if pattern is None:
            return None
        pattern_l = str(pattern).lower()
        for col in columns:
            if pattern_l in str(col).lower():
                return col
        return None

    @staticmethod
    def _collect_subplot_dimension_values(df: pd.DataFrame, row: str = None, col: str = None) -> dict:
        """Collect unique row/col facet values for subplot ordering.

        Parameters
        ----------
        df : pd.DataFrame
            Dataframe used to extract facet levels.
        row : str, optional
            Row facet column name.
        col : str, optional
            Column facet column name.

        Returns
        -------
        dict
            Dictionary with keys `row` and/or `col` and unique values.

        Usage
        -----
        Prepares dimension values for `_resolve_subplot_dimension_orders`.

        Examples
        --------
        dims = PlottingMixin._collect_subplot_dimension_values(df, row='scenario', col='city')
        """
        values = {}
        if row is not None and row in df.columns:
            values['row'] = list(pd.unique(df[row].dropna()))
        if col is not None and col in df.columns:
            values['col'] = list(pd.unique(df[col].dropna()))
        return values

    @staticmethod
    def _resolve_subplot_dimension_orders(
            dimension_values: dict,
            subplot_order_mode: Literal['auto', 'alphabetical', 'ascending', 'descending', 'custom'] = 'auto',
            subplot_order_custom: Optional[dict] = None,
            subplot_order_case_sensitive: bool = False,
            context: str = 'Subplot ordering',
    ) -> dict:
        """Resolve subplot row/col order according to configured ordering mode.

        Parameters
        ----------
        dimension_values : dict
            Available facet values by dimension (`row`, `col`).
        subplot_order_mode : Literal['auto', 'alphabetical', 'ascending', 'descending', 'custom']
            Ordering strategy.
        subplot_order_custom : Optional[dict]
            Explicit custom order values when mode is `custom`.
        subplot_order_case_sensitive : bool
            Whether textual order resolution should be case-sensitive.
        context : str
            Label used in error messages.

        Returns
        -------
        dict
            Resolved row/col orders; returns `{}` when mode is `auto`.

        Usage
        -----
        Shared helper for all faceted plotting APIs.

        Examples
        --------
        orders = PlottingMixin._resolve_subplot_dimension_orders({'col': ['b', 'a']}, subplot_order_mode='alphabetical')
        """
        resolved_orders = resolve_subplot_orders(
            dimension_values=dimension_values,
            mode=subplot_order_mode,
            custom=subplot_order_custom,
            case_sensitive=subplot_order_case_sensitive,
            context=context,
        )
        if subplot_order_mode == 'auto':
            return {}
        return resolved_orders

    @staticmethod
    def _ignore_missing_facet_columns(df: pd.DataFrame, context: str, **dimensions) -> list:
        """Replace with None the facet and hue columns that are not in the plotted data.

        Parameters
        ----------
        df : pd.DataFrame
            Data about to be plotted.
        context : str
            Name of the plotting method, used in the message.
        **dimensions
            Column requested for each dimension, for example ``row='comfort_mode'``.

        Returns
        -------
        list
            The columns in the order of ``dimensions``, with None for those not in ``df``.
            A message names the ignored columns.

        Usage
        -----
        Internal helper of the hourly plots, which used to drop these columns silently.

        Examples
        --------
        (row, col, hue) = self._ignore_missing_facet_columns(df, 'plot_hourly_scatter', row=row, col=col, hue=hue)
        """
        resolved = []
        ignored = []
        for (dimension, column) in dimensions.items():
            if column is not None and column not in df.columns:
                ignored.append(f'{dimension}={column!r}')
                column = None
            resolved.append(column)
        if ignored:
            print(f"[!] {context}: {', '.join(ignored)} ignored, not found in the plotted data.")
        return resolved

    @staticmethod
    def _set_grid_suptitle(g, title: str, fontsize: float) -> None:
        """Add a suptitle to a seaborn grid, with room for it above the facet titles.

        Parameters
        ----------
        g : seaborn.FacetGrid
            Grid that receives the title.
        title : str
            Text of the suptitle.
        fontsize : float
            Font size of the suptitle.

        Usage
        -----
        Internal helper of the faceted plots. A fixed ``subplots_adjust(top=0.9)`` left too little
        room in short figures, where the suptitle overlapped the facet titles; ``tight_layout``
        reserves the height that the suptitle needs, and seaborn keeps the room of its legend.

        Examples
        --------
        self._set_grid_suptitle(g, 'Scatter Plot (Parametric)', fontsize=13)
        """
        g.fig.suptitle(title, fontsize=fontsize)
        g.tight_layout()

    def prepare_hourly_long_df(
            self,
            df_source: str = 'parametric_hourly',
            id_vars: list = None,
            value_vars: list = None,
            value_tokens: list = None,
            epw_filter=None,
            rmot_pattern: str = 'Running Average',
            drop_constant_columns: bool = True,
            drop_hour_column: bool = True,
            datetime_col: str = 'datetime',
            categorical_orders: dict = None,
            variable_col: str = 'variable',
            value_col: str = 'value',
            data_filter: Optional[dict] = None,
            data_filter_case_sensitive: bool = False,
            data_filter_strict: bool = True,
            data_filter_on_empty: Literal['error', 'warn', 'ignore'] = 'error',
            extra_id_vars: Optional[list] = None,
    ) -> pd.DataFrame:
        """Prepares an hourly dataframe for plotting by applying filters and a melt
        transformation into long format.
        
        This method is designed to replace repetitive notebook preprocessing code.
        
        Parameters
        ----------
        df_source : Any
            Input dataframe used by this routine.
        id_vars : Any
            Columns kept as identifiers. By default, the datetime column, the parameters
            of the custom model (``custom_slope``, ``custom_intercept``), ``epw`` and the running
            mean outdoor temperature, when they are in the hourly results.
        extra_id_vars : Optional[list]
            Columns kept as identifiers in addition to ``id_vars`` (or its default), when
            they are in the hourly results, for example the facet columns of a plot.
        value_vars : Any
            Hourly columns to put in the long table; None (default) chooses them with value_tokens.
        value_tokens : Any
            Texts of which the names of the hourly columns must have one, without regard to case; None takes the
            operative temperature, the setpoints and the PMV.
        epw_filter : Any
            Text or list of texts: only the rows whose EPW name has one of them, without regard to case. None
            (default) takes all.
        rmot_pattern : Any
            Text in the name of the column of the running mean outdoor temperature, kept as an identifier ('Running
            Average' by default).
        drop_constant_columns : Any
            If True (default), the columns with only one value are left out, except those of id_vars and value_vars.
        drop_hour_column : Any
            If True (default), the column 'hour' is left out, unless it is in id_vars.
        datetime_col : Any
            Name of the column with the date and hour ('datetime' by default).
        categorical_orders : Any
            Dict {column: values in order}, for the columns whose values must keep an order; the values that it leaves
            out go last.
        variable_col : Any
            Name of the column of the long table with the names of the hourly columns ('variable' by default).
        value_col : Any
            Name of the column of the long table with the values ('value' by default).
        data_filter : Any
            Rows to use: a dict with any of the keys 'include' and 'exclude' ({column: value, list of values or dict
            of operators such as 'between', 'ge' or 'contains'}) and 'query' (one or several expressions of
            DataFrame.query). None (default) uses all.
        data_filter_case_sensitive : Any
            If True, the texts of data_filter must match the case of the data (False by default).
        data_filter_strict : Any
            If True (default), a column of data_filter that is not in the data raises a KeyError; if False, it is
            ignored.
        data_filter_on_empty : Any
            What to do if no row is left: 'error' (default, a ValueError), 'warn' (a printed message) or 'ignore'.
        
        Usage
        -----
        Use `PlottingMixin.prepare_hourly_long_df` within ACCIM parametric and optimisation workflows.
        
        Examples
        --------
        result = self.prepare_hourly_long_df(df_source=..., id_vars=..., value_vars=..., ...)
        """
        df = self._get_plot_source_df(df_source=df_source)
        df = self._filter_epw_rows(df=df, epw_filter=epw_filter)
        (df, _) = self._apply_plot_data_filter(
            df=df,
            data_filter=data_filter,
            data_filter_case_sensitive=data_filter_case_sensitive,
            data_filter_strict=data_filter_strict,
            data_filter_on_empty=data_filter_on_empty,
            context=f'prepare_hourly_long_df[{df_source}]',
        )

        if df.empty:
            raise ValueError('No hourly rows available after applying filters.')

        if datetime_col in df.columns:
            df[datetime_col] = pd.to_datetime(df[datetime_col], errors='coerce')

        rmot_col = self._find_first_column_contains(columns=list(df.columns), pattern=rmot_pattern)

        if id_vars is None:
            default_id_vars = [datetime_col, 'custom_slope', 'custom_intercept', 'epw']
            if rmot_col is not None:
                default_id_vars.append(rmot_col)
            id_vars = [c for c in default_id_vars if c in df.columns]
        else:
            missing_id = [c for c in id_vars if c not in df.columns]
            if missing_id:
                raise KeyError(f'Missing id_vars columns in hourly dataframe: {missing_id}')
        extra_id_vars = [
            c for c in (extra_id_vars or [])
            if c is not None and c in df.columns and c not in id_vars and c not in (value_vars or [])
        ]
        id_vars = list(id_vars) + list(dict.fromkeys(extra_id_vars))

        if drop_hour_column and 'hour' in df.columns and 'hour' not in id_vars:
            df = df.drop(columns=['hour'])

        if drop_constant_columns:
            protected = set(id_vars)
            if value_vars is not None:
                protected.update(value_vars)
            cols_to_drop = [
                c for c in df.columns
                if c not in protected and df[c].nunique(dropna=False) <= 1
            ]
            if len(cols_to_drop) > 0:
                df = df.drop(columns=cols_to_drop)

        if categorical_orders is not None:
            for (cat_col, cat_order) in categorical_orders.items():
                if cat_col in df.columns:
                    cat_order = list(cat_order)
                    cat_order += [v for v in pd.unique(df[cat_col].dropna()) if v not in cat_order]
                    df[cat_col] = pd.Categorical(df[cat_col], categories=cat_order, ordered=True)

        if value_vars is None:
            if value_tokens is None:
                value_tokens = [
                    'Zone Operative Temperature',
                    'Setpoint Temperature_No Tolerance',
                    'Zone Thermal Comfort Fanger Model PMV',
                ]
            candidate_cols = [c for c in df.columns if c not in id_vars]
            lowered_tokens = [str(token).lower() for token in value_tokens]
            value_vars = [
                c for c in candidate_cols
                if any((token in str(c).lower() for token in lowered_tokens))
            ]
            if len(value_vars) == 0:
                value_vars = [c for c in candidate_cols if pd.api.types.is_numeric_dtype(df[c])]
        else:
            missing_values = [c for c in value_vars if c not in df.columns]
            if missing_values:
                raise KeyError(f'Missing value_vars columns in hourly dataframe: {missing_values}')

        if len(value_vars) == 0:
            raise ValueError('No hourly value columns found for melt(). Use value_vars or value_tokens.')

        df_long = (
            df.melt(
                id_vars=id_vars,
                value_vars=value_vars,
                var_name=variable_col,
                value_name=value_col,
            )
            .dropna(subset=[value_col])
            .reset_index(drop=True)
        )

        if df_long.empty:
            raise ValueError('Hourly long dataframe is empty after melt/dropna.')

        return df_long

    def plot_hourly_scatter(
            self,
            df_long: pd.DataFrame = None,
            df_source: str = 'parametric_hourly',
            x: str = None,
            y: str = 'value',
            hue: str = 'variable',
            row: str = 'custom_slope',
            col: str = 'custom_intercept',
            epw_filter=None,
            id_vars: list = None,
            value_vars: list = None,
            value_tokens: list = None,
            categorical_orders: dict = None,
            rmot_pattern: str = 'Running Average',
            x_label: str = None,
            y_label: str = None,
            out_dir: str = '.',
            filename: str = None,
            height: float = 3.2,
            aspect: float = 1.25,
            marker_size: float = 1.0,
            marker_alpha: float = None,
            legend_loc: str = 'upper center',
            legend_bbox_to_anchor: tuple = (0.5, 0),
            facet_kws: dict = None,
            scatter_kws: dict = None,
            subplot_order_mode: Literal['auto', 'alphabetical', 'ascending', 'descending', 'custom'] = 'auto',
            subplot_order_custom: Optional[dict] = None,
            subplot_order_case_sensitive: bool = False,
            data_filter: Optional[dict] = None,
            data_filter_case_sensitive: bool = False,
            data_filter_strict: bool = True,
            data_filter_on_empty: Literal['error', 'warn', 'ignore'] = 'error',
            filename_template: str = None,
    ):
        """Creates faceted hourly scatter plots, using RMOT on x-axis by default.
        
        :param filename: Optional explicit output filename. If provided,
            ``filename_template`` is ignored.
        :param filename_template: Optional output filename pattern using
            ``str.format`` (for example ``'hourly_scatter_{epw_filter}_{x}.png'``).
            Mapping-category placeholders from ``epw_mapping_rules`` and
            ``idf_mapping_rules`` are available when present in the filtered data.
        
        Parameters
        ----------
        df_long : Any
            Input dataframe used by this routine.
        df_source : Any
            Input dataframe used by this routine.
        y : Any
            Column of the long table for the vertical axis ('value' by default).
        hue : Any
            Column whose values give the colours ('variable' by default), or None.
        row : Any
            Column of the subplot rows (default ``'custom_slope'``, a parameter of the custom
            model). A column that is not in the plotted data is ignored with a message.
        col : Any
            Column of the subplot columns (default ``'custom_intercept'``), as ``row``.
        id_vars : Any
            Columns kept as identifiers when the hourly results are stacked (see
            `PlottingMixin.prepare_hourly_long_df`). The ``row``, ``col`` and ``hue``
            columns are kept as well when they are in the hourly results.
        value_vars : Any
            Hourly columns to plot; None chooses them with value_tokens. Not used if df_long is given.
        value_tokens : Any
            Texts of which the names of the hourly columns to plot must have one, without regard to case; None takes
            the operative temperature, the setpoints and the PMV. Not used if df_long is given.
        categorical_orders : Any
            Dict {column: values in order}, for the columns whose values must keep an order. Not used if df_long is
            given.
        rmot_pattern : Any
            Text in the name of the column of the running mean outdoor temperature, used for the horizontal axis if x
            is None ('Running Average' by default).
        x_label : Any
            Label of the horizontal axis; None (default) uses the name of the column.
        y_label : Any
            Label of the vertical axis; None (default) uses the name of the column.
        out_dir : Any
            Path-like value used by this routine.
        height : Any
            Height of each subplot, in inches (3.2 by default).
        aspect : Any
            Width of each subplot divided by its height (1.25 by default).
        marker_size : Any
            Area of the points, as the argument s of matplotlib (1.0 by default). From 9, those of each group of
            ``hue`` have a marker too, beside their colour; the shape of the smaller ones is not seen.
        marker_alpha : Any
            Opacity of the points, from 0 to 1; None (default) leaves that of seaborn.
        legend_loc : Any
            Position of the legend, as in matplotlib ('upper center' by default).
        legend_bbox_to_anchor : Any
            Point of the figure to which the legend is anchored, as in matplotlib ((0.5, 0) by default).
        facet_kws : Any
            Dict of additional arguments for seaborn.FacetGrid, which replace those of this method.
        scatter_kws : Any
            Dict of additional arguments for seaborn.scatterplot, which replace those of this method ({'palette':
            ['black', 'red']}, for instance).
        subplot_order_mode : Any
            Order of the subplots: 'auto' (default, that of the data), 'alphabetical', 'ascending', 'descending'
            (numeric if all the values are numbers) or 'custom' (that of subplot_order_custom).
        subplot_order_custom : Any
            Only with subplot_order_mode='custom': dict with the values in order of 'row' and/or 'col'; the values
            that it leaves out go last.
        subplot_order_case_sensitive : Any
            If True, the case of the texts counts when they are sorted or matched with subplot_order_custom (False by
            default).
        data_filter : Any
            Rows to use: a dict with any of the keys 'include' and 'exclude' ({column: value, list of values or dict
            of operators such as 'between', 'ge' or 'contains'}) and 'query' (one or several expressions of
            DataFrame.query). None (default) uses all.
        data_filter_case_sensitive : Any
            If True, the texts of data_filter must match the case of the data (False by default).
        data_filter_strict : Any
            If True (default), a column of data_filter that is not in the data raises a KeyError; if False, it is
            ignored.
        data_filter_on_empty : Any
            What to do if no row is left: 'error' (default, a ValueError), 'warn' (a printed message) or 'ignore'.
        
        Usage
        -----
        Use `PlottingMixin.plot_hourly_scatter` within ACCIM parametric and optimisation workflows.
        """
        if df_long is None:
            df_plot = self.prepare_hourly_long_df(
                df_source=df_source,
                id_vars=id_vars,
                value_vars=value_vars,
                value_tokens=value_tokens,
                epw_filter=epw_filter,
                categorical_orders=categorical_orders,
                rmot_pattern=rmot_pattern,
                data_filter=data_filter,
                data_filter_case_sensitive=data_filter_case_sensitive,
                data_filter_strict=data_filter_strict,
                data_filter_on_empty=data_filter_on_empty,
                extra_id_vars=[row, col, hue],
            )
        else:
            df_plot = self._filter_epw_rows(df=df_long.copy(), epw_filter=epw_filter)
            (df_plot, _) = self._apply_plot_data_filter(
                df=df_plot,
                data_filter=data_filter,
                data_filter_case_sensitive=data_filter_case_sensitive,
                data_filter_strict=data_filter_strict,
                data_filter_on_empty=data_filter_on_empty,
                context='plot_hourly_scatter[df_long]',
            )

        if df_plot.empty:
            raise ValueError('No rows available for hourly scatter plotting.')

        if x is None:
            x = self._find_first_column_contains(columns=list(df_plot.columns), pattern=rmot_pattern)
            if x is None:
                raise ValueError('x was not provided and no RMOT-like column was found. Pass x explicitly.')

        (row, col, hue) = self._ignore_missing_facet_columns(
            df_plot, 'plot_hourly_scatter', row=row, col=col, hue=hue,
        )

        required_cols = [x, y]
        missing = [c for c in required_cols if c not in df_plot.columns]
        if missing:
            raise KeyError(f'Missing required columns for hourly scatter: {missing}')

        subplot_orders = self._resolve_subplot_dimension_orders(
            dimension_values=self._collect_subplot_dimension_values(df=df_plot, row=row, col=col),
            subplot_order_mode=subplot_order_mode,
            subplot_order_custom=subplot_order_custom,
            subplot_order_case_sensitive=subplot_order_case_sensitive,
            context='plot_hourly_scatter',
        )

        grid_kwargs = {
            'data': df_plot,
            'row': row,
            'col': col,
            'height': height,
            'aspect': aspect,
        }
        if facet_kws is not None:
            grid_kwargs.update(dict(facet_kws))
        if 'row' in subplot_orders:
            grid_kwargs['row_order'] = subplot_orders['row']
        if 'col' in subplot_orders:
            grid_kwargs['col_order'] = subplot_orders['col']
        g = sns.FacetGrid(**grid_kwargs)

        plot_kwargs = {'x': x, 'y': y}
        if hue is not None:
            plot_kwargs['hue'] = hue
        if scatter_kws is not None:
            plot_kwargs.update(dict(scatter_kws))
        if 's' not in plot_kwargs:
            plot_kwargs['s'] = marker_size
        if marker_alpha is not None and 'alpha' not in plot_kwargs:
            plot_kwargs['alpha'] = marker_alpha
        plot_kwargs.update(_same_in_all_facets(df_plot, plot_kwargs))
        groups = _hue_groups(plot_kwargs)
        # s is the area of the points: those smaller than 3 points across have no visible shape. seaborn needs a marker
        # for each value, also for those that a hue_order of the user leaves out.
        if (groups and plot_kwargs['s'] >= 9 and not {'style', 'marker', 'markers'} & set(plot_kwargs)
                and set(_levels(df_plot[plot_kwargs['hue']])) <= set(groups)):
            plot_kwargs.update(style=plot_kwargs['hue'], style_order=groups, markers=_second_cue(groups, GROUP_MARKERS))

        _name_the_groups(g, plot_kwargs)
        g.map_dataframe(sns.scatterplot, **plot_kwargs)
        g.set_axis_labels(x_label or x, y_label or y)

        if hue is not None:
            g.add_legend(loc=legend_loc, bbox_to_anchor=legend_bbox_to_anchor)
            if g._legend is not None and hasattr(g._legend, 'legend_handles'):
                # Their size is a diameter, and s an area: the small points are larger in the legend, up to 8 points
                size = max(4.0, min(plot_kwargs['s'] * 4.0, 8.0), plot_kwargs['s'] ** 0.5)
                for handle in g._legend.legend_handles:
                    if hasattr(handle, 'set_markersize'):
                        handle.set_markersize(size)

        g.figure.tight_layout()

        os.makedirs(out_dir, exist_ok=True)
        if epw_filter is None:
            epw_token = 'all_epw'
        elif isinstance(epw_filter, str):
            epw_token = self._safe_plot_token(epw_filter)
        else:
            epw_token = self._safe_plot_token('_'.join([str(v) for v in epw_filter]))

        if filename is not None and filename_template is not None:
            raise ValueError("plot_hourly_scatter: use either filename or filename_template, not both.")

        if filename is not None:
            output_path = os.path.join(out_dir, filename)
        else:
            filename_context = self._build_filename_template_context(
                df=df_plot,
                extra_context={
                    'plot': 'hourly_scatter',
                    'df_source': df_source,
                    'x': x,
                    'y': y,
                    'row_dim': row or 'none',
                    'col_dim': col or 'none',
                    'hue_dim': hue or 'none',
                    'epw_filter': epw_token,
                },
            )
            output_path = self._resolve_output_filename(
                out_dir=out_dir,
                default_filename=f'plot_hourly_scatter_{self._safe_plot_token(x)}_{epw_token}.png',
                filename_template=filename_template,
                template_context=filename_context,
                context='plot_hourly_scatter',
            )

        os.makedirs(os.path.dirname(output_path), exist_ok=True)
        figure_texts.align_legends(g.figure)
        g.figure.savefig(output_path, dpi=300, bbox_inches='tight')
        g.saved_path = output_path
        print(f'  Hourly scatter plot saved: {output_path}')
        plt.close(g.figure)
        return g

    def plot_hourly_lines(
            self,
            df_long: pd.DataFrame = None,
            df_source: str = 'parametric_hourly',
            x: str = 'datetime',
            y: str = 'value',
            hue: str = 'variable',
            row: str = 'custom_slope',
            col: str = 'custom_intercept',
            epw_filter=None,
            id_vars: list = None,
            value_vars: list = None,
            value_tokens: list = None,
            categorical_orders: dict = None,
            x_label: str = None,
            y_label: str = None,
            estimator='mean',
            errorbar=None,
            out_dir: str = '.',
            filename: str = None,
            height: float = 3.2,
            aspect: float = 1.25,
            legend_loc: str = 'upper center',
            legend_bbox_to_anchor: tuple = (0.5, 0),
            facet_kws: dict = None,
            line_kws: dict = None,
            subplot_order_mode: Literal['auto', 'alphabetical', 'ascending', 'descending', 'custom'] = 'auto',
            subplot_order_custom: Optional[dict] = None,
            subplot_order_case_sensitive: bool = False,
            data_filter: Optional[dict] = None,
            data_filter_case_sensitive: bool = False,
            data_filter_strict: bool = True,
            data_filter_on_empty: Literal['error', 'warn', 'ignore'] = 'error',
            filename_template: str = None,
    ):
        """Creates faceted hourly line plots (time series by default).
        
        :param filename: Optional explicit output filename. If provided,
            ``filename_template`` is ignored.
        :param filename_template: Optional output filename pattern using
            ``str.format`` (for example ``'hourly_lines_{epw_filter}_{x}.png'``).
            Mapping-category placeholders from ``epw_mapping_rules`` and
            ``idf_mapping_rules`` are available when present in the filtered data.
        
        Parameters
        ----------
        df_long : Any
            Input dataframe used by this routine.
        df_source : Any
            Input dataframe used by this routine.
        y : Any
            Column of the long table for the vertical axis ('value' by default).
        hue : Any
            Column whose values give the colours ('variable' by default), or None.
        row : Any
            Column of the subplot rows (default ``'custom_slope'``, a parameter of the custom
            model). A column that is not in the plotted data is ignored with a message.
        col : Any
            Column of the subplot columns (default ``'custom_intercept'``), as ``row``.
        id_vars : Any
            Columns kept as identifiers when the hourly results are stacked (see
            `PlottingMixin.prepare_hourly_long_df`). The ``row``, ``col`` and ``hue``
            columns are kept as well when they are in the hourly results.
        value_vars : Any
            Hourly columns to plot; None chooses them with value_tokens. Not used if df_long is given.
        value_tokens : Any
            Texts of which the names of the hourly columns to plot must have one, without regard to case; None takes
            the operative temperature, the setpoints and the PMV. Not used if df_long is given.
        categorical_orders : Any
            Dict {column: values in order}, for the columns whose values must keep an order. Not used if df_long is
            given.
        x_label : Any
            Label of the horizontal axis; None (default) uses the name of the column.
        y_label : Any
            Label of the vertical axis; None (default) uses the name of the column.
        estimator : Any
            How seaborn.lineplot joins the values with the same x ('mean' by default).
        errorbar : Any
            Error band of seaborn.lineplot, ('ci', 95) for instance; None (default) leaves that of seaborn.
        out_dir : Any
            Path-like value used by this routine.
        height : Any
            Height of each subplot, in inches (3.2 by default).
        aspect : Any
            Width of each subplot divided by its height (1.25 by default).
        legend_loc : Any
            Position of the legend, as in matplotlib ('upper center' by default).
        legend_bbox_to_anchor : Any
            Point of the figure to which the legend is anchored, as in matplotlib ((0.5, 0) by default).
        facet_kws : Any
            Dict of additional arguments for seaborn.FacetGrid, which replace those of this method.
        line_kws : Any
            Dict of additional arguments for seaborn.lineplot, which replace those of this method ({'palette':
            ['black', 'red'], 'linestyle': '-'}, for instance). Without 'style', 'markers', 'dashes' or 'linestyle',
            each group of ``hue`` has a dash beside its colour.
        subplot_order_mode : Any
            Order of the subplots: 'auto' (default, that of the data), 'alphabetical', 'ascending', 'descending'
            (numeric if all the values are numbers) or 'custom' (that of subplot_order_custom).
        subplot_order_custom : Any
            Only with subplot_order_mode='custom': dict with the values in order of 'row' and/or 'col'; the values
            that it leaves out go last.
        subplot_order_case_sensitive : Any
            If True, the case of the texts counts when they are sorted or matched with subplot_order_custom (False by
            default).
        data_filter : Any
            Rows to use: a dict with any of the keys 'include' and 'exclude' ({column: value, list of values or dict
            of operators such as 'between', 'ge' or 'contains'}) and 'query' (one or several expressions of
            DataFrame.query). None (default) uses all.
        data_filter_case_sensitive : Any
            If True, the texts of data_filter must match the case of the data (False by default).
        data_filter_strict : Any
            If True (default), a column of data_filter that is not in the data raises a KeyError; if False, it is
            ignored.
        data_filter_on_empty : Any
            What to do if no row is left: 'error' (default, a ValueError), 'warn' (a printed message) or 'ignore'.
        
        Usage
        -----
        Use `PlottingMixin.plot_hourly_lines` within ACCIM parametric and optimisation workflows.
        """
        if df_long is None:
            df_plot = self.prepare_hourly_long_df(
                df_source=df_source,
                id_vars=id_vars,
                value_vars=value_vars,
                value_tokens=value_tokens,
                epw_filter=epw_filter,
                categorical_orders=categorical_orders,
                data_filter=data_filter,
                data_filter_case_sensitive=data_filter_case_sensitive,
                data_filter_strict=data_filter_strict,
                data_filter_on_empty=data_filter_on_empty,
                extra_id_vars=[row, col, hue],
            )
        else:
            df_plot = self._filter_epw_rows(df=df_long.copy(), epw_filter=epw_filter)
            (df_plot, _) = self._apply_plot_data_filter(
                df=df_plot,
                data_filter=data_filter,
                data_filter_case_sensitive=data_filter_case_sensitive,
                data_filter_strict=data_filter_strict,
                data_filter_on_empty=data_filter_on_empty,
                context='plot_hourly_lines[df_long]',
            )

        if df_plot.empty:
            raise ValueError('No rows available for hourly line plotting.')

        (row, col, hue) = self._ignore_missing_facet_columns(
            df_plot, 'plot_hourly_lines', row=row, col=col, hue=hue,
        )

        required_cols = [x, y]
        missing = [c for c in required_cols if c not in df_plot.columns]
        if missing:
            raise KeyError(f'Missing required columns for hourly line plot: {missing}')

        subplot_orders = self._resolve_subplot_dimension_orders(
            dimension_values=self._collect_subplot_dimension_values(df=df_plot, row=row, col=col),
            subplot_order_mode=subplot_order_mode,
            subplot_order_custom=subplot_order_custom,
            subplot_order_case_sensitive=subplot_order_case_sensitive,
            context='plot_hourly_lines',
        )

        grid_kwargs = {
            'data': df_plot,
            'row': row,
            'col': col,
            'height': height,
            'aspect': aspect,
        }
        if facet_kws is not None:
            grid_kwargs.update(dict(facet_kws))
        if 'row' in subplot_orders:
            grid_kwargs['row_order'] = subplot_orders['row']
        if 'col' in subplot_orders:
            grid_kwargs['col_order'] = subplot_orders['col']
        g = sns.FacetGrid(**grid_kwargs)

        plot_kwargs = {'x': x, 'y': y}
        if hue is not None:
            plot_kwargs['hue'] = hue
        if estimator is not None:
            plot_kwargs['estimator'] = estimator
        if errorbar is not None:
            plot_kwargs['errorbar'] = errorbar
        if line_kws is not None:
            plot_kwargs.update(dict(line_kws))
        plot_kwargs.update(_same_in_all_facets(df_plot, plot_kwargs))
        groups = _hue_groups(plot_kwargs)
        if groups and not {'style', 'markers', 'dashes', 'linestyle', 'ls'} & set(plot_kwargs):
            plot_kwargs.update(style=plot_kwargs['hue'], style_order=groups, dashes=_second_cue(groups, GROUP_DASHES))
        _name_the_groups(g, plot_kwargs)

        try:
            g.map_dataframe(sns.lineplot, **plot_kwargs)
        except TypeError as err:
            if 'errorbar' not in str(err):
                raise
            plot_kwargs.pop('errorbar', None)
            if errorbar is not None:
                if isinstance(errorbar, tuple) and len(errorbar) == 2 and str(errorbar[0]).lower() == 'ci':
                    plot_kwargs['ci'] = errorbar[1]
                elif isinstance(errorbar, (int, float)):
                    plot_kwargs['ci'] = errorbar
            g.map_dataframe(sns.lineplot, **plot_kwargs)

        g.set_axis_labels(x_label or x, y_label or y)

        if hue is not None:
            g.add_legend(loc=legend_loc, bbox_to_anchor=legend_bbox_to_anchor)

        g.figure.tight_layout()

        os.makedirs(out_dir, exist_ok=True)
        if epw_filter is None:
            epw_token = 'all_epw'
        elif isinstance(epw_filter, str):
            epw_token = self._safe_plot_token(epw_filter)
        else:
            epw_token = self._safe_plot_token('_'.join([str(v) for v in epw_filter]))

        if filename is not None and filename_template is not None:
            raise ValueError("plot_hourly_lines: use either filename or filename_template, not both.")

        if filename is not None:
            output_path = os.path.join(out_dir, filename)
        else:
            filename_context = self._build_filename_template_context(
                df=df_plot,
                extra_context={
                    'plot': 'hourly_lines',
                    'df_source': df_source,
                    'x': x,
                    'y': y,
                    'row_dim': row or 'none',
                    'col_dim': col or 'none',
                    'hue_dim': hue or 'none',
                    'epw_filter': epw_token,
                },
            )
            output_path = self._resolve_output_filename(
                out_dir=out_dir,
                default_filename=f'plot_hourly_lines_{self._safe_plot_token(x)}_{epw_token}.png',
                filename_template=filename_template,
                template_context=filename_context,
                context='plot_hourly_lines',
            )

        os.makedirs(os.path.dirname(output_path), exist_ok=True)
        figure_texts.align_legends(g.figure)
        g.figure.savefig(output_path, dpi=300, bbox_inches='tight')
        g.saved_path = output_path
        print(f'  Hourly line plot saved: {output_path}')
        plt.close(g.figure)
        return g

    def plot_best_compromise_solutions(
        self,
        out_dir: str='.',
        mcdm_configs: list=None,
        normalize_per_m2: bool=False,
        separate_by_epw=None,
        separate_by_idf=None,
        subplot_order_mode: Literal['auto', 'alphabetical', 'ascending', 'descending', 'custom'] = 'auto',
        subplot_order_custom: Optional[dict] = None,
        subplot_order_case_sensitive: bool = False,
        data_filter: Optional[dict] = None,
        data_filter_case_sensitive: bool = False,
        data_filter_strict: bool = True,
        data_filter_on_empty: Literal['error', 'warn', 'ignore'] = 'error',
        filename_template: str = None,
    ) -> pd.DataFrame:
        """Identifies the best compromise solution(s) from the Pareto front for
        each EPW found in ``outputs_optimisation``, saves the results to a
        CSV and a scatter-plot PNG, and returns the combined DataFrame.
        
        :param out_dir: directory where output files will be saved.
        :param mcdm_configs: list of dicts, each specifying one MCDM run.
            Each dict must have a ``'method'`` key (``'knee_point'`` or
            ``'topsis'``) and may optionally have:
        
            - ``'weights'``: list of per-objective weights (TOPSIS only).
            - ``'label'``: string label used in the legend and CSV column
              (auto-generated if omitted).
        
            Default (when ``None``)::
        
                [
                    {'method': 'knee_point'},
                    {'method': 'topsis'},
                    {'method': 'topsis', 'weights': [0.7, 0.3], 'label': 'topsis_w70_30'},
                ]
        
        :param separate_by_epw: whether MCDM is computed independently by EPW.
            If ``None``, the value is taken from ``outputs_optimisation.attrs``
            (fallback: ``True``).
        :param separate_by_idf: whether MCDM is computed independently by IDF.
            If ``None``, the value is taken from ``outputs_optimisation.attrs``
            (fallback: ``False``).
        :param filename_template: Optional output filename pattern for the PNG
            figure using ``str.format`` (for example
            ``'mcdm_{building_type}_{city}.png'``). Mapping-category placeholders
            from ``epw_mapping_rules`` and ``idf_mapping_rules`` are available
            when present in the filtered data.
        :return: pandas DataFrame with all best solutions (one row per
            group × MCDM method), also saved to CSV. A group without any
            Pareto-optimal solution with a value of all the objectives, such as
            a weather file whose simulations all failed, has none, with a printed
            message (until 2026-12-31, it was an error for all the groups).
        
        Parameters
        ----------
        normalize_per_m2 : Any
            Boolean or mode flag controlling behaviour.
        subplot_order_mode : Any
            Order of the subplots: 'auto' (default, that of the data), 'alphabetical', 'ascending', 'descending'
            (numeric if all the values are numbers) or 'custom' (that of subplot_order_custom).
        subplot_order_custom : Any
            Only with subplot_order_mode='custom': dict with the labels of the groups in order, in the key 'col'; the
            labels that it leaves out go last.
        subplot_order_case_sensitive : Any
            If True, the case of the texts counts when they are sorted or matched with subplot_order_custom (False by
            default).
        data_filter : Any
            Rows to use: a dict with any of the keys 'include' and 'exclude' ({column: value, list of values or dict
            of operators such as 'between', 'ge' or 'contains'}) and 'query' (one or several expressions of
            DataFrame.query). None (default) uses all.
        data_filter_case_sensitive : Any
            If True, the texts of data_filter must match the case of the data (False by default).
        data_filter_strict : Any
            If True (default), a column of data_filter that is not in the data raises a KeyError; if False, it is
            ignored.
        data_filter_on_empty : Any
            What to do if no row is left: 'error' (default, a ValueError), 'warn' (a printed message) or 'ignore'.
        
        Usage
        -----
        Use `PlottingMixin.plot_best_compromise_solutions` within ACCIM parametric and optimisation workflows.
        """
        if getattr(self, 'last_run_type', None) != 'optimisation':
            raise ValueError('MCDM best compromise solutions can only be evaluated after an optimisation simulation. Please ensure you run run_optimisation() first.')
        import matplotlib.pyplot as plt
        if getattr(self, 'outputs_optimisation', None) is None or self.outputs_optimisation.empty:
            raise ValueError('No optimisation results found. Run run_optimisation (or load via load_outputs_optimisation) first.')
        os.makedirs(out_dir, exist_ok=True)
        original_optim = self.outputs_optimisation
        filtered_optim = original_optim.copy()
        (filtered_optim, _) = self._apply_plot_data_filter(
            df=filtered_optim,
            data_filter=data_filter,
            data_filter_case_sensitive=data_filter_case_sensitive,
            data_filter_strict=data_filter_strict,
            data_filter_on_empty=data_filter_on_empty,
            context='plot_best_compromise_solutions',
        )
        if filtered_optim.empty:
            raise ValueError('No optimisation rows available for MCDM plotting after filtering.')

        attrs = getattr(original_optim, 'attrs', {}) if hasattr(original_optim, 'attrs') else {}
        if separate_by_epw is None:
            separate_by_epw = attrs.get('pareto_separate_by_epw', True)
        if separate_by_idf is None:
            separate_by_idf = attrs.get('pareto_separate_by_idf', False)
        separate_by_epw = bool(separate_by_epw)
        separate_by_idf = bool(separate_by_idf)

        group_cols = []
        if separate_by_epw and 'epw' in original_optim.columns:
            group_cols.append('epw')
        if separate_by_idf and 'idf' in original_optim.columns:
            group_cols.append('idf')

        def _build_group_specs(df: pd.DataFrame) -> list:
            if len(group_cols) == 0:
                return [{'selector': {}, 'label': 'all', 'df': df.copy()}]
            specs = []
            for (group_key, group_df) in df.groupby(group_cols, sort=False, dropna=False):
                values = group_key if isinstance(group_key, tuple) else (group_key,)
                selector = {col: val for (col, val) in zip(group_cols, values)}
                label = ' | '.join(
                    f"{col}={self._safe_plot_token(val)}"
                    for (col, val) in selector.items()
                )
                specs.append({'selector': selector, 'label': label, 'df': group_df.copy()})
            return specs

        output_names = names_in_the_results(self, 'outputs', 'optimisation', 'plot_best_compromise_solutions')
        if mcdm_configs is None:
            n_obj = len(output_names)
            mcdm_configs = [{'method': 'knee_point'}, {'method': 'topsis'}, {'method': 'topsis', 'weights': [0.7] + [0.3 / max(n_obj - 1, 1)] * (n_obj - 1), 'label': 'topsis_w70_30'}]
        mcdm_configs = [dict(cfg) for cfg in mcdm_configs]  # those of the user stay without the labels added here
        label_counts: dict = {}
        for cfg in mcdm_configs:
            if 'label' not in cfg:
                base = cfg['method']
                label_counts[base] = label_counts.get(base, 0) + 1
                suffix = '' if label_counts[base] == 1 else f'_{label_counts[base]}'
                cfg['label'] = f'{base}{suffix}'
        # A marker and a colour for each method: none is repeated together with the other
        _marker_cycle = ['*', 'D', 's', '^', 'P', 'X', 'v', 'o', 'p', '<', 'h', '>', 'd']
        _colours = _distinct_colours(len(mcdm_configs), base=[
            '#e63946', '#f4a261', '#2a9d8f', '#e9c46a', '#264653', '#a8dadc', '#457b9d', '#6d6875', *GROUP_COLOURS[6:]])
        resolved_outputs = output_names
        if hasattr(self, '_resolve_output_columns'):
            try:
                resolved_outputs = self._resolve_output_columns(output_names, list(filtered_optim.columns), strict=False)
            except Exception:
                resolved_outputs = output_names
        if len(resolved_outputs) == 0:
            raise ValueError('Could not resolve objective columns for MCDM plotting.')
        heating_col = first_column_with(resolved_outputs, 'Heating') or resolved_outputs[0]
        others = [c for c in resolved_outputs if c != heating_col]
        cooling_col = first_column_with(others, 'Cooling') or (others[0] if others else heating_col)

        # Only energy objectives are converted to kWh (or kWh/m2) and labelled with that unit;
        # the others, such as temperatures, keep their values and their name.
        units = self._plot_units(filtered_optim, [heating_col, cooling_col], normalize_per_m2, 'optimisation')

        def _plotted_values(df_local: pd.DataFrame, column: str):
            return self._in_plot_unit(df_local, column, units[column], 'optimisation', 'the optimisation results')

        def _plotted_first_value(df_local: pd.DataFrame, column: str) -> float:
            return _plotted_values(df_local, column).iloc[0]

        def _with_unit(column: str) -> str:
            return f'{column} ({units[column]})' if units[column] else str(column)

        def _value_text(column: str, value: float) -> str:
            return f'{column}={value:.1f} {units[column]}' if units[column] else f'{column}={value:.1f}'

        group_specs = _build_group_specs(filtered_optim)
        subplot_orders = self._resolve_subplot_dimension_orders(
            dimension_values={'col': [spec['label'] for spec in group_specs]},
            subplot_order_mode=subplot_order_mode,
            subplot_order_custom=subplot_order_custom,
            subplot_order_case_sensitive=subplot_order_case_sensitive,
            context='plot_best_compromise_solutions',
        )
        if 'col' in subplot_orders:
            order_lookup = {label: idx for (idx, label) in enumerate(subplot_orders['col'])}
            group_specs = sorted(group_specs, key=lambda spec: order_lookup[spec['label']])

        all_mcdm_rows = []
        try:
            for group_spec in group_specs:
                group_label = group_spec['label']
                self.outputs_optimisation = group_spec['df']
                print(f'\n  [{group_label}] Best compromise solutions:')
                front = group_spec['df'][group_spec['df']['pareto-optimal'] == True]
                if not valid_rows(front[resolved_outputs]).any():
                    # (all the simulations of a weather file failed, for example: the other fronts have theirs)
                    print('    [!] None: no Pareto-optimal solution of this front has a value of all the objectives.')
                    continue
                for cfg in mcdm_configs:
                    method = cfg['method']
                    weights = cfg.get('weights', None)
                    label = cfg['label']
                    row_df = self.get_best_compromise_solution(
                        method=method,
                        weights=weights,
                        separate_by_epw=separate_by_epw,
                        separate_by_idf=separate_by_idf,
                    )
                    row_df = row_df.copy()
                    row_df['mcdm_method'] = label
                    row_df['mcdm_group'] = group_label
                    for (key, value) in group_spec['selector'].items():
                        if key not in row_df.columns:
                            row_df[key] = value
                    all_mcdm_rows.append(row_df)

                    h_value = _plotted_first_value(row_df, heating_col)
                    c_value = _plotted_first_value(row_df, cooling_col)
                    print(f'    {label:25s} | {_value_text(heating_col, h_value)} | {_value_text(cooling_col, c_value)}')
        finally:
            self.outputs_optimisation = original_optim

        if len(all_mcdm_rows) == 0:
            raise ValueError('Could not compute any best-compromise row for the configured groups.')
        mcdm_df = pd.concat(all_mcdm_rows, ignore_index=True)
        fname_csv = os.path.join(out_dir, 'results_mcdm_best_solutions.csv')
        mcdm_df.to_csv(fname_csv, index=False)
        print(f'\n  MCDM summary saved: {fname_csv}')
        (fig, axes) = plt.subplots(1, len(group_specs), figsize=(8 * len(group_specs), 6), squeeze=False)
        for (ax_idx, group_spec) in enumerate(group_specs):
            group_label = group_spec['label']
            ax_m = axes[0][ax_idx]
            df_epw = group_spec['df'].copy()
            df_epw['_h'] = _plotted_values(df_epw, heating_col)
            df_epw['_c'] = _plotted_values(df_epw, cooling_col)
            dom = df_epw[~df_epw['pareto-optimal']]
            par = df_epw[df_epw['pareto-optimal']]
            ax_m.scatter(dom['_h'], dom['_c'], label=None if dom.empty else 'Dominated', **_DOMINATED_POINTS)
            ax_m.scatter(par['_h'], par['_c'], c='#14639c', alpha=0.9, s=50, edgecolors='k', linewidths=0.4, zorder=2,
                         label='Pareto-optimal')
            chosen = {}  # the methods that choose the same solution have one marker, or one would cover the others
            for (i, cfg) in enumerate(mcdm_configs):
                label = cfg['label']
                row = mcdm_df[(mcdm_df['mcdm_group'] == group_label) & (mcdm_df['mcdm_method'] == label)]
                if row.empty:
                    continue
                solution = (_plotted_first_value(row, heating_col), _plotted_first_value(row, cooling_col))
                chosen.setdefault(solution, (i, []))[1].append(label)
            for ((h, c), (i, labels)) in chosen.items():
                marker = _marker_cycle[i % len(_marker_cycle)]
                ax_m.scatter(h, c, marker=marker, color=_colours[i], s=220 if marker == '*' else 120, zorder=5,
                             edgecolors='k', linewidths=0.6, label=', '.join(labels))
            ax_m.set_xlabel(_with_unit(heating_col), fontsize=11)
            ax_m.set_ylabel(_with_unit(cooling_col), fontsize=11)
            ax_m.set_title(f'Pareto Front + MCDM best solutions\n[{group_label}]', fontsize=11)
            ax_m.legend(fontsize=9)
        plt.tight_layout()

        filename_context = self._build_filename_template_context(
            df=filtered_optim,
            extra_context={
                'plot': 'mcdm_best_solutions',
                'heating_col': heating_col,
                'cooling_col': cooling_col,
            },
        )
        fname_plot = self._resolve_output_filename(
            out_dir=out_dir,
            default_filename='plot_mcdm_best_solutions.png',
            filename_template=filename_template,
            template_context=filename_context,
            context='plot_best_compromise_solutions',
        )
        os.makedirs(os.path.dirname(fname_plot), exist_ok=True)
        plt.savefig(fname_plot, dpi=300, bbox_inches='tight')
        plt.close()
        print(f'  MCDM plot saved: {fname_plot}')
        return mcdm_df

    def plot_pareto_front(
            self,
            color_by: str=None,
            size_by: str=None,
            out_dir: str='.',
            normalize_per_m2: bool=False,
            data_filter: Optional[dict] = None,
            data_filter_case_sensitive: bool = False,
            data_filter_strict: bool = True,
            data_filter_on_empty: Literal['error', 'warn', 'ignore'] = 'error',
            filename_template: str = None,
    ):
        """Plot Pareto-front scatter figures for each EPW subset: the electricity of heating against that of cooling.

        The axes are the first columns with ``Heating:Electricity`` and ``Cooling:Electricity`` in their names, whatever
        the objectives are; without them, there is no figure, and a message says so. To see the front of other
        objectives, use :meth:`plot_parametric_scatter` with ``df_source='optimisation'``, the objectives as ``x`` and
        ``y`` and ``hue='pareto-optimal'``, or :meth:`plot_best_compromise_solutions`, whose axes are the first two.

        Parameters
        ----------
        color_by : str, optional
            Numeric column used to color Pareto-optimal points, from their lowest to their highest value in each figure
            (until 2026-12-31, from those of all the solutions, although the dominated ones are grey). Energy is given
            in the unit of the axes.
        size_by : str, optional
            Numeric column used to scale Pareto-optimal marker size: the area of the points is proportional to it, or
            goes from its lowest to its highest value if it has negative ones. Energy is given in the unit of the axes.
        out_dir : str
            Directory where output figures are written.
        normalize_per_m2 : bool
            Whether to convert energy outputs to kWh/m2 when floor area is available.
        data_filter : Optional[dict]
            Optional filter rules applied before plotting.
        data_filter_case_sensitive : bool
            Case-sensitivity flag forwarded to the filter utility.
        data_filter_strict : bool
            When True, invalid filter rules raise an exception.
        data_filter_on_empty : Literal['error', 'warn', 'ignore']
            Behaviour when filtering produces no rows.
        filename_template : str, optional
            Optional str.format template for output filenames. Include varying
            placeholders such as ``{epw_tag}`` because one figure is generated
            per EPW subset.

        Returns
        -------
        None
            Saves one PNG figure per EPW and prints saved paths.

        Usage
        -----
        Run after optimisation results are available to visualize dominated and
        Pareto-optimal solutions per weather file.

        Examples
        --------
        self.plot_pareto_front(color_by='Total_Energy', size_by='discomfort')
        """
        if getattr(self, 'last_run_type', None) != 'optimisation':
            raise ValueError('Pareto front scatter plot can only be generated after an optimisation simulation. Please ensure you run run_optimisation() first.')
        import os
        import matplotlib.pyplot as plt
        import matplotlib.cm as cm
        from matplotlib.colors import Normalize
        from matplotlib.lines import Line2D
        import pandas as pd
        os.makedirs(out_dir, exist_ok=True)
        df = self.outputs_optimisation.copy()
        (df, _) = self._apply_plot_data_filter(
            df=df,
            data_filter=data_filter,
            data_filter_case_sensitive=data_filter_case_sensitive,
            data_filter_strict=data_filter_strict,
            data_filter_on_empty=data_filter_on_empty,
            context='plot_pareto_front',
        )
        if df.empty:
            raise ValueError('No optimisation rows available for Pareto plotting after filtering.')
        epw_labels = df['epw'].unique()
        heating_col = first_column_with(df.columns, 'Heating:Electricity')
        cooling_col = first_column_with(df.columns, 'Cooling:Electricity')
        if not heating_col or not cooling_col:
            missing = [name for name, column in (('Heating:Electricity', heating_col),
                                                 ('Cooling:Electricity', cooling_col)) if not column]
            print(f'[!] plot_pareto_front: no figure. It draws the electricity of heating against that of cooling, and '
                  f'the results have no column of {" nor of ".join(missing)}. To see the front of other objectives, '
                  f"use plot_parametric_scatter(df_source='optimisation', x=..., y=..., hue='pareto-optimal') or "
                  f'plot_best_compromise_solutions().')
            return
        units = self._plot_units(df, [heating_col, cooling_col, color_by, size_by], normalize_per_m2, 'optimisation')

        def _drawn(rows, column):
            return self._in_plot_unit(rows, column, units[column], 'optimisation', 'the optimisation results')

        def _with_unit(name, column):
            return f'{name} ({units[column]})' if units[column] else name

        def _scale(argument, column):
            """(name, name with its unit, values) of a column that gives the colour or the size, or Nones."""
            if not column:
                return None, None, None
            if column not in df.columns or not pd.api.types.is_numeric_dtype(df[column]) or df[column].isna().all():
                print(f'[!] plot_pareto_front: {argument}={column!r} ignored, it is not a numeric column of the '
                      'results.')
                return None, None, None
            return column, _with_unit(column, column), _drawn(df, column)

        (color_by, color_label, color_values) = _scale('color_by', color_by)
        (size_by, size_label, size_values) = _scale('size_by', size_by)

        def _areas(values):
            """Areas of the points, in points squared: 300 for a value of 1, or for the highest one if it is above 1."""
            (lowest, highest) = (size_values.min(), size_values.max())
            if lowest < 0:
                return 30 + 270 * (values - lowest) / ((highest - lowest) or 1)
            return 300 * values / max(highest, 1)

        # With a front for each IDF, a line for each one
        one_front_per_idf = 'idf' in df.columns and getattr(self.outputs_optimisation, 'attrs', {}).get(
            'pareto_separate_by_idf', False)

        seen_output_paths = set()
        for epw_label in epw_labels:
            epw_tag = epw_label.replace('\\', '/').split('/')[-1].replace('.epw', '').replace(' ', '_')
            df_epw = df[df['epw'] == epw_label].copy()
            pareto_epw = df_epw[df_epw['pareto-optimal']].copy()
            dominated_epw = df_epw[~df_epw['pareto-optimal']].copy()
            (heating, cooling) = (_drawn(pareto_epw, heating_col), _drawn(pareto_epw, cooling_col))
            (fig, ax) = plt.subplots(figsize=(8, 6))
            ax.scatter(_drawn(dominated_epw, heating_col), _drawn(dominated_epw, cooling_col), **_DOMINATED_POINTS)
            of_epw = (df['epw'] == epw_label).to_numpy()
            of_front = of_epw & df['pareto-optimal'].to_numpy(bool)
            if size_by:
                size_col = size_values[of_front]
                sizes = _areas(size_col).fillna(30)  # a point without value is drawn too
            else:
                sizes = 80
            use_colormap = bool(color_by)
            if use_colormap:
                # From the lowest to the highest value of the points with these colours, those of the front (or of all
                # the solutions, if the front has no value and its points are grey)
                of_scale = color_values[of_front] if color_values[of_front].notna().any() else color_values
                sc = ax.scatter(heating, cooling, c=color_values[of_front],
                                cmap=plt.get_cmap('viridis').with_extremes(bad='0.75'),
                                norm=Normalize(*_colour_range(of_scale.min(), of_scale.max())), s=sizes, alpha=0.85,
                                edgecolors='k', linewidths=0.4, zorder=3, plotnonfinite=True)
                cbar = fig.colorbar(sc, ax=ax, pad=0.02, shrink=0.85)
                cbar.set_label(color_label, fontsize=10)
            else:
                sc = ax.scatter(heating, cooling, c='#e63946', s=sizes, alpha=0.85, edgecolors='k', linewidths=0.4,
                                zorder=3)
            # The line goes through the points in the order of the axis, that of the values per m2 if they are drawn
            front = pd.DataFrame({'x': heating.to_numpy(), 'y': cooling.to_numpy(),
                                  'front': pareto_epw['idf'].astype(str).to_numpy() if one_front_per_idf else ''})
            for (_, points) in front.sort_values('x').groupby('front', sort=False):
                ax.plot(points['x'], points['y'], '--', color='grey', lw=0.8, zorder=2)
            legend_handles = [Line2D([0], [0], marker='o', color='w', markerfacecolor=_DOMINATED_COLOUR, markersize=5,
                                     label='Dominated')]
            if use_colormap:
                if size_by:
                    for sv in [size_col.min(), size_col.median(), size_col.max()]:
                        # The size of a marker of a line is its diameter, in points
                        legend_handles.append(Line2D([0], [0], marker='o', color='w', markerfacecolor='#888888',
                                                     markeredgecolor='k', markersize=_areas(sv) ** 0.5,
                                                     label=f'{size_label} = {sv:.2f}'))
                legend_handles.append(Line2D([0], [0], marker='o', color='w', markerfacecolor='#888888', markeredgecolor='k', markersize=9, label='Pareto-optimal'))
            else:
                legend_handles.append(Line2D([0], [0], marker='o', color='w', markerfacecolor='#e63946', markeredgecolor='k', markersize=9, label='Pareto-optimal'))
            # The room that the largest dot needs between two texts, in units of the size of the text
            largest = max(handle.get_markersize() for handle in legend_handles)
            ax.legend(handles=legend_handles, fontsize=8, loc='upper right', labelspacing=max(0.5, largest / 8 - 0.7))
            ax.set_xlabel(_with_unit('Annual Heating Electricity', heating_col), fontsize=12)
            ax.set_ylabel(_with_unit('Annual Cooling Electricity', cooling_col), fontsize=12)
            title_base = 'Pareto Front'
            if getattr(self, 'parameters_type', None):
                title_base += ' - ' + self.parameters_type.title()
            title_lines = [title_base + ' [' + epw_tag + ']']
            subtitle_parts = []
            if size_by:
                relation = 'proportional to' if size_values.min() >= 0 else 'grows with'
                subtitle_parts.append(f'Dot size {relation} {size_by}')
            if color_by:
                subtitle_parts.append('Colour = ' + color_by)
            if subtitle_parts:
                title_lines.append('  |  '.join(subtitle_parts))
            ax.set_title('\n'.join(title_lines), fontsize=10)
            plt.tight_layout()
            fname_suffix = epw_tag
            if color_by:
                fname_suffix += '_c_' + color_by
            if size_by:
                fname_suffix += '_s_' + size_by
            # With the ':' of a meter, Windows hides the image in an empty file without extension (with two of them it
            # is an error), and the '/' of '_kWh/m2' is a folder
            fname_suffix = re.sub(r'[<>:"/\\|?*]', '_', fname_suffix)

            filename_context = self._build_filename_template_context(
                df=df_epw,
                extra_context={
                    'plot': 'pareto_front',
                    'df_source': 'optimisation',
                    'epw': epw_label,
                    'epw_tag': epw_tag,
                    'color_by': color_by or 'none',
                    'size_by': size_by or 'none',
                },
            )
            fname_pareto = self._resolve_output_filename(
                out_dir=out_dir,
                default_filename='plot_pareto_front_' + fname_suffix + '.png',
                filename_template=filename_template,
                template_context=filename_context,
                context='plot_pareto_front',
            )
            self._ensure_unique_output_path(
                output_path=fname_pareto,
                seen_output_paths=seen_output_paths,
                context='plot_pareto_front',
            )
            os.makedirs(os.path.dirname(fname_pareto), exist_ok=True)
            plt.savefig(fname_pareto, dpi=300, bbox_inches='tight')
            plt.close()
            print('  Pareto front plot saved: ' + fname_pareto)

    def plot_parallel_coordinates(
            self,
            out_dir: str='.',
            data_filter: Optional[dict] = None,
            data_filter_case_sensitive: bool = False,
            data_filter_strict: bool = True,
            data_filter_on_empty: Literal['error', 'warn', 'ignore'] = 'error',
            filename_template: str = None,
    ):
        """Plot parallel-coordinates charts for optimisation parameter space.

        Parameters
        ----------
        out_dir : str
            Directory where output figures are written.
        data_filter : Optional[dict]
            Optional filter rules applied before plotting.
        data_filter_case_sensitive : bool
            Case-sensitivity flag forwarded to the filter utility.
        data_filter_strict : bool
            When True, invalid filter rules raise an exception.
        data_filter_on_empty : Literal['error', 'warn', 'ignore']
            Behaviour when filtering produces no rows.
        filename_template : str, optional
            Optional str.format template for output filenames. Include
            ``{epw_tag}`` because one figure is generated per EPW subset.

        Returns
        -------
        None
            Saves one PNG figure per EPW and prints saved paths.

        Usage
        -----
        Run after optimisation results are available to inspect parameter
        distributions for dominated versus Pareto-optimal solutions.

        Examples
        --------
        self.plot_parallel_coordinates(filename_template='parallel_{epw_tag}.png')
        """
        if getattr(self, 'last_run_type', None) not in ['parametric', 'optimisation']:
            raise ValueError('Parallel coordinates plot requires either a parametric or optimisation simulation to be run first.')
        import os
        import matplotlib.pyplot as plt
        from matplotlib.lines import Line2D
        if getattr(self, 'outputs_optimisation', None) is None or self.outputs_optimisation.empty:
            raise ValueError('plot_parallel_coordinates needs the results of an optimisation (outputs_optimisation): '
                             'run run_optimisation() first.')
        os.makedirs(out_dir, exist_ok=True)
        df = self.outputs_optimisation.copy()
        (df, _) = self._apply_plot_data_filter(
            df=df,
            data_filter=data_filter,
            data_filter_case_sensitive=data_filter_case_sensitive,
            data_filter_strict=data_filter_strict,
            data_filter_on_empty=data_filter_on_empty,
            context='plot_parallel_coordinates',
        )
        if df.empty:
            raise ValueError('No optimisation rows available for parallel coordinates plotting after filtering.')
        epw_labels = df['epw'].unique()
        param_cols = names_in_the_results(self, 'inputs', 'optimisation', 'plot_parallel_coordinates')
        df['pareto_str'] = df['pareto-optimal'].map({True: 'Pareto-optimal', False: 'Dominated'})
        seen_output_paths = set()
        for epw_label in epw_labels:
            epw_tag = epw_label.replace('\\', '/').split('/')[-1].replace('.epw', '').replace(' ', '_')
            df_epw = df[df['epw'] == epw_label].copy()
            df_pc_norm = df_epw[param_cols + ['pareto_str']].copy()
            tick_labels = [c.replace('_', '\n') for c in param_cols]
            for (i, c) in enumerate(param_cols):
                if not pd.api.types.is_numeric_dtype(df_pc_norm[c]):  # texts: one height for each, named in the axis
                    texts = pd.Categorical(df_pc_norm[c].astype(str))
                    df_pc_norm[c] = texts.codes.astype(float)
                    tick_labels[i] += '\n(from 0 to 1: ' + ', '.join(texts.categories) + ')'
                (lo, hi) = (df_pc_norm[c].min(), df_pc_norm[c].max())
                if hi > lo:
                    df_pc_norm[c] = (df_pc_norm[c] - lo) / (hi - lo)
                else:
                    df_pc_norm[c] = 0.5
            (fig, ax) = plt.subplots(figsize=(12, 5))
            # The front over the dominated solutions, whatever the order of the rows; the more of these, the lighter
            n_dominated = int((df_pc_norm['pareto_str'] == 'Dominated').sum())
            alpha = min(0.5, max(0.15, 8 / max(n_dominated, 1) ** 0.5))
            styles = {'Pareto-optimal': dict(color='#e63946', alpha=0.85, lw=1.4, zorder=3),
                      'Dominated': dict(color=_DOMINATED_COLOUR, alpha=alpha, lw=0.6, zorder=2)}
            for (_, row) in df_pc_norm.iterrows():
                ax.plot(range(len(param_cols)), row[param_cols].values, **styles[row['pareto_str']])
            ax.set_xticks(range(len(param_cols)))
            ax.set_xticklabels(tick_labels, fontsize=9)
            ax.set_ylabel('Normalised parameter value', fontsize=10)
            ax.set_title(f'Parallel Coordinates [{epw_tag}]\n(Red = Pareto-optimal | Grey = Dominated)', fontsize=11)
            legend_elements = [Line2D([0], [0], color='#e63946', lw=1.5, label='Pareto-optimal'),
                               Line2D([0], [0], color=_DOMINATED_COLOUR, lw=1.0, label='Dominated')]
            # At the right of the axes: within them it covers the lines
            ax.legend(handles=legend_elements, loc='upper left', bbox_to_anchor=(1.01, 1.0), fontsize=9)
            plt.tight_layout()

            filename_context = self._build_filename_template_context(
                df=df_epw,
                extra_context={
                    'plot': 'parallel_coordinates',
                    'df_source': 'optimisation',
                    'epw': epw_label,
                    'epw_tag': epw_tag,
                },
            )
            fname_parallel = self._resolve_output_filename(
                out_dir=out_dir,
                default_filename=f'plot_parallel_coordinates_{epw_tag}.png',
                filename_template=filename_template,
                template_context=filename_context,
                context='plot_parallel_coordinates',
            )
            self._ensure_unique_output_path(
                output_path=fname_parallel,
                seen_output_paths=seen_output_paths,
                context='plot_parallel_coordinates',
            )
            os.makedirs(os.path.dirname(fname_parallel), exist_ok=True)
            plt.savefig(fname_parallel, dpi=300, bbox_inches='tight')
            plt.close()
            print(f'  Parallel coordinates plot saved: {fname_parallel}')

    def plot_mn_filter(
            self,
            df_source: Optional[Literal['parametric', 'optimisation']] = None,
            out_dir: str = '.',
            figsize: tuple = (8.5, 6.5),
            show_removed_models: bool = True,
            filename_template: str = None,
    ):
        """Plot the m-n band of published adaptive models and the simulated (custom_slope, custom_intercept) pairs.

        The figure shows the published models used to fit the band (see ``set_mn_filter``), the
        regression line of m on n, the inclusion interval between the two parallel bounds, and the
        combinations of the parametric plan (included and excluded) or of the optimisation.
        Models added with ``add_models`` are drawn as purple diamonds and models removed with
        ``drop_models`` as grey crosses.

        Parameters
        ----------
        df_source : {'parametric', 'optimisation'}, optional
            Combinations to show. By default, those of the last run; without a run, only the band.
        out_dir : str
            Directory where the figure is written.
        figsize : tuple
            Figure size in inches.
        show_removed_models : bool
            Whether to draw the models left out of the fit with ``drop_models``.
        filename_template : str, optional
            Optional str.format template for the output filename (placeholders: ``plot``,
            ``df_source``).

        Returns
        -------
        str
            Path of the saved figure.

        Usage
        -----
        Run after ``set_mn_filter`` and, optionally, after sampling or running the simulations.

        Examples
        --------
        self.plot_mn_filter(df_source='parametric', out_dir='plots')
        """
        mn_filter = getattr(self, 'mn_filter', None)
        if mn_filter is None:
            raise ValueError('plot_mn_filter: call set_mn_filter() first.')
        if df_source is None:
            df_source = getattr(self, 'last_run_type', None)
        if df_source not in (None, 'parametric', 'optimisation'):
            raise ValueError("plot_mn_filter: df_source must be 'parametric', 'optimisation' or None.")

        def _pairs(df):
            if not isinstance(df, pd.DataFrame) or df.empty or 'custom_slope' not in df.columns or 'custom_intercept' not in df.columns:
                return pd.DataFrame({'m': pd.Series(dtype=float), 'n': pd.Series(dtype=float)})
            pairs = df[['custom_slope', 'custom_intercept']].dropna().drop_duplicates()
            return pairs.rename(columns={'custom_slope': 'm', 'custom_intercept': 'n'}).astype(float)

        included = _pairs(None)
        excluded = _pairs(None)
        if df_source == 'parametric':
            included = _pairs(getattr(self, 'parameters_values_df', None))
            if included.empty:
                included = _pairs(getattr(self, 'outputs_param_simulation', None))
            excluded = _pairs(getattr(self, 'mn_filter_excluded_df', None))
        elif df_source == 'optimisation':
            included = _pairs(getattr(self, 'outputs_optimisation', None))

        label_review = 'Models from review'
        label_data = 'Models'
        label_added = 'Models added'
        label_removed = 'Models removed'
        label_included = 'Simulation instances included'
        label_excluded = 'Simulation instances excluded'
        default_origin = 'review' if str(mn_filter.source).startswith('Yao') else 'data'
        model_labels = {'review': label_review, 'data': label_data, 'added': label_added}

        def _models(df):
            if not isinstance(df, pd.DataFrame) or df.empty:
                return _pairs(None).assign(type=pd.Series(dtype=object))
            origin = df['origin'] if 'origin' in df.columns else pd.Series(default_origin, index=df.index)
            labels = origin.map(model_labels).fillna(label_data).to_numpy()
            return df[['m', 'n']].astype(float).assign(type=labels)

        models_used = _models(mn_filter.data)
        models = models_used[['m', 'n']]
        removed = _pairs(None).assign(type=pd.Series(dtype=object))
        if show_removed_models and getattr(mn_filter, 'removed_data', None) is not None:
            removed = _models(mn_filter.removed_data).assign(type=label_removed)
        plot_df = pd.concat([
            excluded.assign(type=label_excluded),
            included.assign(type=label_included),
            models_used,
            removed,
        ], ignore_index=True)
        # A colour and a marker for each kind of point: with the same marker, the instances included and the models were
        # alike for a reader with protanopia
        palette = {label_excluded: GROUP_COLOURS[0], label_included: GROUP_COLOURS[1], label_review: GROUP_COLOURS[2],
                   label_data: GROUP_COLOURS[2], label_added: GROUP_COLOURS[5], label_removed: '#4d4d4d'}
        markers = {label_excluded: 'o', label_included: 's', label_review: '^', label_data: '^',
                   label_added: 'D', label_removed: 'X'}
        hue_order = [label for label in palette if label in set(plot_df['type'])]

        os.makedirs(out_dir, exist_ok=True)
        with sns.axes_style('whitegrid'), sns.plotting_context('paper'):
            (fig, ax) = plt.subplots(figsize=figsize)
            sns.scatterplot(data=plot_df, x='n', y='m', hue='type', hue_order=hue_order, palette=palette,
                            style='type', style_order=hue_order, markers=markers, ax=ax)
            if len(models) >= 3:
                # Fixed seed: the bootstrap confidence band is the same in every run.
                sns.regplot(data=models, x='n', y='m', scatter=False, ax=ax, color='blue', seed=0)
            slope, intercept = mn_filter.slope, mn_filter.intercept
            n_models = np.sort(models['n'].to_numpy()) if len(models) > 0 else np.array([])
            if n_models.size > 0:
                ax.plot(n_models, slope * n_models + intercept, color='blue',
                        label=f'Regression line: m = {slope:.2f}n + {intercept:.2f}')
            n_all = plot_df['n'].astype(float)
            x_range = np.linspace(n_all.min() - 0.5, n_all.max() + 0.5, 200)
            (m_lower, m_upper) = mn_filter.m_bounds(x_range)
            ax.fill_between(x_range, m_lower, m_upper, color='gray', alpha=0.3, label='Inclusion interval')
            ax.plot(x_range, m_lower, color='black', linestyle='dashed',
                    label=f'Lower bound: m = {slope:.2f}n + {intercept:.2f} - {mn_filter.offset_lower:.2f}')
            ax.plot(x_range, m_upper, color='black', linestyle='dashed',
                    label=f'Upper bound: m = {slope:.2f}n + {intercept:.2f} + {mn_filter.offset_upper:.2f}')
            ax.set(xlabel='n (y-intercept)', ylabel='m (gradient)')
            ax.legend(loc='center left', bbox_to_anchor=(1.05, 0.5), title='Legend')
            ax.grid(True)
            fig.tight_layout()
            source_tag = df_source if df_source is not None else 'band'
            fname = self._resolve_output_filename(
                out_dir=out_dir,
                default_filename=f'plot_mn_filter_{source_tag}.png',
                filename_template=filename_template,
                template_context={'plot': 'mn_filter', 'df_source': source_tag},
                context='plot_mn_filter',
            )
            os.makedirs(os.path.dirname(fname) or '.', exist_ok=True)
            fig.savefig(fname, dpi=300, bbox_inches='tight')
            plt.close(fig)
        removed_note = f', {len(removed)} removed' if len(removed) > 0 else ''
        print(
            f'  m-n filter plot saved: {fname} ({len(included)} included and {len(excluded)} excluded '
            f'combinations, {len(models)} models{removed_note})'
        )
        return fname

    def plot_pairwise_scatter_matrix(
            self,
            out_dir: str='.',
            normalize_per_m2: bool=False,
            subplot_order_mode: Literal['auto', 'alphabetical', 'ascending', 'descending', 'custom'] = 'auto',
            subplot_order_custom: Optional[dict] = None,
            subplot_order_case_sensitive: bool = False,
            data_filter: Optional[dict] = None,
            data_filter_case_sensitive: bool = False,
            data_filter_strict: bool = True,
            data_filter_on_empty: Literal['error', 'warn', 'ignore'] = 'error',
            filename_template: str = None,
    ):
        """Plot pairwise scatter matrices for Pareto-optimal solutions per EPW.

        Parameters
        ----------
        out_dir : str
            Directory where output figures are written.
        normalize_per_m2 : bool
            Whether to convert energy outputs to kWh/m2 when floor area is available.
        subplot_order_mode : Literal['auto', 'alphabetical', 'ascending', 'descending', 'custom']
            Ordering strategy applied to parameter columns.
        subplot_order_custom : Optional[dict]
            Custom order definitions used when ``subplot_order_mode='custom'``.
        subplot_order_case_sensitive : bool
            Whether text ordering should be case-sensitive.
        data_filter : Optional[dict]
            Optional filter rules applied before plotting.
        data_filter_case_sensitive : bool
            Case-sensitivity flag forwarded to the filter utility.
        data_filter_strict : bool
            When True, invalid filter rules raise an exception.
        data_filter_on_empty : Literal['error', 'warn', 'ignore']
            Behaviour when filtering produces no rows.
        filename_template : str, optional
            Optional str.format template for output filenames. Include
            ``{epw_tag}`` because one figure is generated per EPW subset.

        Returns
        -------
        None
            Saves one PNG figure per EPW and prints saved paths.

        Usage
        -----
        Run after optimisation results are available to inspect pairwise
        parameter relationships among Pareto-optimal points.

        Examples
        --------
        self.plot_pairwise_scatter_matrix(normalize_per_m2=True)
        """
        if getattr(self, 'last_run_type', None) not in ['parametric', 'optimisation']:
            raise ValueError('Pairwise scatter matrix requires either a parametric or optimisation simulation to be run first.')
        import os
        import matplotlib.pyplot as plt
        import matplotlib.cm as cm
        from matplotlib.colors import Normalize
        try:
            import seaborn as sns
        except ImportError:
            print('[!] Seaborn is required for PairGrid. Please pip install seaborn.')
            return
        if getattr(self, 'outputs_optimisation', None) is None or self.outputs_optimisation.empty:
            raise ValueError('plot_pairwise_scatter_matrix needs the results of an optimisation '
                             '(outputs_optimisation): run run_optimisation() first.')
        os.makedirs(out_dir, exist_ok=True)
        df = self.outputs_optimisation.copy()
        (df, _) = self._apply_plot_data_filter(
            df=df,
            data_filter=data_filter,
            data_filter_case_sensitive=data_filter_case_sensitive,
            data_filter_strict=data_filter_strict,
            data_filter_on_empty=data_filter_on_empty,
            context='plot_pairwise_scatter_matrix',
        )
        if df.empty:
            raise ValueError('No optimisation rows available for pairwise scatter matrix after filtering.')
        heating_col = first_column_with(df.columns, 'Heating:Electricity')
        cooling_col = first_column_with(df.columns, 'Cooling:Electricity')
        units = self._plot_units(df, [c for c in (heating_col, cooling_col) if c], normalize_per_m2, 'optimisation')
        with_energy = len(units) == 2 and len(set(units.values())) == 1
        if with_energy:
            df['Total_Energy'] = sum(
                self._in_plot_unit(df, column, unit, 'optimisation', 'the optimisation results')
                for (column, unit) in units.items())
        else:
            print('[!] plot_pairwise_scatter_matrix: no columns of heating and cooling electricity'
                  + (f' in the same unit ({units})' if len(units) == 2 else '') + '; the points have no colour scale.')
        epw_labels = df['epw'].unique()
        param_cols = names_in_the_results(self, 'inputs', 'optimisation', 'plot_pairwise_scatter_matrix')
        subplot_orders = self._resolve_subplot_dimension_orders(
            dimension_values={'col': list(param_cols)},
            subplot_order_mode=subplot_order_mode,
            subplot_order_custom=subplot_order_custom,
            subplot_order_case_sensitive=subplot_order_case_sensitive,
            context='plot_pairwise_scatter_matrix',
        )
        if 'col' in subplot_orders:
            param_cols = subplot_orders['col']

        seen_output_paths = set()
        for epw_label in epw_labels:
            epw_tag = epw_label.replace('\\', '/').split('/')[-1].replace('.epw', '').replace(' ', '_')
            pareto_epw = df[(df['epw'] == epw_label) & df['pareto-optimal']].reset_index(drop=True)
            if len(pareto_epw) < 2:
                print(f'  [!] Skipping PairGrid for {epw_tag}: fewer than 2 Pareto-optimal points.')
                continue
            norm_e = (Normalize(pareto_epw['Total_Energy'].min(), pareto_epw['Total_Energy'].max())
                      if with_energy else None)
            try:
                cmap_e = plt.colormaps['coolwarm']
            except AttributeError:
                cmap_e = cm.get_cmap('coolwarm')

            def _pairplot_scatter(x, y, **kwargs):
                ax_pg = plt.gca()
                colours = cmap_e(norm_e(pareto_epw.loc[x.index, 'Total_Energy'].values)) if with_energy else '#457b9d'
                ax_pg.scatter(x.values, y.values, c=colours, s=30, alpha=0.8, edgecolors='k', linewidths=0.2)

            def _pairplot_hist(x, **kwargs):
                plt.gca().hist(x, bins=10, color='#457b9d', alpha=0.7, edgecolor='white')
            g = sns.PairGrid(pareto_epw[param_cols], vars=param_cols)
            g.map_diag(_pairplot_hist)
            g.map_offdiag(_pairplot_scatter)
            if with_energy:
                sm = cm.ScalarMappable(cmap='coolwarm', norm=norm_e)
                sm.set_array([])
                cbar = g.figure.colorbar(sm, ax=g.axes, shrink=0.6, pad=0.02)
                unit = units[heating_col]
                cbar.set_label(f'Total HVAC Energy ({unit})' if unit else 'Total HVAC Energy', fontsize=9)
            g.figure.suptitle(f'Pairwise Parameter Space – Pareto-Optimal Solutions [{epw_tag}]', y=1.01, fontsize=11)

            filename_context = self._build_filename_template_context(
                df=pareto_epw,
                extra_context={
                    'plot': 'pairwise_scatter_matrix',
                    'df_source': 'optimisation',
                    'epw': epw_label,
                    'epw_tag': epw_tag,
                },
            )
            fname_pair = self._resolve_output_filename(
                out_dir=out_dir,
                default_filename=f'plot_pairwise_scatter_matrix_{epw_tag}.png',
                filename_template=filename_template,
                template_context=filename_context,
                context='plot_pairwise_scatter_matrix',
            )
            self._ensure_unique_output_path(
                output_path=fname_pair,
                seen_output_paths=seen_output_paths,
                context='plot_pairwise_scatter_matrix',
            )
            os.makedirs(os.path.dirname(fname_pair), exist_ok=True)
            g.figure.savefig(fname_pair, dpi=300, bbox_inches='tight')
            plt.close(g.figure)  # and no other: the user may have figures open
            print(f'  Pairwise scatter matrix saved: {fname_pair}')

    @figure_texts.whole_legends()
    def plot_categorical_boxplots(
            self,
            df_source: str='parametric',
            y_vars: list=None,
            col: str=None,
            row: str=None,
            hue: str=None,
            highlight_dict: dict=None,
            out_dir: str='.',
            filename_template: str=None,
            normalize_per_m2: bool=False,
            sharey: bool=True,
            show_points: bool=True,
            height: float=4,
            aspect: float=1.2,
            figsize: tuple=None,
            legend_bbox_to_anchor: tuple = (0.82, 0.5),
            legend_loc: str = 'center left',
            subplots_right: Optional[float] = 0.80,
            subplot_order_mode: Literal['auto', 'alphabetical', 'ascending', 'descending', 'custom'] = 'auto',
            subplot_order_custom: Optional[dict] = None,
            subplot_order_case_sensitive: bool = False,
            data_filter: Optional[dict] = None,
            data_filter_case_sensitive: bool = False,
            data_filter_strict: bool = True,
            data_filter_on_empty: Literal['error', 'warn', 'ignore'] = 'error',
    ):
        """Generates categorical boxplots from simulation results, automatically melting
        specified energy columns (or detecting Heating/Cooling by default) so they share
        the Y-axis and appear side-by-side on the X-axis for each FacetGrid subplot.
        
        :param df_source: 'parametric' (uses outputs_param_simulation) or 'optimisation'
            (uses outputs_optimisation).
        :param y_vars: List of column names to plot on the Y-axis. If None, it takes the first
            energy column with 'Heating' in its name and the first one with 'Cooling'. Energy is
            given in kWh (or kWh/m2); the other outputs, such as hours, keep their values.
        :param col: Category mapping variable to use for grid columns.
        :param row: Category mapping variable to use for grid rows.
        :param hue: Category mapping variable to use for color coding.
        :param highlight_dict: Dictionary of category columns and values to highlight 
            as overlaid points (e.g., {'weather_type': ['tmy', 'met']}).
        :param out_dir: Output directory for saving the plot.
        :param filename_template: Optional output filename pattern using ``str.format``
            placeholders. Category placeholders from ``epw_mapping_rules`` and
            ``idf_mapping_rules`` are available when the corresponding columns exist
            in the filtered DataFrame (for example ``{city}``, ``{building_type}``).
        :param normalize_per_m2: If True, values will be divided by building floor area.
        :param sharey: If True, all subplots will share the same Y-axis scale.
        :param show_points: If True, overlays all underlying simulation data points on the boxplots.
        :param height: Height (in inches) of each individual facet subplot. Default 4.
        :param aspect: Width/height ratio of each facet. The subplot width is
            height * aspect. Default 1.2.
        :param figsize: Optional (width, height) tuple (in inches) to override the
            figure size calculated from height and aspect. Applied after the
            FacetGrid is built, so it always takes precedence.
            Example: figsize=(20, 8).
            A legend that takes more than half of the width goes at its right, and the image is wider.
        :param legend_bbox_to_anchor: (x, y) figure-fraction coordinates used to
            anchor the combined legend (hue categories + highlight markers) when
            ``highlight_dict`` is provided. Only takes effect if there is at
            least one highlighted value. Default ``(0.82, 0.5)``: just to the
            right of the default ``subplots_right=0.80``, so there is no
            visible gap between the plots and the legend. Increase the first
            value (and/or ``subplots_right``) to add breathing room, or
            decrease both together to bring the legend closer to the plots.
        :param legend_loc: Matplotlib ``loc`` string used together with
            ``legend_bbox_to_anchor`` to anchor the legend box. Default
            ``'center left'`` anchors the legend's left-center point at
            ``legend_bbox_to_anchor``, so the legend grows rightwards instead
            of overlapping the plots.
        :param subplots_right: Right margin (0-1, figure-fraction) reserved for
            the combined legend via ``Figure.subplots_adjust(right=...)``. Only
            applied when ``highlight_dict`` produces at least one legend entry.
            Set to ``None`` to skip this adjustment entirely (e.g. if you plan
            to reposition the legend manually afterwards). Default ``0.80``.
        
        Parameters
        ----------
        subplot_order_mode : Any
            Order of the subplots: 'auto' (default, that of the data), 'alphabetical', 'ascending', 'descending'
            (numeric if all the values are numbers) or 'custom' (that of subplot_order_custom).
        subplot_order_custom : Any
            Only with subplot_order_mode='custom': dict with the values in order of 'row' and/or 'col'; the values
            that it leaves out go last.
        subplot_order_case_sensitive : Any
            If True, the case of the texts counts when they are sorted or matched with subplot_order_custom (False by
            default).
        data_filter : Any
            Rows to use: a dict with any of the keys 'include' and 'exclude' ({column: value, list of values or dict
            of operators such as 'between', 'ge' or 'contains'}) and 'query' (one or several expressions of
            DataFrame.query). None (default) uses all.
        data_filter_case_sensitive : Any
            If True, the texts of data_filter must match the case of the data (False by default).
        data_filter_strict : Any
            If True (default), a column of data_filter that is not in the data raises a KeyError; if False, it is
            ignored.
        data_filter_on_empty : Any
            What to do if no row is left: 'error' (default, a ValueError), 'warn' (a printed message) or 'ignore'.
        
        Usage
        -----
        Use `PlottingMixin.plot_categorical_boxplots` within ACCIM parametric and optimisation workflows.
        """
        import os
        import pandas as pd
        import matplotlib.pyplot as plt
        try:
            import seaborn as sns
        except ImportError:
            print('[!] Seaborn is required for plot_categorical_boxplots. Please pip install seaborn.')
            return

        df = self._get_plot_source_df(df_source=df_source)
        (df, _) = self._apply_plot_data_filter(
            df=df,
            data_filter=data_filter,
            data_filter_case_sensitive=data_filter_case_sensitive,
            data_filter_strict=data_filter_strict,
            data_filter_on_empty=data_filter_on_empty,
            context=f'plot_categorical_boxplots[{df_source}]',
        )
        
        if y_vars is None:
            y_vars = self._heating_and_cooling_columns(df)
            if not y_vars:
                print('[!] Heating or Cooling columns not found and y_vars not provided.')
                return
        y_vars = list(dict.fromkeys(y_vars))
        missing_y = [y_var for y_var in y_vars if y_var not in df.columns]
        if missing_y:
            raise KeyError(f'Missing y_vars columns: {missing_y}')

        # Only energy is converted to kWh or kWh/m2
        (df, unit_map) = self._normalise_plot_columns(
            df=df, columns=y_vars, normalize_per_m2=normalize_per_m2, df_source=df_source)

        # Build id_vars in a stable order without duplicates to avoid pandas.melt KeyError.
        id_vars = []
        for candidate in [col, row, hue, 'idf', 'epw']:
            if candidate and candidate in df.columns and candidate not in id_vars:
                id_vars.append(candidate)
        if highlight_dict:
            for k in highlight_dict.keys():
                if k in df.columns and k not in id_vars:
                    id_vars.append(k)
                    
        df_melt = df.melt(
            id_vars=id_vars,
            value_vars=y_vars,
            var_name='Energy_Type',
            value_name='Energy_Value'
        )

        # Clean variable names for the axis: 'Heating' and 'Cooling' if there is only one column of each; otherwise the
        # columns, since a box with those of electricity and gas would be neither of them
        short_names = {y_var: next((name for name in ('Heating', 'Cooling') if name in str(y_var)), str(y_var))
                       for y_var in y_vars}
        repeated = [name for name in set(short_names.values()) if list(short_names.values()).count(name) > 1]
        short_names = {y_var: str(y_var) if name in repeated else name for (y_var, name) in short_names.items()}
        units = {unit_map.get(y_var) for y_var in y_vars}
        if len(units) > 1:  # outputs with different units: each one says its own
            short_names = {y_var: f'{name} ({unit_map[y_var]})' if unit_map.get(y_var) else name
                           for (y_var, name) in short_names.items()}
            (x_label, y_label) = ('Output', 'Value')
        elif units == {None}:
            (x_label, y_label) = ('Output', y_vars[0] if len(y_vars) == 1 else 'Value')
        else:
            (x_label, y_label) = ('Energy Type', f'Energy ({units.pop()})')
        df_melt['Energy_Type'] = df_melt['Energy_Type'].map(short_names)

        os.makedirs(out_dir, exist_ok=True)

        order = df_melt['Energy_Type'].unique().tolist()
        if hue and isinstance(df_melt[hue].dtype, pd.CategoricalDtype):
            # seaborn stops at a category without rows, such as those that data_filter leaves out
            df_melt[hue] = df_melt[hue].cat.remove_unused_categories()
        hue_order = sorted(df_melt[hue].dropna().unique()) if hue else None
        subplot_orders = self._resolve_subplot_dimension_orders(
            dimension_values=self._collect_subplot_dimension_values(df=df_melt, row=row, col=col),
            subplot_order_mode=subplot_order_mode,
            subplot_order_custom=subplot_order_custom,
            subplot_order_case_sensitive=subplot_order_case_sensitive,
            context='plot_categorical_boxplots',
        )

        side_by_side = _side_by_side(df_melt, hue, 'Energy_Type', row, col)
        catplot_kwargs = {
            'data': df_melt,
            'x': 'Energy_Type',
            'y': 'Energy_Value',
            'col': col,
            'row': row,
            'hue': hue,
            'kind': 'box',
            'dodge': side_by_side,
            'order': order,
            'hue_order': hue_order,
            'sharex': True,
            'sharey': sharey,
            'palette': _level_colours(hue_order if hue else order, 'Set2'),
            'height': height,
            'aspect': aspect,
        }
        several_groups = bool(hue) and len(hue_order) > 1
        if several_groups:
            catplot_kwargs.update(palette=_fill_colours(hue_order), saturation=1)
        if hue is None:
            # One colour per energy type, as before: seaborn 0.13 deprecates a palette without hue.
            catplot_kwargs.update({'hue': 'Energy_Type', 'hue_order': order, 'legend': False})
        if 'row' in subplot_orders:
            catplot_kwargs['row_order'] = subplot_orders['row']
        if 'col' in subplot_orders:
            catplot_kwargs['col_order'] = subplot_orders['col']

        g = _catplot(**catplot_kwargs)
        if hue:
            _colour_the_keys(g, catplot_kwargs['palette'])
        if several_groups:
            _hatch_the_groups(g, catplot_kwargs['palette'])

        _set_grid_size(g, figsize)

        # Overlay all points if requested
        if show_points:
            def plot_all_points(data, **kwargs):
                if data.empty:
                    return
                sns.stripplot(
                    data=data,
                    x='Energy_Type',
                    y='Energy_Value',
                    hue=hue,
                    order=order,
                    hue_order=hue_order,
                    dodge=side_by_side,
                    palette=['#555555']*len(hue_order) if hue else None,
                    color='#555555' if not hue else None,
                    alpha=0.6,
                    jitter=True,
                    size=4,
                    linewidth=0.5 if several_groups else 0,  # an edge that is seen on the hatches
                    edgecolor='white',
                    ax=plt.gca(),
                    legend=False
                )
            g.map_dataframe(plot_all_points)
        
        # Overlay highlights if requested
        combined_legend = False
        if highlight_dict:
            axes_dict = g.axes_dict or {None: g.ax}  # without facets the dict is empty
            markers = ['*', 'X', 'D', '^', 'v', 'p', 'P', 's', 'h', '<', '>', '8', 'd', 'H']
            legend_handles = []
            
            for k, v in highlight_dict.items():
                if k not in df_melt.columns:
                    print(f"[!] Highlight column '{k}' not found in dataframe.")
                    continue
                v_list = v if isinstance(v, list) else [v]
                
                for val in v_list:
                    df_val = df_melt[df_melt[k] == val]
                    if df_val.empty:
                        continue
                    marker = markers[len(legend_handles) % len(markers)]  # one for each value of any of the columns
                        
                    # Add to legend handles
                    from matplotlib.lines import Line2D
                    legend_handles.append(Line2D([0], [0], marker=marker, color='w', markerfacecolor='black', markersize=9, label=f"{k}: {val}"))
                    
                    for facet_key, ax in axes_dict.items():
                        mask = pd.Series(True, index=df_val.index)
                        if row and col:
                            # Seaborn uses a tuple (row_val, col_val) for row and col
                            mask &= (df_val[row] == facet_key[0]) & (df_val[col] == facet_key[1])
                        elif row:
                            mask &= (df_val[row] == facet_key)
                        elif col:
                            mask &= (df_val[col] == facet_key)
                            
                        df_facet = df_val[mask]
                        if not df_facet.empty:
                            sns.stripplot(
                                data=df_facet,
                                x='Energy_Type',
                                y='Energy_Value',
                                hue=hue,
                                order=order,
                                hue_order=hue_order,
                                dodge=side_by_side,
                                marker=marker,
                                palette=['black']*len(hue_order) if hue else None,
                                color='black' if not hue else None,
                                size=8,
                                linewidth=0.5,
                                edgecolor='white',
                                ax=ax,
                                jitter=False,
                                legend=False
                            )
            
            # Merge highlight handles into the FacetGrid's figure-level legend
            if legend_handles and g.axes.size > 0:
                from matplotlib.patches import Patch
                existing_handles, existing_labels, legend_title = [], [], (hue or '')
                _fg_legend = getattr(g, '_legend', None)
                if _fg_legend is not None:
                    existing_handles = list(_fg_legend.legend_handles)
                    existing_labels = [t.get_text() for t in _fg_legend.get_texts()]
                    legend_title = _fg_legend.get_title().get_text()
                    # Remove the seaborn-placed legend before rebuilding it
                    _fg_legend.remove()
                    g._legend = None
                # Blank patch used as a visual section separator
                blank = Patch(visible=False, label='')
                divider = Patch(visible=False, label='― Highlights ―')
                combined_handles = existing_handles + [blank, divider] + legend_handles
                combined_labels = (
                    existing_labels
                    + ['', '― Highlights ―']
                    + [h.get_label() for h in legend_handles]
                )
                new_legend = g.fig.legend(
                    handles=combined_handles,
                    labels=combined_labels,
                    title=legend_title,
                    loc=legend_loc,
                    bbox_to_anchor=legend_bbox_to_anchor,
                    frameon=True,
                    fontsize='small',
                    title_fontsize='small',
                )
                # Bold the section-divider text
                for text in new_legend.get_texts():
                    if text.get_text().startswith('―'):
                        text.set_fontweight('bold')
                g._legend = new_legend
                combined_legend = True

        g.set_axis_labels(x_label, y_label)
        boxplots = 'Energy Boxplots' if x_label == 'Energy Type' else 'Boxplots'
        self._set_grid_suptitle(g, f'Categorical {boxplots} ({df_source.capitalize()})', fontsize=14)
        # Reserve room on the right so the combined legend (original hue
        # handles + highlight markers, which is wider/taller than
        # seaborn's default legend) doesn't overlap the rightmost facet
        # column. Both this margin and the legend anchor are caller
        # -configurable via subplots_right / legend_bbox_to_anchor /
        # legend_loc so the gap (or lack thereof) between the plots and
        # the legend can be tuned directly from the call site. It goes
        # after the suptitle, whose tight_layout would undo it.
        if combined_legend and subplots_right is not None:
            g.fig.subplots_adjust(right=subplots_right)

        fname_suffix = f"col_{col}" if col else ""
        fname_suffix += f"_row_{row}" if row else ""
        fname_suffix += f"_hue_{hue}" if hue else ""
        fname_suffix = re.sub(r'[<>:"/\\|?*]', '_', fname_suffix)  # such as those of plot_pareto_front

        filename_context = self._build_filename_template_context(
            df=df,
            extra_context={
                'plot': 'categorical_boxplots',
                'df_source': df_source,
                'row_dim': row or 'none',
                'col_dim': col or 'none',
                'hue_dim': hue or 'none',
            },
        )
        fname_plot = self._resolve_output_filename(
            out_dir=out_dir,
            default_filename=f'plot_categorical_boxplots_{df_source}_{fname_suffix}.png',
            filename_template=filename_template,
            template_context=filename_context,
            context='plot_categorical_boxplots',
        )
        os.makedirs(os.path.dirname(fname_plot), exist_ok=True)
        with plt.rc_context(_THIN_HATCHES):
            g.savefig(fname_plot, dpi=300, bbox_inches='tight')
        g.saved_path = fname_plot
        plt.close(g.fig)
        print(f'  Categorical boxplot saved: {fname_plot}')
        return g

    @figure_texts.whole_legends()
    def plot_parametric_scatter(
            self,
            x: str,
            y: str,
            df_source: str='parametric',
            hue: str=None,
            style: str=None,
            size: str=None,
            col: str=None,
            row: str=None,
            add_trend: str=None,
            out_dir: str='.',
            normalize_per_m2: bool=False,
            alpha: float=0.75,
            height: float=4,
            aspect: float=1.2,
            figsize: tuple=None,
            subplot_order_mode: Literal['auto', 'alphabetical', 'ascending', 'descending', 'custom'] = 'auto',
            subplot_order_custom: Optional[dict] = None,
            subplot_order_case_sensitive: bool = False,
            data_filter: Optional[dict] = None,
            data_filter_case_sensitive: bool = False,
            data_filter_strict: bool = True,
            data_filter_on_empty: Literal['error', 'warn', 'ignore'] = 'error',
            filename_template: str = None,
    ):
        """Generates a scatter plot (optionally faceted) for parametric/optimisation outputs.
        
        :param x: Column name for the X axis.
        :param y: Column name for the Y axis.
        :param df_source: 'parametric' or 'optimisation'.
        :param hue: Optional grouping column for point colour.
        :param style: Optional grouping column for point marker. Without it, each group of ``hue`` has a marker beside
            its colour (since 2026-12-31).
        :param size: Optional grouping column for point size.
        :param col: Optional faceting column.
        :param row: Optional faceting row.
        :param add_trend: Optional trend line ('linear' or 'lowess'), if both axes are numeric.
        :param out_dir: Output directory for saving the figure.
        :param normalize_per_m2: Normalize energy-like axes to kWh/m2 (if possible).
        :param alpha: Point transparency.
        :param height: Height (inches) of each facet.
        :param aspect: Width/height ratio of each facet.
        :param figsize: Optional full-figure size override (width, height). A legend that takes more than half
            of the width goes at its right, and the image is wider.
        :param filename_template: Optional output filename pattern using
            ``str.format`` (for example
            ``'scatter_{df_source}_{x}_vs_{y}_{building_type}.png'``).
            Mapping-category placeholders are available when present in the
            filtered data.
        :return: seaborn FacetGrid.
        
        Parameters
        ----------
        subplot_order_mode : Any
            Order of the subplots: 'auto' (default, that of the data), 'alphabetical', 'ascending', 'descending'
            (numeric if all the values are numbers) or 'custom' (that of subplot_order_custom).
        subplot_order_custom : Any
            Only with subplot_order_mode='custom': dict with the values in order of 'row' and/or 'col'; the values
            that it leaves out go last.
        subplot_order_case_sensitive : Any
            If True, the case of the texts counts when they are sorted or matched with subplot_order_custom (False by
            default).
        data_filter : Any
            Rows to use: a dict with any of the keys 'include' and 'exclude' ({column: value, list of values or dict
            of operators such as 'between', 'ge' or 'contains'}) and 'query' (one or several expressions of
            DataFrame.query). None (default) uses all.
        data_filter_case_sensitive : Any
            If True, the texts of data_filter must match the case of the data (False by default).
        data_filter_strict : Any
            If True (default), a column of data_filter that is not in the data raises a KeyError; if False, it is
            ignored.
        data_filter_on_empty : Any
            What to do if no row is left: 'error' (default, a ValueError), 'warn' (a printed message) or 'ignore'.
        
        Usage
        -----
        Use `PlottingMixin.plot_parametric_scatter` within ACCIM parametric and optimisation workflows.
        """
        try:
            import seaborn as sns
        except ImportError:
            print('[!] Seaborn is required for plot_parametric_scatter. Please pip install seaborn.')
            return

        allowed_trends = {None, 'linear', 'lowess'}
        if add_trend not in allowed_trends:
            raise ValueError("add_trend must be one of: None, 'linear', 'lowess'")

        df = self._get_plot_source_df(df_source=df_source)
        x = self._resolve_plot_axis_column(x, list(df.columns))
        y = self._resolve_plot_axis_column(y, list(df.columns))
        required_cols = [x, y]
        optional_cols = [hue, style, size, col, row]

        missing = [c for c in required_cols if c not in df.columns]
        if missing:
            raise KeyError(f'Missing required columns for scatter plot: {missing}')

        missing_optional = [c for c in optional_cols if c and c not in df.columns]
        if missing_optional:
            raise KeyError(f'Missing optional columns for scatter plot: {missing_optional}')

        (df, _) = self._apply_plot_data_filter(
            df=df,
            data_filter=data_filter,
            data_filter_case_sensitive=data_filter_case_sensitive,
            data_filter_strict=data_filter_strict,
            data_filter_on_empty=data_filter_on_empty,
            context=f'plot_parametric_scatter[{df_source}]',
        )

        (df, unit_map) = self._normalise_plot_columns(
            df=df, columns=[x, y] + [c for c in (hue, size) if c], normalize_per_m2=normalize_per_m2,
            df_source=df_source)
        # The legend has the name of the column: that of an energy says its unit
        legend_columns = {}
        for column in (hue, size):
            legend_columns[column] = f'{column} ({unit_map[column]})' if unit_map.get(column) else column
            if column:
                df[legend_columns[column]] = df[column]
        if add_trend is not None and not all(pd.api.types.is_numeric_dtype(df[column]) for column in (x, y)):
            print(f'[!] plot_parametric_scatter: no trend line, since {x!r} or {y!r} is not numeric.')
            add_trend = None

        subplot_orders = self._resolve_subplot_dimension_orders(
            dimension_values=self._collect_subplot_dimension_values(df=df, row=row, col=col),
            subplot_order_mode=subplot_order_mode,
            subplot_order_custom=subplot_order_custom,
            subplot_order_case_sensitive=subplot_order_case_sensitive,
            context='plot_parametric_scatter',
        )

        os.makedirs(out_dir, exist_ok=True)
        relplot_kwargs = {
            'data': df,
            'x': x,
            'y': y,
            'hue': legend_columns[hue],
            'style': style,
            'size': legend_columns[size],
            'col': col,
            'row': row,
            'kind': 'scatter',
            'alpha': alpha,
            'height': height,
            'aspect': aspect,
        }
        groups = _groups(df[hue]) if hue else []
        if groups:
            relplot_kwargs.update(hue_order=groups, palette=_level_colours(groups))
            if style is None:
                relplot_kwargs.update(style=legend_columns[hue], style_order=groups,
                                      markers=_second_cue(groups, GROUP_MARKERS))
        if 'row' in subplot_orders:
            relplot_kwargs['row_order'] = subplot_orders['row']
        if 'col' in subplot_orders:
            relplot_kwargs['col_order'] = subplot_orders['col']

        g = sns.relplot(**relplot_kwargs)
        _set_grid_size(g, figsize)

        if add_trend is not None:
            if g.axes_dict:
                for facet_key, ax in g.axes_dict.items():
                    mask = pd.Series(True, index=df.index)
                    if row and col:
                        mask &= (df[row] == facet_key[0]) & (df[col] == facet_key[1])
                    elif row:
                        mask &= (df[row] == facet_key)
                    elif col:
                        mask &= (df[col] == facet_key)
                    df_facet = df[mask]
                    if len(df_facet) < 2:
                        continue
                    sns.regplot(
                        data=df_facet,
                        x=x,
                        y=y,
                        scatter=False,
                        lowess=(add_trend == 'lowess'),
                        ax=ax,
                        line_kws={'color': '#111111', 'lw': 1.2, 'alpha': 0.9},
                    )
            else:
                sns.regplot(
                    data=df,
                    x=x,
                    y=y,
                    scatter=False,
                    lowess=(add_trend == 'lowess'),
                    ax=g.ax,
                    line_kws={'color': '#111111', 'lw': 1.2, 'alpha': 0.9},
                )

        x_label = f"{x} ({unit_map[x]})" if unit_map.get(x) else x
        y_label = f"{y} ({unit_map[y]})" if unit_map.get(y) else y
        g.set_axis_labels(x_label, y_label)

        title = f"Scatter Plot ({df_source.capitalize()})"
        if add_trend:
            title += f" | Trend: {add_trend}"
        self._set_grid_suptitle(g, title, fontsize=13)

        filename_context = self._build_filename_template_context(
            df=df,
            extra_context={
                'plot': 'parametric_scatter',
                'df_source': df_source,
                'x': x,
                'y': y,
                'row_dim': row or 'none',
                'col_dim': col or 'none',
                'hue_dim': hue or 'none',
                'style_dim': style or 'none',
                'size_dim': size or 'none',
                'trend': add_trend or 'none',
            },
        )
        fname = self._resolve_output_filename(
            out_dir=out_dir,
            default_filename=f"plot_parametric_scatter_{df_source}_{self._safe_plot_token(x)}_vs_{self._safe_plot_token(y)}.png",
            filename_template=filename_template,
            template_context=filename_context,
            context='plot_parametric_scatter',
        )
        os.makedirs(os.path.dirname(fname), exist_ok=True)
        g.savefig(fname, dpi=300, bbox_inches='tight')
        g.saved_path = fname
        plt.close(g.fig)
        print(f'  Parametric scatter plot saved: {fname}')
        return g

    @figure_texts.whole_legends()
    def plot_parametric_lines(
            self,
            x: str,
            y_vars: list=None,
            df_source: str='parametric',
            hue: str='epw',
            style: str=None,
            units: str=None,
            col: str='idf',
            row: str=None,
            estimator: str='mean',
            errorbar=('ci', 95),
            markers: bool=True,
            dashes: bool=False,
            out_dir: str='.',
            normalize_per_m2: bool=False,
            height: float=4,
            aspect: float=1.2,
            figsize: tuple=None,
            sort_x: bool=True,
            subplot_order_mode: Literal['auto', 'alphabetical', 'ascending', 'descending', 'custom'] = 'auto',
            subplot_order_custom: Optional[dict] = None,
            subplot_order_case_sensitive: bool = False,
            data_filter: Optional[dict] = None,
            data_filter_case_sensitive: bool = False,
            data_filter_strict: bool = True,
            data_filter_on_empty: Literal['error', 'warn', 'ignore'] = 'error',
            filename_template: str = None,
    ) -> dict:
        """Generates one or more line plots to inspect trends against a swept parameter.
        
        :param x: Column name for the X axis.
        :param y_vars: List of output columns to plot. If None, the first energy column with 'Heating' in its name and
            the first one with 'Cooling'.
        :param df_source: 'parametric' or 'optimisation'.
        :param hue: Optional grouping column for colour.
        :param style: Optional grouping column for line style. Without it, the markers and the dashes are those of the
            groups of ``hue``.
        :param units: Optional column used as line units (useful when estimator=None).
        :param col: Optional faceting column.
        :param row: Optional faceting row.
        :param estimator: Aggregation estimator (e.g., 'mean', 'median') or None for raw traces.
        :param errorbar: Seaborn errorbar specification, or None for no band. Falls back to legacy ci= when needed.
        :param markers: Show markers at sampled X locations, one for each value of ``style`` or, without ``style``, of
            ``hue`` (since 2026-12-31: the colours alone are not enough for every reader). A single group has none.
        :param dashes: Use a dash for each value of ``style`` or, without ``style``, of ``hue``.
        :param out_dir: Output directory for saving figures.
        :param normalize_per_m2: Normalize energy-like Y columns to kWh/m2 (if possible).
        :param height: Height (inches) of each facet.
        :param aspect: Width/height ratio of each facet.
        :param figsize: Optional full-figure size override (width, height). A legend that takes more than half
            of the width goes at its right, and the image is wider.
        :param sort_x: Sort X values before plotting lines.
        :param filename_template: Optional output filename pattern using
            ``str.format``. Because this method can save multiple figures (one
            per ``y_var``), include ``{y_var}`` (for example
            ``'lines_{df_source}_{y_var}_by_{x}_{city}.png'``).
        :return: dict mapping each y_var to its saved PNG file path.
        
        Parameters
        ----------
        subplot_order_mode : Any
            Order of the subplots: 'auto' (default, that of the data), 'alphabetical', 'ascending', 'descending'
            (numeric if all the values are numbers) or 'custom' (that of subplot_order_custom).
        subplot_order_custom : Any
            Only with subplot_order_mode='custom': dict with the values in order of 'row' and/or 'col'; the values
            that it leaves out go last.
        subplot_order_case_sensitive : Any
            If True, the case of the texts counts when they are sorted or matched with subplot_order_custom (False by
            default).
        data_filter : Any
            Rows to use: a dict with any of the keys 'include' and 'exclude' ({column: value, list of values or dict
            of operators such as 'between', 'ge' or 'contains'}) and 'query' (one or several expressions of
            DataFrame.query). None (default) uses all.
        data_filter_case_sensitive : Any
            If True, the texts of data_filter must match the case of the data (False by default).
        data_filter_strict : Any
            If True (default), a column of data_filter that is not in the data raises a KeyError; if False, it is
            ignored.
        data_filter_on_empty : Any
            What to do if no row is left: 'error' (default, a ValueError), 'warn' (a printed message) or 'ignore'.
        
        Usage
        -----
        Use `PlottingMixin.plot_parametric_lines` within ACCIM parametric and optimisation workflows.
        """
        try:
            import seaborn as sns
        except ImportError:
            print('[!] Seaborn is required for plot_parametric_lines. Please pip install seaborn.')
            return {}

        df = self._get_plot_source_df(df_source=df_source)
        if x not in df.columns:
            raise KeyError(f"Column '{x}' not found in dataframe.")

        if y_vars is None:
            y_vars = self._heating_and_cooling_columns(df)
            if not y_vars:
                raise ValueError('Heating/Cooling columns not found and y_vars was not provided.')

        missing_y = [y_var for y_var in y_vars if y_var not in df.columns]
        if missing_y:
            raise KeyError(f'Missing y_vars columns: {missing_y}')

        optional_cols = [hue, style, units, col, row]
        missing_optional = [c for c in optional_cols if c and c not in df.columns]
        if missing_optional:
            raise KeyError(f'Missing optional columns for line plot: {missing_optional}')

        (df, _) = self._apply_plot_data_filter(
            df=df,
            data_filter=data_filter,
            data_filter_case_sensitive=data_filter_case_sensitive,
            data_filter_strict=data_filter_strict,
            data_filter_on_empty=data_filter_on_empty,
            context=f'plot_parametric_lines[{df_source}]',
        )

        (df, unit_map) = self._normalise_plot_columns(df=df, columns=[x] + list(y_vars), normalize_per_m2=normalize_per_m2, df_source=df_source)
        subplot_orders = self._resolve_subplot_dimension_orders(
            dimension_values=self._collect_subplot_dimension_values(df=df, row=row, col=col),
            subplot_order_mode=subplot_order_mode,
            subplot_order_custom=subplot_order_custom,
            subplot_order_case_sensitive=subplot_order_case_sensitive,
            context='plot_parametric_lines',
        )
        os.makedirs(out_dir, exist_ok=True)

        groups = _groups(df[hue]) if hue else []
        saved = {}
        seen_output_paths = set()
        for y_var in y_vars:
            relplot_kwargs = {
                'data': df,
                'x': x,
                'y': y_var,
                'hue': hue,
                'style': style,
                'units': units,
                'col': col,
                'row': row,
                'kind': 'line',
                'estimator': estimator,
                'markers': markers,
                'dashes': dashes,
                'sort': sort_x,
                'height': height,
                'aspect': aspect,
            }
            if groups:
                relplot_kwargs.update(hue_order=groups, palette=_level_colours(groups))
                if style is None:
                    relplot_kwargs.update(
                        style=hue, style_order=groups,
                        markers=_second_cue(groups, GROUP_MARKERS) if markers is True else markers,
                        dashes=_second_cue(groups, GROUP_DASHES) if dashes is True else dashes)
            if 'row' in subplot_orders:
                relplot_kwargs['row_order'] = subplot_orders['row']
            if 'col' in subplot_orders:
                relplot_kwargs['col_order'] = subplot_orders['col']

            relplot_kwargs['errorbar'] = errorbar  # also None: seaborn draws a band if it is not given

            try:
                g = sns.relplot(**relplot_kwargs)
            except TypeError as err:
                # Compatibility fallback for seaborn<0.12 where errorbar= is unavailable.
                if 'errorbar' not in str(err):
                    raise
                relplot_kwargs.pop('errorbar', None)
                if isinstance(errorbar, tuple) and len(errorbar) == 2 and str(errorbar[0]).lower() == 'ci':
                    relplot_kwargs['ci'] = errorbar[1]
                elif errorbar is None or isinstance(errorbar, (int, float)):
                    relplot_kwargs['ci'] = errorbar
                g = sns.relplot(**relplot_kwargs)
            _set_grid_size(g, figsize)

            x_label = f"{x} ({unit_map[x]})" if unit_map.get(x) else x
            y_label = f"{y_var} ({unit_map[y_var]})" if unit_map.get(y_var) else y_var
            g.set_axis_labels(x_label, y_label)
            self._set_grid_suptitle(g, f"Parametric Line Plot ({df_source.capitalize()}) - {y_var}", fontsize=13)

            filename_context = self._build_filename_template_context(
                df=df,
                extra_context={
                    'plot': 'parametric_lines',
                    'df_source': df_source,
                    'x': x,
                    'y_var': y_var,
                    'row_dim': row or 'none',
                    'col_dim': col or 'none',
                    'hue_dim': hue or 'none',
                    'style_dim': style or 'none',
                },
            )
            fname = self._resolve_output_filename(
                out_dir=out_dir,
                default_filename=f"plot_parametric_lines_{df_source}_{self._safe_plot_token(y_var)}_by_{self._safe_plot_token(x)}.png",
                filename_template=filename_template,
                template_context=filename_context,
                context='plot_parametric_lines',
            )
            self._ensure_unique_output_path(
                output_path=fname,
                seen_output_paths=seen_output_paths,
                context='plot_parametric_lines',
            )
            os.makedirs(os.path.dirname(fname), exist_ok=True)
            g.savefig(fname, dpi=300, bbox_inches='tight')
            plt.close(g.fig)
            print(f'  Parametric line plot saved: {fname}')
            saved[y_var] = fname

        return saved

    @staticmethod
    def _one_colour_bar(fig, axes, mappable, label: str, **kwargs) -> None:
        """Draw one colour bar for all the subplots of a figure, at their right, and lay the figure out.

        Parameters
        ----------
        fig : matplotlib.figure.Figure
            The figure, whose subplots are already drawn.
        axes : numpy.ndarray
            Its subplots, as ``plt.subplots`` returns them.
        mappable : Any
            What the scale is taken from: any of the subplots, since they all have the same one.
        label : str
            The magnitude and its unit.
        kwargs : Any
            Other arguments of ``Figure.colorbar``.

        Usage
        -----
        Internal helper of the figures with ``share_color_scale``.

        Examples
        --------
        PlottingMixin._one_colour_bar(fig, axes, mesh, 'Heating:Electricity (kWh)')
        """
        (width, height) = fig.get_size_inches()
        fig.tight_layout(rect=(0, 0, 1 - 1.1 / width, 0.96))
        boxes = [ax.get_position() for ax in axes.flat]
        (bottom, top) = (min(box.y0 for box in boxes), max(box.y1 for box in boxes))
        size = min(top - bottom, 6 / height)  # in inches, not taller than 6 beside many rows of subplots
        left = max(box.x1 for box in boxes) + 0.2 / width
        cax = fig.add_axes((left, (bottom + top - size) / 2, 0.18 / width, size))
        fig.colorbar(mappable, cax=cax, label=label, **kwargs)

    def plot_parametric_heatmap(
            self,
            x: str,
            y: str,
            z: str,
            df_source: str='parametric',
            aggfunc: str='mean',
            col: str=None,
            row: str=None,
            out_dir: str='.',
            normalize_per_m2: bool=False,
            cmap: str='viridis',
            annot: bool=False,
            fmt: str='.2f',
            figsize: tuple=None,
            vmin: float=None,
            vmax: float=None,
            subplot_order_mode: Literal['auto', 'alphabetical', 'ascending', 'descending', 'custom'] = 'auto',
            subplot_order_custom: Optional[dict] = None,
            subplot_order_case_sensitive: bool = False,
            data_filter: Optional[dict] = None,
            data_filter_case_sensitive: bool = False,
            data_filter_strict: bool = True,
            data_filter_on_empty: Literal['error', 'warn', 'ignore'] = 'error',
            filename_template: str = None,
            share_color_scale: bool = True,
    ) -> str:
        """Creates one or more heatmaps from (x, y) parameter combinations and z values.
        
        :param filename_template: Optional output filename pattern using
            ``str.format`` (for example
            ``'heatmap_{df_source}_{z}_by_{x}_{y}_{building_type}.png'``).
        
        Parameters
        ----------
        aggfunc : Any
            How the values of z in the same cell are joined, as in pandas.pivot_table ('mean' by default).
        col : Any
            Column whose values give the columns of subplots; None (default) makes one column.
        row : Any
            Column whose values give the rows of subplots; None (default) makes one row.
        out_dir : Any
            Path-like value used by this routine.
        normalize_per_m2 : Any
            Boolean or mode flag controlling behaviour.
        cmap : Any
            Name of the colour map of matplotlib ('viridis' by default).
        annot : Any
            If True, the value is written in each cell (False by default).
        fmt : Any
            Format of the values written in the cells ('.2f' by default).
        figsize : Any
            Size of the whole figure, (width, height) in inches; None (default) uses 4.8 x 4.2 per subplot.
        vmin : Any
            Value of the lowest colour; None (default) takes the lowest one of the figure (of each subplot, if
            share_color_scale is False).
        vmax : Any
            Value of the highest colour; None (default) takes the highest one of the figure (of each subplot, if
            share_color_scale is False).
        share_color_scale : Any
            If True (default), all the subplots have the same colour scale, from the lowest value of the figure to the
            highest one, and one colour bar: the same colour is the same value in all of them. If False, each subplot
            has its own scale and its own bar, as until 2026-12-29: it shows better the differences within a subplot
            whose values are much lower than those of the others, but the colours cannot be compared between subplots.
        subplot_order_mode : Any
            Order of the subplots: 'auto' (default, that of the data), 'alphabetical', 'ascending', 'descending'
            (numeric if all the values are numbers) or 'custom' (that of subplot_order_custom).
        subplot_order_custom : Any
            Only with subplot_order_mode='custom': dict with the values in order of 'row' and/or 'col'; the values
            that it leaves out go last.
        subplot_order_case_sensitive : Any
            If True, the case of the texts counts when they are sorted or matched with subplot_order_custom (False by
            default).
        data_filter : Any
            Rows to use: a dict with any of the keys 'include' and 'exclude' ({column: value, list of values or dict
            of operators such as 'between', 'ge' or 'contains'}) and 'query' (one or several expressions of
            DataFrame.query). None (default) uses all.
        data_filter_case_sensitive : Any
            If True, the texts of data_filter must match the case of the data (False by default).
        data_filter_strict : Any
            If True (default), a column of data_filter that is not in the data raises a KeyError; if False, it is
            ignored.
        data_filter_on_empty : Any
            What to do if no row is left: 'error' (default, a ValueError), 'warn' (a printed message) or 'ignore'.
        
        Usage
        -----
        Use `PlottingMixin.plot_parametric_heatmap` within ACCIM parametric and optimisation workflows.
        """
        try:
            import seaborn as sns
        except ImportError:
            print('[!] Seaborn is required for plot_parametric_heatmap. Please pip install seaborn.')
            return ''

        df = self._get_plot_source_df(df_source=df_source)
        required_cols = [x, y, z]
        missing = [c for c in required_cols if c not in df.columns]
        if missing:
            raise KeyError(f'Missing required columns for heatmap: {missing}')

        optional_cols = [col, row]
        missing_optional = [c for c in optional_cols if c and c not in df.columns]
        if missing_optional:
            raise KeyError(f'Missing optional columns for heatmap: {missing_optional}')

        (df, _) = self._apply_plot_data_filter(
            df=df,
            data_filter=data_filter,
            data_filter_case_sensitive=data_filter_case_sensitive,
            data_filter_strict=data_filter_strict,
            data_filter_on_empty=data_filter_on_empty,
            context=f'plot_parametric_heatmap[{df_source}]',
        )

        (df, unit_map) = self._normalise_plot_columns(df=df, columns=[x, y, z], normalize_per_m2=normalize_per_m2, df_source=df_source)
        os.makedirs(out_dir, exist_ok=True)

        row_values = list(pd.unique(df[row].dropna())) if row else [None]
        col_values = list(pd.unique(df[col].dropna())) if col else [None]
        if len(row_values) == 0:
            row_values = [None]
        if len(col_values) == 0:
            col_values = [None]

        subplot_orders = self._resolve_subplot_dimension_orders(
            dimension_values={
                'row': row_values if row else None,
                'col': col_values if col else None,
            },
            subplot_order_mode=subplot_order_mode,
            subplot_order_custom=subplot_order_custom,
            subplot_order_case_sensitive=subplot_order_case_sensitive,
            context='plot_parametric_heatmap',
        )
        if row and 'row' in subplot_orders:
            row_values = subplot_orders['row']
        if col and 'col' in subplot_orders:
            col_values = subplot_orders['col']

        n_rows = len(row_values)
        n_cols = len(col_values)
        if figsize is None:
            figsize = (4.8 * n_cols, 4.2 * n_rows)

        # The table of each subplot (None without data), before drawing them: the colour scale is that of all of them
        pivots = {}
        for (i, row_val) in enumerate(row_values):
            for (j, col_val) in enumerate(col_values):
                mask = pd.Series(True, index=df.index)
                if row:
                    mask &= df[row] == row_val
                if col:
                    mask &= df[col] == col_val
                df_facet = df.loc[mask, [x, y, z]].dropna()
                pivots[i, j] = None if df_facet.empty else pd.pivot_table(
                    df_facet, index=y, columns=x, values=z, aggfunc=aggfunc).sort_index(axis=0).sort_index(axis=1)
        drawn = [pivot_df.to_numpy(dtype=float) for pivot_df in pivots.values()
                 if pivot_df is not None and not pivot_df.empty]
        one_scale = share_color_scale and len(drawn) > 1
        if one_scale:
            vmin = min(np.nanmin(values) for values in drawn) if vmin is None else vmin
            vmax = max(np.nanmax(values) for values in drawn) if vmax is None else vmax
            (vmin, vmax) = _colour_range(vmin, vmax)

        (fig, axes) = plt.subplots(n_rows, n_cols, figsize=figsize, squeeze=False)
        for (i, row_val) in enumerate(row_values):
            for (j, col_val) in enumerate(col_values):
                ax = axes[i][j]
                pivot_df = pivots[i, j]
                if pivot_df is None or pivot_df.empty:
                    ax.text(0.5, 0.5, 'No data' if pivot_df is None else 'No pivot data', ha='center', va='center',
                            transform=ax.transAxes)
                    ax.set_axis_off()
                    continue

                sns.heatmap(
                    pivot_df,
                    ax=ax,
                    cmap=cmap,
                    annot=annot,
                    fmt=fmt,
                    vmin=vmin,
                    vmax=vmax,
                    cbar=not one_scale,
                )

                x_label = f"{x} ({unit_map[x]})" if unit_map.get(x) else x
                y_label = f"{y} ({unit_map[y]})" if unit_map.get(y) else y
                ax.set_xlabel(x_label)
                ax.set_ylabel(y_label)

                title_parts = []
                if row:
                    title_parts.append(f'{row}={row_val}')
                if col:
                    title_parts.append(f'{col}={col_val}')
                if title_parts:
                    ax.set_title(' | '.join(title_parts), fontsize=10)

        z_label = f"{z} ({unit_map[z]})" if unit_map.get(z) else z
        fig.suptitle(f'Parametric Heatmap ({df_source.capitalize()}) - {z_label}', fontsize=13)
        if one_scale:
            self._one_colour_bar(fig, axes, next(ax.collections[0] for ax in axes.flat if ax.collections), z_label)
        else:
            fig.tight_layout(rect=(0, 0, 1, 0.96))

        filename_context = self._build_filename_template_context(
            df=df,
            extra_context={
                'plot': 'parametric_heatmap',
                'df_source': df_source,
                'x': x,
                'y': y,
                'z': z,
                'row_dim': row or 'none',
                'col_dim': col or 'none',
                'aggfunc': aggfunc,
            },
        )
        fname = self._resolve_output_filename(
            out_dir=out_dir,
            default_filename=f'plot_parametric_heatmap_{df_source}_{self._safe_plot_token(z)}_by_{self._safe_plot_token(x)}_{self._safe_plot_token(y)}.png',
            filename_template=filename_template,
            template_context=filename_context,
            context='plot_parametric_heatmap',
        )
        os.makedirs(os.path.dirname(fname), exist_ok=True)
        fig.savefig(fname, dpi=300, bbox_inches='tight')
        plt.close(fig)
        print(f'  Parametric heatmap saved: {fname}')
        return fname

    def plot_parametric_contour(
            self,
            x: str,
            y: str,
            z: str,
            df_source: str='parametric',
            col: str=None,
            row: str=None,
            levels: int=12,
            filled: bool=True,
            out_dir: str='.',
            normalize_per_m2: bool=False,
            cmap: str='viridis',
            scatter_overlay: bool=True,
            figsize: tuple=None,
            subplot_order_mode: Literal['auto', 'alphabetical', 'ascending', 'descending', 'custom'] = 'auto',
            subplot_order_custom: Optional[dict] = None,
            subplot_order_case_sensitive: bool = False,
            data_filter: Optional[dict] = None,
            data_filter_case_sensitive: bool = False,
            data_filter_strict: bool = True,
            data_filter_on_empty: Literal['error', 'warn', 'ignore'] = 'error',
            filename_template: str = None,
            share_color_scale: bool = True,
    ) -> str:
        """Creates contour (or filled contour) plots from numeric x, y, z columns.

        If several rows of a subplot have the same x and y, the contours are those of the mean of their z, and a
        message says how many rows and points there are.
        
        :param filename_template: Optional output filename pattern using
            ``str.format`` (for example
            ``'contour_{df_source}_{z}_by_{x}_{y}_{building_type}.png'``).
        
        Parameters
        ----------
        col : Any
            Column whose values give the columns of subplots; None (default) makes one column.
        row : Any
            Column whose values give the rows of subplots; None (default) makes one row.
        levels : Any
            Number of levels of the contours, or a list with them (12 by default).
        out_dir : Any
            Path-like value used by this routine.
        normalize_per_m2 : Any
            Boolean or mode flag controlling behaviour.
        cmap : Any
            Name of the colour map of matplotlib ('viridis' by default).
        scatter_overlay : Any
            If True (default), the simulations are drawn as points on the contours.
        figsize : Any
            Size of the whole figure, (width, height) in inches; None (default) uses 5.2 x 4.6 per subplot.
        share_color_scale : Any
            If True (default), all the subplots have the same colour scale, from the lowest value of the figure to the
            highest one, and one colour bar: the same colour is the same value in all of them. If False, each subplot
            has its own scale and its own bar, as until 2026-12-29: it shows better the differences within a subplot
            whose values are much lower than those of the others, but the colours cannot be compared between subplots.
        subplot_order_mode : Any
            Order of the subplots: 'auto' (default, that of the data), 'alphabetical', 'ascending', 'descending'
            (numeric if all the values are numbers) or 'custom' (that of subplot_order_custom).
        subplot_order_custom : Any
            Only with subplot_order_mode='custom': dict with the values in order of 'row' and/or 'col'; the values
            that it leaves out go last.
        subplot_order_case_sensitive : Any
            If True, the case of the texts counts when they are sorted or matched with subplot_order_custom (False by
            default).
        data_filter : Any
            Rows to use: a dict with any of the keys 'include' and 'exclude' ({column: value, list of values or dict
            of operators such as 'between', 'ge' or 'contains'}) and 'query' (one or several expressions of
            DataFrame.query). None (default) uses all.
        data_filter_case_sensitive : Any
            If True, the texts of data_filter must match the case of the data (False by default).
        data_filter_strict : Any
            If True (default), a column of data_filter that is not in the data raises a KeyError; if False, it is
            ignored.
        data_filter_on_empty : Any
            What to do if no row is left: 'error' (default, a ValueError), 'warn' (a printed message) or 'ignore'.
        
        Usage
        -----
        Use `PlottingMixin.plot_parametric_contour` within ACCIM parametric and optimisation workflows.
        """
        df = self._get_plot_source_df(df_source=df_source)
        required_cols = [x, y, z]
        missing = [c for c in required_cols if c not in df.columns]
        if missing:
            raise KeyError(f'Missing required columns for contour plot: {missing}')

        for c in required_cols:
            if not pd.api.types.is_numeric_dtype(df[c]):
                raise TypeError(f"Column '{c}' must be numeric for contour plotting.")

        optional_cols = [col, row]
        missing_optional = [c for c in optional_cols if c and c not in df.columns]
        if missing_optional:
            raise KeyError(f'Missing optional columns for contour plot: {missing_optional}')

        (df, _) = self._apply_plot_data_filter(
            df=df,
            data_filter=data_filter,
            data_filter_case_sensitive=data_filter_case_sensitive,
            data_filter_strict=data_filter_strict,
            data_filter_on_empty=data_filter_on_empty,
            context=f'plot_parametric_contour[{df_source}]',
        )

        (df, unit_map) = self._normalise_plot_columns(df=df, columns=[x, y, z], normalize_per_m2=normalize_per_m2, df_source=df_source)
        os.makedirs(out_dir, exist_ok=True)

        row_values = list(pd.unique(df[row].dropna())) if row else [None]
        col_values = list(pd.unique(df[col].dropna())) if col else [None]
        if len(row_values) == 0:
            row_values = [None]
        if len(col_values) == 0:
            col_values = [None]

        subplot_orders = self._resolve_subplot_dimension_orders(
            dimension_values={
                'row': row_values if row else None,
                'col': col_values if col else None,
            },
            subplot_order_mode=subplot_order_mode,
            subplot_order_custom=subplot_order_custom,
            subplot_order_case_sensitive=subplot_order_case_sensitive,
            context='plot_parametric_contour',
        )
        if row and 'row' in subplot_orders:
            row_values = subplot_orders['row']
        if col and 'col' in subplot_orders:
            col_values = subplot_orders['col']

        n_rows = len(row_values)
        n_cols = len(col_values)
        if figsize is None:
            figsize = (5.2 * n_cols, 4.6 * n_rows)

        # The points of each subplot, before drawing them: the colour scale is that of all of them
        facets = {}
        for (i, row_val) in enumerate(row_values):
            for (j, col_val) in enumerate(col_values):
                mask = pd.Series(True, index=df.index)
                if row:
                    mask &= df[row] == row_val
                if col:
                    mask &= df[col] == col_val
                df_facet = df.loc[mask, [x, y, z]].dropna()
                if df_facet.duplicated([x, y]).any():  # the triangulation would take the first one of each point
                    n_rows_facet = len(df_facet)
                    df_facet = df_facet.groupby([x, y], as_index=False)[z].mean()
                    print(f'[!] plot_parametric_contour: {n_rows_facet} rows in {len(df_facet)} points ({x}, {y}): the '
                          'mean of the rows of each point is drawn. Use data_filter, row or col to tell them apart.')
                facets[i, j] = df_facet
        one_scale = share_color_scale and sum(not facet.empty for facet in facets.values()) > 1
        norm = None
        if one_scale:
            values = pd.concat([facet[z] for facet in facets.values()])
            if np.ndim(levels) == 0:
                levels = _contour_levels(float(values.min()), float(values.max()), int(levels))
            norm = Normalize(*_colour_range(min(levels), max(levels)))

        (fig, axes) = plt.subplots(n_rows, n_cols, figsize=figsize, squeeze=False)
        (contours, points) = ([], [])  # (the colour bar of the figure is that of the contours, if there are any)
        for (i, row_val) in enumerate(row_values):
            for (j, col_val) in enumerate(col_values):
                ax = axes[i][j]
                df_facet = facets[i, j]
                if df_facet.empty:
                    ax.text(0.5, 0.5, 'No data', ha='center', va='center', transform=ax.transAxes)
                    ax.set_axis_off()
                    continue

                contour = None
                if len(df_facet) < 3 or df_facet[x].nunique() < 2 or df_facet[y].nunique() < 2:
                    ax.set_title('Fallback scatter (insufficient points)', fontsize=9)
                else:
                    try:
                        draw = ax.tricontourf if filled else ax.tricontour
                        contour = draw(df_facet[x], df_facet[y], df_facet[z], levels=levels, cmap=cmap, norm=norm)
                    except Exception:
                        ax.set_title('Fallback scatter', fontsize=9)
                if contour is None:
                    drawn = ax.scatter(df_facet[x], df_facet[y], c=df_facet[z], cmap=cmap, norm=norm, s=35, alpha=0.85)
                    points.append(drawn)
                else:
                    drawn = contour
                    contours.append(contour)
                    if scatter_overlay:  # (with a white edge, to be seen on the dark colours)
                        ax.scatter(df_facet[x], df_facet[y], c='#111111', s=16, alpha=0.75, edgecolors='white',
                                   linewidths=0.5)
                if not one_scale:
                    fig.colorbar(drawn, ax=ax, pad=0.02, shrink=0.85)

                x_label = f"{x} ({unit_map[x]})" if unit_map.get(x) else x
                y_label = f"{y} ({unit_map[y]})" if unit_map.get(y) else y
                ax.set_xlabel(x_label)
                ax.set_ylabel(y_label)

                facet_title_parts = []
                if row:
                    facet_title_parts.append(f'{row}={row_val}')
                if col:
                    facet_title_parts.append(f'{col}={col_val}')
                if facet_title_parts:
                    base_title = ax.get_title()
                    prefix = ' | '.join(facet_title_parts)
                    ax.set_title(f'{prefix}\n{base_title}' if base_title else prefix, fontsize=9)

        z_label = f"{z} ({unit_map[z]})" if unit_map.get(z) else z
        fig.suptitle(f'Parametric Contour ({df_source.capitalize()}) - {z_label}', fontsize=13)
        if one_scale:  # (a subplot whose values are all between two levels has only one line)
            drawn = max(contours, key=lambda contour: len(contour.levels)) if contours else points[0]
            self._one_colour_bar(fig, axes, drawn, z_label)
        else:
            fig.tight_layout(rect=(0, 0, 1, 0.96))

        filename_context = self._build_filename_template_context(
            df=df,
            extra_context={
                'plot': 'parametric_contour',
                'df_source': df_source,
                'x': x,
                'y': y,
                'z': z,
                'row_dim': row or 'none',
                'col_dim': col or 'none',
                'filled': 'true' if filled else 'false',
            },
        )
        fname = self._resolve_output_filename(
            out_dir=out_dir,
            default_filename=f'plot_parametric_contour_{df_source}_{self._safe_plot_token(z)}_by_{self._safe_plot_token(x)}_{self._safe_plot_token(y)}.png',
            filename_template=filename_template,
            template_context=filename_context,
            context='plot_parametric_contour',
        )
        os.makedirs(os.path.dirname(fname), exist_ok=True)
        fig.savefig(fname, dpi=300, bbox_inches='tight')
        plt.close(fig)
        print(f'  Parametric contour plot saved: {fname}')
        return fname

    @figure_texts.whole_legends()
    def plot_parametric_distributions(
            self,
            x: str,
            y_vars: list=None,
            kind: str='violin',
            df_source: str='parametric',
            hue: str=None,
            col: str=None,
            row: str=None,
            out_dir: str='.',
            normalize_per_m2: bool=False,
            inner: str='box',
            cut: float=0,
            sharey: bool=True,
            show_points: bool=False,
            legend_out: bool=True,
            height: float=4,
            aspect: float=1.2,
            figsize: tuple=None,
            subplot_order_mode: Literal['auto', 'alphabetical', 'ascending', 'descending', 'custom'] = 'auto',
            subplot_order_custom: Optional[dict] = None,
            subplot_order_case_sensitive: bool = False,
            data_filter: Optional[dict] = None,
            data_filter_case_sensitive: bool = False,
            data_filter_strict: bool = True,
            data_filter_on_empty: Literal['error', 'warn', 'ignore'] = 'error',
            filename_template: str = None,
    ) -> dict:
        """Creates categorical distribution plots (violin, boxen, or box) for one or more outputs.
        
        :param filename_template: Optional output filename pattern using
            ``str.format``. Because this method can save multiple figures (one
            per ``y_var``), include ``{y_var}`` (for example
            ``'distribution_{kind}_{y_var}_by_{x}_{city}.png'``).
        
        Parameters
        ----------
        y_vars : Any
            Columns to plot, one figure for each; None (default) takes the first energy column with 'Heating' and the
            first one with 'Cooling' in its name.
        df_source : Any
            Input dataframe used by this routine.
        hue : Any
            Column whose values give the colours; None (default) uses one colour.
        col : Any
            Column whose values give the columns of subplots; None (default) makes one column.
        row : Any
            Column whose values give the rows of subplots; None (default) makes one row.
        out_dir : Any
            Path-like value used by this routine.
        normalize_per_m2 : Any
            Boolean or mode flag controlling behaviour.
        inner : Any
            What is drawn inside the violins, as in seaborn.violinplot ('box' by default); only for kind='violin'.
        cut : Any
            How far the violins go beyond the data, in bandwidths (0 by default, not beyond them); only for
            kind='violin'.
        sharey : Any
            If True (default), the subplots share the vertical axis.
        show_points : Any
            If True, the simulations are drawn as points too (False by default).
        legend_out : Any
            If True (default), the legend is drawn at the right of the subplots, and the image is as wide as it needs.
            If False, it is drawn inside the first one, where it can hide some boxes, as by default until 2026-12-31.
        height : Any
            Height of each subplot, in inches (4 by default).
        aspect : Any
            Width of each subplot divided by its height (1.2 by default).
        figsize : Any
            Size of the whole figure, (width, height) in inches; None (default) leaves that of height and aspect.
            A legend that takes more than half of the width goes at its right, and the image is wider.
        subplot_order_mode : Any
            Order of the subplots: 'auto' (default, that of the data), 'alphabetical', 'ascending', 'descending'
            (numeric if all the values are numbers) or 'custom' (that of subplot_order_custom).
        subplot_order_custom : Any
            Only with subplot_order_mode='custom': dict with the values in order of 'row' and/or 'col'; the values
            that it leaves out go last.
        subplot_order_case_sensitive : Any
            If True, the case of the texts counts when they are sorted or matched with subplot_order_custom (False by
            default).
        data_filter : Any
            Rows to use: a dict with any of the keys 'include' and 'exclude' ({column: value, list of values or dict
            of operators such as 'between', 'ge' or 'contains'}) and 'query' (one or several expressions of
            DataFrame.query). None (default) uses all.
        data_filter_case_sensitive : Any
            If True, the texts of data_filter must match the case of the data (False by default).
        data_filter_strict : Any
            If True (default), a column of data_filter that is not in the data raises a KeyError; if False, it is
            ignored.
        data_filter_on_empty : Any
            What to do if no row is left: 'error' (default, a ValueError), 'warn' (a printed message) or 'ignore'.
        
        Usage
        -----
        Use `PlottingMixin.plot_parametric_distributions` within ACCIM parametric and optimisation workflows.
        """
        try:
            import seaborn as sns
        except ImportError:
            print('[!] Seaborn is required for plot_parametric_distributions. Please pip install seaborn.')
            return {}

        allowed_kinds = {'violin', 'boxen', 'box'}
        if kind not in allowed_kinds:
            raise ValueError(f"kind must be one of {sorted(allowed_kinds)}")

        df = self._get_plot_source_df(df_source=df_source)
        x = self._resolve_plot_axis_column(x, list(df.columns))
        if x not in df.columns:
            raise KeyError(f"Column '{x}' not found in dataframe.")

        if y_vars is None:
            y_vars = self._heating_and_cooling_columns(df)
            if not y_vars:
                raise ValueError('Heating/Cooling columns not found and y_vars was not provided.')
        else:
            y_vars = [self._resolve_plot_axis_column(y_var, list(df.columns)) for y_var in y_vars]

        missing_y = [y_var for y_var in y_vars if y_var not in df.columns]
        if missing_y:
            raise KeyError(f'Missing y_vars columns: {missing_y}')

        optional_cols = [hue, col, row]
        missing_optional = [c for c in optional_cols if c and c not in df.columns]
        if missing_optional:
            raise KeyError(f'Missing optional columns for distribution plot: {missing_optional}')

        (df, _) = self._apply_plot_data_filter(
            df=df,
            data_filter=data_filter,
            data_filter_case_sensitive=data_filter_case_sensitive,
            data_filter_strict=data_filter_strict,
            data_filter_on_empty=data_filter_on_empty,
            context=f'plot_parametric_distributions[{df_source}]',
        )

        (df, unit_map) = self._normalise_plot_columns(df=df, columns=[x] + list(y_vars), normalize_per_m2=normalize_per_m2, df_source=df_source)
        subplot_orders = self._resolve_subplot_dimension_orders(
            dimension_values=self._collect_subplot_dimension_values(df=df, row=row, col=col),
            subplot_order_mode=subplot_order_mode,
            subplot_order_custom=subplot_order_custom,
            subplot_order_case_sensitive=subplot_order_case_sensitive,
            context='plot_parametric_distributions',
        )
        os.makedirs(out_dir, exist_ok=True)

        groups = _groups(df[hue]) if hue else []
        side_by_side = _side_by_side(df, hue, x, row, col)
        saved = {}
        seen_output_paths = set()
        for y_var in y_vars:
            catplot_kwargs = {
                'data': df,
                'x': x,
                'y': y_var,
                'hue': hue,
                'col': col,
                'row': row,
                'kind': kind,
                'dodge': side_by_side,
                'sharey': sharey,
                'legend_out': legend_out,
                'height': height,
                'aspect': aspect,
            }
            if 'row' in subplot_orders:
                catplot_kwargs['row_order'] = subplot_orders['row']
            if 'col' in subplot_orders:
                catplot_kwargs['col_order'] = subplot_orders['col']
            if kind == 'violin':
                catplot_kwargs['inner'] = inner
                catplot_kwargs['cut'] = cut
            if groups:
                catplot_kwargs.update(palette=_fill_colours(groups), hue_order=groups, saturation=1)

            g = _catplot(**catplot_kwargs)
            if groups and hue != x:  # (the axis names the groups if they are those of x)
                _colour_the_keys(g, catplot_kwargs['palette'])
                _hatch_the_groups(g, catplot_kwargs['palette'])
            inside = None if legend_out else g.legend
            if inside is not None:
                inside.set_in_layout(False)  # or a long name leaves the axes without room
                inside.axes.set_zorder(1)  # ... and the next subplots, drawn over the first one, hide a part of it
            _set_grid_size(g, figsize)

            if show_points:
                # Facet by facet and with all the levels, so that the points are on the box of their group in the facets
                # that lack one; not with map_dataframe, which removes the legend inside the axes
                hue_levels = _levels(df[hue]) if hue else None
                for ((i_row, i_col, _), df_facet) in g.facet_data():
                    if df_facet.empty:
                        continue
                    sns.stripplot(
                        data=df_facet,
                        x=x,
                        y=y_var,
                        order=_levels(df[x]),
                        hue=hue,
                        hue_order=hue_levels,
                        palette=['#4d4d4d'] * len(hue_levels) if hue else None,
                        color=None if hue else '#4d4d4d',
                        dodge=side_by_side,
                        alpha=0.45,
                        jitter=True,
                        size=3,
                        linewidth=0.4 if groups else 0,  # an edge that is seen on the hatches
                        edgecolor='white',
                        legend=False,
                        ax=g.facet_axis(i_row, i_col),
                    )

            x_label = f"{x} ({unit_map[x]})" if unit_map.get(x) else x
            y_label = f"{y_var} ({unit_map[y_var]})" if unit_map.get(y_var) else y_var
            g.set_axis_labels(x_label, y_label)
            self._set_grid_suptitle(g, f'Parametric {kind.title()} Plot ({df_source.capitalize()}) - {y_var}', fontsize=13)
            if inside is not None:
                inside.set_in_layout(True)  # the image has all of it

            filename_context = self._build_filename_template_context(
                df=df,
                extra_context={
                    'plot': 'parametric_distribution',
                    'df_source': df_source,
                    'kind': kind,
                    'x': x,
                    'y_var': y_var,
                    'row_dim': row or 'none',
                    'col_dim': col or 'none',
                    'hue_dim': hue or 'none',
                },
            )
            fname = self._resolve_output_filename(
                out_dir=out_dir,
                default_filename=f'plot_parametric_{kind}_{df_source}_{self._safe_plot_token(y_var)}_by_{self._safe_plot_token(x)}.png',
                filename_template=filename_template,
                template_context=filename_context,
                context='plot_parametric_distributions',
            )
            self._ensure_unique_output_path(
                output_path=fname,
                seen_output_paths=seen_output_paths,
                context='plot_parametric_distributions',
            )
            os.makedirs(os.path.dirname(fname), exist_ok=True)
            with plt.rc_context(_THIN_HATCHES):
                g.savefig(fname, dpi=300, bbox_inches='tight')
            plt.close(g.fig)
            print(f'  Parametric {kind} plot saved: {fname}')
            saved[y_var] = fname

        return saved

    @figure_texts.whole_legends()
    def plot_parametric_ecdf(
            self,
            x: str,
            df_source: str='parametric',
            hue: str=None,
            col: str=None,
            row: str=None,
            complementary: bool=False,
            out_dir: str='.',
            normalize_per_m2: bool=False,
            height: float=4,
            aspect: float=1.2,
            figsize: tuple=None,
            subplot_order_mode: Literal['auto', 'alphabetical', 'ascending', 'descending', 'custom'] = 'auto',
            subplot_order_custom: Optional[dict] = None,
            subplot_order_case_sensitive: bool = False,
            data_filter: Optional[dict] = None,
            data_filter_case_sensitive: bool = False,
            data_filter_strict: bool = True,
            data_filter_on_empty: Literal['error', 'warn', 'ignore'] = 'error',
            filename_template: str = None,
    ) -> str:
        """Creates an ECDF plot to compare cumulative distributions across scenarios.
        
        :param filename_template: Optional output filename pattern using
            ``str.format`` (for example
            ``'ecdf_{df_source}_{x}_{building_type}.png'``).
        
        Parameters
        ----------
        hue : Any
            Column whose values give the colours; None (default) uses one colour.
        col : Any
            Column whose values give the columns of subplots; None (default) makes one column.
        row : Any
            Column whose values give the rows of subplots; None (default) makes one row.
        complementary : Any
            If True, 1 - F(x) is drawn instead of F(x) (False by default).
        out_dir : Any
            Path-like value used by this routine.
        normalize_per_m2 : Any
            Boolean or mode flag controlling behaviour.
        height : Any
            Height of each subplot, in inches (4 by default).
        aspect : Any
            Width of each subplot divided by its height (1.2 by default).
        figsize : Any
            Size of the whole figure, (width, height) in inches; None (default) leaves that of height and aspect.
            A legend that takes more than half of the width goes at its right, and the image is wider.
        subplot_order_mode : Any
            Order of the subplots: 'auto' (default, that of the data), 'alphabetical', 'ascending', 'descending'
            (numeric if all the values are numbers) or 'custom' (that of subplot_order_custom).
        subplot_order_custom : Any
            Only with subplot_order_mode='custom': dict with the values in order of 'row' and/or 'col'; the values
            that it leaves out go last.
        subplot_order_case_sensitive : Any
            If True, the case of the texts counts when they are sorted or matched with subplot_order_custom (False by
            default).
        data_filter : Any
            Rows to use: a dict with any of the keys 'include' and 'exclude' ({column: value, list of values or dict
            of operators such as 'between', 'ge' or 'contains'}) and 'query' (one or several expressions of
            DataFrame.query). None (default) uses all.
        data_filter_case_sensitive : Any
            If True, the texts of data_filter must match the case of the data (False by default).
        data_filter_strict : Any
            If True (default), a column of data_filter that is not in the data raises a KeyError; if False, it is
            ignored.
        data_filter_on_empty : Any
            What to do if no row is left: 'error' (default, a ValueError), 'warn' (a printed message) or 'ignore'.
        
        Usage
        -----
        Use `PlottingMixin.plot_parametric_ecdf` within ACCIM parametric and optimisation workflows.
        """
        try:
            import seaborn as sns
        except ImportError:
            print('[!] Seaborn is required for plot_parametric_ecdf. Please pip install seaborn.')
            return ''

        df = self._get_plot_source_df(df_source=df_source)
        x = self._resolve_plot_axis_column(x, list(df.columns))
        if x not in df.columns:
            raise KeyError(f"Column '{x}' not found in dataframe.")
        if not pd.api.types.is_numeric_dtype(df[x]):
            raise TypeError(f"Column '{x}' must be numeric for ECDF plotting.")

        optional_cols = [hue, col, row]
        missing_optional = [c for c in optional_cols if c and c not in df.columns]
        if missing_optional:
            raise KeyError(f'Missing optional columns for ECDF plot: {missing_optional}')

        (df, _) = self._apply_plot_data_filter(
            df=df,
            data_filter=data_filter,
            data_filter_case_sensitive=data_filter_case_sensitive,
            data_filter_strict=data_filter_strict,
            data_filter_on_empty=data_filter_on_empty,
            context=f'plot_parametric_ecdf[{df_source}]',
        )

        (df, unit_map) = self._normalise_plot_columns(df=df, columns=[x], normalize_per_m2=normalize_per_m2, df_source=df_source)
        subplot_orders = self._resolve_subplot_dimension_orders(
            dimension_values=self._collect_subplot_dimension_values(df=df, row=row, col=col),
            subplot_order_mode=subplot_order_mode,
            subplot_order_custom=subplot_order_custom,
            subplot_order_case_sensitive=subplot_order_case_sensitive,
            context='plot_parametric_ecdf',
        )
        os.makedirs(out_dir, exist_ok=True)

        displot_kwargs = {
            'data': df,
            'x': x,
            'hue': hue,
            'col': col,
            'row': row,
            'kind': 'ecdf',
            'height': height,
            'aspect': aspect,
        }
        if 'row' in subplot_orders:
            displot_kwargs['row_order'] = subplot_orders['row']
        if 'col' in subplot_orders:
            displot_kwargs['col_order'] = subplot_orders['col']

        if complementary:
            displot_kwargs['complementary'] = True
        groups = _groups(df[hue]) if hue else []
        if groups:
            displot_kwargs.update(hue_order=groups, palette=_level_colours(groups))

        try:
            g = sns.displot(**displot_kwargs)
        except TypeError:
            # Compatibility fallback for older seaborn versions.
            displot_kwargs.pop('complementary', None)
            g = sns.displot(**displot_kwargs)

        if groups:  # seaborn has no style here: the dash of each line is that of the group of its colour
            colours = [to_hex(colour) for colour in displot_kwargs['palette'].values()]
            dashes = _second_cue(colours, GROUP_DASHES)
            for line in [*(line for ax in g.axes.flat for line in ax.lines), *_legend_keys(g.legend)]:
                line.set_linestyle(_line_style(dashes[to_hex(line.get_color())]))
        _set_grid_size(g, figsize)

        x_label = f"{x} ({unit_map[x]})" if unit_map.get(x) else x
        y_label = '1 - F(x)' if complementary else 'F(x)'
        g.set_axis_labels(x_label, y_label)
        self._set_grid_suptitle(g, f'Parametric ECDF ({df_source.capitalize()}) - {x_label}', fontsize=13)

        filename_context = self._build_filename_template_context(
            df=df,
            extra_context={
                'plot': 'parametric_ecdf',
                'df_source': df_source,
                'x': x,
                'row_dim': row or 'none',
                'col_dim': col or 'none',
                'hue_dim': hue or 'none',
                'complementary': 'true' if complementary else 'false',
            },
        )
        fname = self._resolve_output_filename(
            out_dir=out_dir,
            default_filename=f'plot_parametric_ecdf_{df_source}_{self._safe_plot_token(x)}.png',
            filename_template=filename_template,
            template_context=filename_context,
            context='plot_parametric_ecdf',
        )
        os.makedirs(os.path.dirname(fname), exist_ok=True)
        g.savefig(fname, dpi=300, bbox_inches='tight')
        plt.close(g.fig)
        print(f'  Parametric ECDF plot saved: {fname}')
        return fname

    @figure_texts.whole_legends()
    def plot_parametric_density_2d(
            self,
            x: str,
            y: str,
            kind: str='hexbin',
            df_source: str='parametric',
            hue: str=None,
            col: str=None,
            row: str=None,
            out_dir: str='.',
            normalize_per_m2: bool=False,
            cmap: str='viridis',
            gridsize: int=28,
            mincnt: int=1,
            levels: int=12,
            fill: bool=True,
            alpha: float=0.85,
            scatter_overlay: bool=False,
            figsize: tuple=None,
            subplot_order_mode: Literal['auto', 'alphabetical', 'ascending', 'descending', 'custom'] = 'auto',
            subplot_order_custom: Optional[dict] = None,
            subplot_order_case_sensitive: bool = False,
            data_filter: Optional[dict] = None,
            data_filter_case_sensitive: bool = False,
            data_filter_strict: bool = True,
            data_filter_on_empty: Literal['error', 'warn', 'ignore'] = 'error',
            filename_template: str = None,
            share_color_scale: bool = True,
    ) -> str:
        """Creates 2D density visualizations using either hexbin or KDE.
        
        :param filename_template: Optional output filename pattern using
            ``str.format`` (for example
            ``'density2d_{kind}_{x}_vs_{y}_{building_type}.png'``).
        
        Parameters
        ----------
        df_source : Any
            Input dataframe used by this routine.
        hue : Any
            Column whose values give the colours, only for kind='kde'; None (default) uses the colour map. Each group
            has a dash too, that of its contours or, if they are filled, that of the outline around them. A density
            needs three or more simulations that are not in a line: those of a group without it are drawn as points,
            and a message names it. The legend is at the right of the subplots.
        col : Any
            Column whose values give the columns of subplots; None (default) makes one column.
        row : Any
            Column whose values give the rows of subplots; None (default) makes one row.
        out_dir : Any
            Path-like value used by this routine.
        normalize_per_m2 : Any
            Boolean or mode flag controlling behaviour.
        cmap : Any
            Name of the colour map of matplotlib ('viridis' by default); not used for kind='kde' with hue.
        gridsize : Any
            Number of hexagons along the horizontal axis (28 by default), that of the values of all the subplots with
            share_color_scale; only for kind='hexbin'.
        mincnt : Any
            Fewest simulations of a hexagon for it to be drawn (1 by default); only for kind='hexbin'.
        levels : Any
            Number of levels of the contours, or a list with them (12 by default); only for kind='kde'.
        fill : Any
            If True (default), the areas between the contours are filled; only for kind='kde'.
        alpha : Any
            Opacity, from 0 to 1 (0.85 by default); not used for kind='kde' without hue.
        scatter_overlay : Any
            If True, the simulations are drawn as points on the density (False by default).
        figsize : Any
            Size of the whole figure, (width, height) in inches; None (default) uses 5.0 x 4.5 per subplot.
        subplot_order_mode : Any
            Order of the subplots: 'auto' (default, that of the data), 'alphabetical', 'ascending', 'descending'
            (numeric if all the values are numbers) or 'custom' (that of subplot_order_custom).
        subplot_order_custom : Any
            Only with subplot_order_mode='custom': dict with the values in order of 'row' and/or 'col'; the values
            that it leaves out go last.
        subplot_order_case_sensitive : Any
            If True, the case of the texts counts when they are sorted or matched with subplot_order_custom (False by
            default).
        data_filter : Any
            Rows to use: a dict with any of the keys 'include' and 'exclude' ({column: value, list of values or dict
            of operators such as 'between', 'ge' or 'contains'}) and 'query' (one or several expressions of
            DataFrame.query). None (default) uses all.
        data_filter_case_sensitive : Any
            If True, the texts of data_filter must match the case of the data (False by default).
        data_filter_strict : Any
            If True (default), a column of data_filter that is not in the data raises a KeyError; if False, it is
            ignored.
        data_filter_on_empty : Any
            What to do if no row is left: 'error' (default, a ValueError), 'warn' (a printed message) or 'ignore'.
        share_color_scale : bool
            Only for kind='hexbin'. If True (default), all the subplots have the same hexagons and the same colour
            scale, from the lowest to the highest count of the figure, with one colour bar, so that their colours can be
            compared. If False, each subplot has its own hexagons, its own scale and its own bar, as until 2026-12-31
            (the same colour is then another count in another subplot).
        
        Usage
        -----
        Use `PlottingMixin.plot_parametric_density_2d` within ACCIM parametric and optimisation workflows.
        """
        try:
            import seaborn as sns
        except ImportError:
            print('[!] Seaborn is required for plot_parametric_density_2d. Please pip install seaborn.')
            return ''

        allowed_kinds = {'hexbin', 'kde'}
        if kind not in allowed_kinds:
            raise ValueError(f"kind must be one of {sorted(allowed_kinds)}")

        df = self._get_plot_source_df(df_source=df_source)
        required_cols = [x, y]
        missing = [c for c in required_cols if c not in df.columns]
        if missing:
            raise KeyError(f'Missing required columns for 2D density plot: {missing}')

        for c in required_cols:
            if not pd.api.types.is_numeric_dtype(df[c]):
                raise TypeError(f"Column '{c}' must be numeric for 2D density plotting.")

        optional_cols = [hue, col, row]
        missing_optional = [c for c in optional_cols if c and c not in df.columns]
        if missing_optional:
            raise KeyError(f'Missing optional columns for 2D density plot: {missing_optional}')

        (df, _) = self._apply_plot_data_filter(
            df=df,
            data_filter=data_filter,
            data_filter_case_sensitive=data_filter_case_sensitive,
            data_filter_strict=data_filter_strict,
            data_filter_on_empty=data_filter_on_empty,
            context=f'plot_parametric_density_2d[{df_source}]',
        )

        (df, unit_map) = self._normalise_plot_columns(df=df, columns=[x, y], normalize_per_m2=normalize_per_m2, df_source=df_source)
        os.makedirs(out_dir, exist_ok=True)

        row_values = list(pd.unique(df[row].dropna())) if row else [None]
        col_values = list(pd.unique(df[col].dropna())) if col else [None]
        if len(row_values) == 0:
            row_values = [None]
        if len(col_values) == 0:
            col_values = [None]

        subplot_orders = self._resolve_subplot_dimension_orders(
            dimension_values={
                'row': row_values if row else None,
                'col': col_values if col else None,
            },
            subplot_order_mode=subplot_order_mode,
            subplot_order_custom=subplot_order_custom,
            subplot_order_case_sensitive=subplot_order_case_sensitive,
            context='plot_parametric_density_2d',
        )
        if row and 'row' in subplot_orders:
            row_values = subplot_orders['row']
        if col and 'col' in subplot_orders:
            col_values = subplot_orders['col']

        n_rows = len(row_values)
        n_cols = len(col_values)
        if figsize is None:
            figsize = (5.0 * n_cols, 4.5 * n_rows)

        (fig, axes) = plt.subplots(n_rows, n_cols, figsize=figsize, squeeze=False)
        # The counts of two subplots can be compared if their hexagons have the same size: that of the values of both
        one_scale = kind == 'hexbin' and share_color_scale and axes.size > 1
        extent = None
        if one_scale:
            drawn = df.dropna(subset=[c for c in (row, col) if c])[[x, y]].astype(float)
            drawn = drawn[np.isfinite(drawn).all(axis=1)]
            if len(drawn):
                extent = tuple(limit for c in (0, 1) for limit in _colour_range(drawn.iloc[:, c].min(),
                                                                                drawn.iloc[:, c].max()))
        hexbins = []
        looks = _density_looks(df, hue) if hue and kind == 'kde' else {}
        as_points = []  # (the groups without a density: subplot, group and why)
        for (i, row_val) in enumerate(row_values):
            for (j, col_val) in enumerate(col_values):
                ax = axes[i][j]
                mask = pd.Series(True, index=df.index)
                if row:
                    mask &= df[row] == row_val
                if col:
                    mask &= df[col] == col_val
                df_facet = df.loc[mask].copy()

                if df_facet.empty:
                    ax.text(0.5, 0.5, 'No data', ha='center', va='center', transform=ax.transAxes)
                    ax.set_axis_off()
                    continue

                if kind == 'hexbin':
                    hb = ax.hexbin(
                        df_facet[x],
                        df_facet[y],
                        gridsize=gridsize,
                        mincnt=mincnt,
                        cmap=cmap,
                        alpha=alpha,
                        extent=extent,
                    )
                    hexbins.append(hb)
                    if not one_scale:
                        fig.colorbar(hb, ax=ax, pad=0.02, shrink=0.85, label='Count')
                    if hue:
                        ax.text(0.01, 0.98, 'hue ignored for hexbin', transform=ax.transAxes, va='top', fontsize=8)
                else:
                    n_artists = len(ax.collections)
                    of_facet = {}
                    if hue:
                        of_facet = _draw_group_densities(ax, df_facet, x, y, hue, looks, levels, fill, alpha)
                        place = ', '.join(f'{c}={v}' for (c, v) in ((row, row_val), (col, col_val)) if c)
                        as_points += [(place, level, why) for (level, why) in of_facet.items()]
                    else:
                        try:
                            sns.kdeplot(data=df_facet, x=x, y=y, fill=fill, levels=levels, ax=ax, cmap=cmap)
                        except Exception:
                            pass
                    if len(ax.collections) == n_artists:  # seaborn draws nothing for few points or a single value
                        ax.scatter(df_facet[x], df_facet[y], c='#1f77b4', s=22, alpha=0.75)
                        ax.set_title('Fallback scatter (no density for these points)', fontsize=9)
                    elif len(ax.collections) == n_artists + len(of_facet):  # (the points of each group)
                        ax.set_title('Fallback scatter (no density for these points)', fontsize=9)

                if scatter_overlay:
                    ax.scatter(df_facet[x], df_facet[y], c='#111111', s=10, alpha=0.35)

                x_label = f"{x} ({unit_map[x]})" if unit_map.get(x) else x
                y_label = f"{y} ({unit_map[y]})" if unit_map.get(y) else y
                ax.set_xlabel(x_label)
                ax.set_ylabel(y_label)

                title_parts = []
                if row:
                    title_parts.append(f'{row}={row_val}')
                if col:
                    title_parts.append(f'{col}={col_val}')
                if title_parts:
                    base_title = ax.get_title()
                    prefix = ' | '.join(title_parts)
                    ax.set_title(f'{prefix}\n{base_title}' if base_title else prefix, fontsize=10)

        fig.suptitle(f'Parametric 2D Density ({kind}) - {df_source.capitalize()}', fontsize=13)
        counts = np.concatenate([hb.get_array() for hb in hexbins]) if one_scale and hexbins else np.array([])
        if len(counts):
            for hb in hexbins:
                hb.set_clim(*_colour_range(counts.min(), counts.max()))
            self._one_colour_bar(fig, axes, hexbins[0], 'Count', ticks=MaxNLocator(integer=True))
        else:
            fig.tight_layout(rect=(0, 0, 1, 0.96))
        _density_legend(fig, hue, looks, fill, {level for (_, level, _) in as_points})
        if as_points:
            named = [f"'{level}' {f'in {place} ' if place else ''}({why})" for (place, level, why) in as_points]
            print(f"[!] plot_parametric_density_2d: these groups of '{hue}' have no density, which needs three or more "
                  f"simulations that are not in a line, and are drawn as points: {', '.join(named[:10])}"
                  f"{f' and {len(named) - 10} more' if len(named) > 10 else ''}.")

        filename_context = self._build_filename_template_context(
            df=df,
            extra_context={
                'plot': 'parametric_density_2d',
                'df_source': df_source,
                'kind': kind,
                'x': x,
                'y': y,
                'row_dim': row or 'none',
                'col_dim': col or 'none',
                'hue_dim': hue or 'none',
            },
        )
        fname = self._resolve_output_filename(
            out_dir=out_dir,
            default_filename=f'plot_parametric_density2d_{kind}_{df_source}_{self._safe_plot_token(x)}_vs_{self._safe_plot_token(y)}.png',
            filename_template=filename_template,
            template_context=filename_context,
            context='plot_parametric_density_2d',
        )
        os.makedirs(os.path.dirname(fname), exist_ok=True)
        fig.savefig(fname, dpi=300, bbox_inches='tight')
        plt.close(fig)
        print(f'  Parametric 2D density plot saved: {fname}')
        return fname

    def plot_parametric_radar(
            self,
            metrics: list=None,
            group_by: str='epw',
            df_source: str='parametric',
            aggfunc: str='mean',
            out_dir: str='.',
            normalize_per_m2: bool=False,
            figsize: tuple=(8, 8),
            fill_alpha: float=0.12,
            data_filter: Optional[dict] = None,
            data_filter_case_sensitive: bool = False,
            data_filter_strict: bool = True,
            data_filter_on_empty: Literal['error', 'warn', 'ignore'] = 'error',
            filename_template: str = None,
    ) -> pd.DataFrame:
        """Creates a radar chart from aggregated groups and returns the aggregated values.

        Each metric goes from 0, its lowest value among the groups, to 1, the highest one. A metric without values, or
        with the same value in all the groups, has neither: it is left out of the figure, with a message that names it
        (until 2026-12-29 the first ones were drawn as 0, and the second ones as 0.5), and stays in the returned table.
        A ``ValueError`` says so if fewer than 3 metrics are left. With two groups, each metric is 0 in one of them and
        1 in the other, whatever their distance: the table says more.
        
        :param filename_template: Optional output filename pattern using
            ``str.format`` (for example
            ``'radar_{df_source}_group_{group_by}_{city}.png'``).
        
        Parameters
        ----------
        metrics : Any
            Numeric columns to plot, at least 3; None (default) takes up to 6 columns of energy or, if there are fewer
            than 3, the first 6 numeric ones. That of ``group_by`` cannot be one of them, and None leaves it out.
        aggfunc : Any
            How the values of each group are joined, as in DataFrame.agg ('mean' by default).
        out_dir : Any
            Path-like value used by this routine.
        normalize_per_m2 : Any
            Boolean or mode flag controlling behaviour.
        figsize : Any
            Size of the figure, (width, height) in inches ((8, 8) by default).
        fill_alpha : Any
            Opacity of the areas, from 0 to 1 (0.12 by default).
        data_filter : Any
            Rows to use: a dict with any of the keys 'include' and 'exclude' ({column: value, list of values or dict
            of operators such as 'between', 'ge' or 'contains'}) and 'query' (one or several expressions of
            DataFrame.query). None (default) uses all.
        data_filter_case_sensitive : Any
            If True, the texts of data_filter must match the case of the data (False by default).
        data_filter_strict : Any
            If True (default), a column of data_filter that is not in the data raises a KeyError; if False, it is
            ignored.
        data_filter_on_empty : Any
            What to do if no row is left: 'error' (default, a ValueError), 'warn' (a printed message) or 'ignore'.
        
        Usage
        -----
        Use `PlottingMixin.plot_parametric_radar` within ACCIM parametric and optimisation workflows.
        """
        df = self._get_plot_source_df(df_source=df_source)
        (df, _) = self._apply_plot_data_filter(
            df=df,
            data_filter=data_filter,
            data_filter_case_sensitive=data_filter_case_sensitive,
            data_filter_strict=data_filter_strict,
            data_filter_on_empty=data_filter_on_empty,
            context=f'plot_parametric_radar[{df_source}]',
        )
        if group_by not in df.columns:
            raise KeyError(f"Column '{group_by}' not found in dataframe.")

        if metrics is None:
            numeric_cols = [c for c in df.columns if c != group_by and pd.api.types.is_numeric_dtype(df[c])]
            parameters = params_dicts.study_parameter_names(self, df)
            energy_cols = [c for c in numeric_cols if c not in parameters and self._is_energy_like_column(c)]
            if len(energy_cols) >= 3:
                metrics = energy_cols[:6]
            else:
                metrics = numeric_cols[:6]

        if not metrics:
            raise ValueError('No numeric metrics found for radar plotting.')
        if group_by in metrics:
            raise ValueError(f"'{group_by}' is the variable of the groups (group_by), so it cannot be one of the "
                             f"metrics of the radar.")

        missing_metrics = [m for m in metrics if m not in df.columns]
        if missing_metrics:
            raise KeyError(f'Missing metric columns for radar plot: {missing_metrics}')

        non_numeric = [m for m in metrics if not pd.api.types.is_numeric_dtype(df[m])]
        if non_numeric:
            raise TypeError(f'All metrics must be numeric for radar plotting: {non_numeric}')

        if len(metrics) < 3:
            raise ValueError('Radar plot requires at least 3 metrics.')

        (df, unit_map) = self._normalise_plot_columns(df=df, columns=list(metrics), normalize_per_m2=normalize_per_m2, df_source=df_source)
        agg_df = df.groupby(group_by, dropna=False)[metrics].agg(aggfunc).reset_index()
        if agg_df.empty:
            raise ValueError('No aggregated rows available for radar plotting.')

        # A metric is drawn between its lowest and its highest group: one that has not both says nothing of the groups
        normalised_df = agg_df.copy()
        left_out = {}
        for metric in dict.fromkeys(metrics):
            (col_min, col_max) = (normalised_df[metric].min(), normalised_df[metric].max())
            if pd.isna(col_min):
                left_out[metric] = 'without values'
            elif np.isclose(col_min, col_max, rtol=1e-9, atol=0):
                left_out[metric] = f'{col_min:.4g} in all the groups'
            else:
                normalised_df[metric] = (normalised_df[metric] - col_min) / (col_max - col_min)
        if left_out:
            named = ', '.join(f"'{metric}' ({reason})" for (metric, reason) in left_out.items())
            metrics = [metric for metric in metrics if metric not in left_out]
            if len(metrics) < 3:
                raise ValueError(f"Radar plot requires at least 3 metrics with different values in the groups of "
                                 f"'{group_by}' ({len(agg_df)}), and these ones have not: {named}.")
            print(f'  [!] Metrics left out of the radar, since they do not tell the groups apart: {named}.')

        os.makedirs(out_dir, exist_ok=True)
        angles = np.linspace(0, 2 * np.pi, len(metrics), endpoint=False).tolist()
        angles += angles[:1]

        (fig, ax) = plt.subplots(figsize=figsize, subplot_kw={'polar': True})
        colours = _group_colours(len(normalised_df))
        for idx in range(len(normalised_df)):
            values = normalised_df.loc[idx, metrics].tolist()
            values += values[:1]
            label = figure_texts.legend_label(agg_df[group_by].iloc[idx])
            # (a marker for each group too: the colours alone are not enough for the colour-blind)
            ax.plot(angles, values, linewidth=1.8, label=label, color=colours[idx],
                    marker=GROUP_MARKERS[idx % len(GROUP_MARKERS)], markersize=6, markeredgecolor='white',
                    markeredgewidth=0.8, clip_on=False, zorder=3)
            ax.fill(angles, values, alpha=fill_alpha, color=colours[idx])

        metric_labels = [f"{m}\n({unit_map[m]})" if unit_map.get(m) else m for m in metrics]
        ax.set_xticks(angles[:-1])
        ax.set_xticklabels(metric_labels, fontsize=9)
        # The names of the metrics go outside the circle, and the numbers of the scale between the first two metrics
        for (tick_label, angle) in zip(ax.get_xticklabels(), angles):
            (right, up) = (np.cos(angle), np.sin(angle))
            tick_label.set_horizontalalignment('center' if abs(right) < 0.1 else 'left' if right > 0 else 'right')
            tick_label.set_verticalalignment('center' if abs(up) < 0.9 else 'bottom' if up > 0 else 'top')
        ax.set_rlabel_position(np.degrees(np.pi / len(metrics)))
        ax.set_ylim(0, 1)
        ax.set_yticks([0.0, 0.25, 0.5, 0.75, 1.0])
        ax.set_yticklabels(['0.00', '0.25', '0.50', '0.75', '1.00'], fontsize=8)
        ax.set_title(
            f'Parametric Radar ({df_source.capitalize()})\nGroup: {group_by} | Agg: {aggfunc} | Normalized [0, 1]',
            fontsize=11,
            va='bottom',
            pad=48 if np.sin(angles).max() > 0.9 else 16,  # (above the name of a metric at the top)
        )

        filename_context = self._build_filename_template_context(
            df=agg_df,
            extra_context={
                'plot': 'parametric_radar',
                'df_source': df_source,
                'group_by': group_by,
                'aggfunc': aggfunc,
            },
        )
        fname = self._resolve_output_filename(
            out_dir=out_dir,
            default_filename=f'plot_parametric_radar_{df_source}_group_{self._safe_plot_token(group_by)}.png',
            filename_template=filename_template,
            template_context=filename_context,
            context='plot_parametric_radar',
        )
        os.makedirs(os.path.dirname(fname), exist_ok=True)
        fig.tight_layout()
        _legend_at_the_right(fig, fontsize=8)
        figure_texts.align_legends(fig)
        fig.savefig(fname, dpi=300, bbox_inches='tight')
        plt.close(fig)
        print(f'  Parametric radar plot saved: {fname}')
        return agg_df

