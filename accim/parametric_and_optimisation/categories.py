"""The categories that the user gives to the EPW files and the IDFs of a study.

The mixin with ``set_category_mapping`` and the methods that go with it, a base of
:class:`accim.parametric_and_optimisation.main.SimulationBase`.
"""

import os
import warnings
import pandas as pd

from accim._stack_level import find_stack_level


class CategoriesMixin:
    """The category columns of the results (a base of ``SimulationBase``)."""

    # ------------------------------------------------------------------
    # Category mapping helpers
    # ------------------------------------------------------------------

    def set_category_mapping(self, epw_mapping_rules: dict = None, idf_mapping_rules: dict = None) -> None:
        """Defines keyword-based mapping rules to automatically assign category labels to EPW
        and/or IDF files in the simulation results. Once set, categories are applied
        automatically at the end of ``run_parametric_simulation`` and ``run_optimisation``,
        and can be re-applied manually at any time with :meth:`apply_category_mapping`.
        
        The format follows the pyfwg convention:
        
        .. code-block:: python
        
            epw_mapping_rules = {
                'city': {
                    'seville': ['sevilla', 'SVQ'],
                    'london': ['london', 'gatwick'],
                },
                'scenario': {
                    'historical': 'hist',
                    'future': ['rcp45', 'rcp85'],
                },
            }
        
            idf_mapping_rules = {
                'typology': {
                    'residential': ['res', 'house'],
                    'office': ['office', 'ofic'],
                },
            }
        
        Matching is **case-insensitive substring search** on the file basename (without path
        or extension). The first matching keyword wins. If no keyword matches, the category
        value for that row will be ``None``.
        
        :param epw_mapping_rules: dict of ``{category_name: {category_value: keyword_or_list}}``.
            Applied to the ``epw`` column of result DataFrames.
        :param idf_mapping_rules: dict of ``{category_name: {category_value: keyword_or_list}}``.
            Applied to the ``idf`` column of result DataFrames.
        
        Usage
        -----
        Use `SimulationBase.set_category_mapping` within ACCIM parametric and optimisation workflows.
        
        Examples
        --------
        result = self.set_category_mapping(epw_mapping_rules=..., idf_mapping_rules=...)
        """
        def _validate_rules(rules: dict, name: str):
            if rules is None:
                return
            if not isinstance(rules, dict):
                raise TypeError(f'{name} must be a dict, got {type(rules).__name__}.')
            for category, mapping in rules.items():
                if not isinstance(mapping, dict):
                    raise TypeError(
                        f'{name}[{category!r}] must be a dict mapping category values to keywords, '
                        f'got {type(mapping).__name__}.'
                    )
                for value, keywords in mapping.items():
                    if not isinstance(keywords, (str, list)):
                        raise TypeError(
                            f'{name}[{category!r}][{value!r}] must be a str or list of str, '
                            f'got {type(keywords).__name__}.'
                        )

        _validate_rules(epw_mapping_rules, 'epw_mapping_rules')
        _validate_rules(idf_mapping_rules, 'idf_mapping_rules')
        self.epw_mapping_rules = epw_mapping_rules or {}
        self.idf_mapping_rules = idf_mapping_rules or {}
        print(f'  [info] Category mapping set: '
              f'{len(self.epw_mapping_rules)} EPW categor{"y" if len(self.epw_mapping_rules)==1 else "ies"}, '
              f'{len(self.idf_mapping_rules)} IDF categor{"y" if len(self.idf_mapping_rules)==1 else "ies"}.')

    @staticmethod
    def _resolve_category_for_value(filename: str, category_rules: dict):
        """Returns the category value for *filename* based on *category_rules*, or ``None``
        if no keyword matches.
        
        :param filename: the EPW or IDF basename (without path or extension).
        :param category_rules: a ``{category_value: keyword_or_list}`` dict for one category.
        :return: matched category value string, or ``None``.
        
        Usage
        -----
        Use `SimulationBase._resolve_category_for_value` within ACCIM parametric and optimisation workflows.
        
        Examples
        --------
        result = self._resolve_category_for_value(filename=..., category_rules=...)
        """
        name_lower = os.path.basename(filename).lower()
        # Strip common extensions so matching works on the stem
        for ext in ('.epw', '.idf'):
            if name_lower.endswith(ext):
                name_lower = name_lower[:-len(ext)]
                break
        for cat_value, keywords in category_rules.items():
            if isinstance(keywords, str):
                keywords = [keywords]
            for kw in keywords:
                if kw.lower() in name_lower:
                    return cat_value
        return None

    def apply_category_mapping(self, df_types: list = None) -> None:
        """Applies the category mapping rules (previously set via :meth:`set_category_mapping`)
        to the specified result DataFrames, adding one new column per category.
        
        Columns are inserted immediately after the ``epw`` or ``idf`` column they derive from.
        If a category column already exists it is overwritten with a warning.
        
        .. note::
            If an EPW category and an IDF category share the same name (e.g. both called
            ``'type'``), the EPW category is automatically renamed to ``'epw_<name>'``
            (e.g. ``'epw_type'``) to prevent the IDF values from silently overwriting the
            EPW values.  A ``UserWarning`` is emitted in that case.
        
        :param df_types: list of strings specifying which DataFrames to process.
            Valid values: ``'parametric'``, ``'parametric_hourly'``, ``'parametric_monthly'``,
            ``'optimisation'``, ``'optimisation_hourly'``, ``'optimisation_monthly'``.
            If ``None``, all available DataFrames are processed.
        
        Usage
        -----
        Use `SimulationBase.apply_category_mapping` within ACCIM parametric and optimisation workflows.
        
        Examples
        --------
        result = self.apply_category_mapping(df_types=...)
        """
        epw_rules = getattr(self, 'epw_mapping_rules', {})
        idf_rules = getattr(self, 'idf_mapping_rules', {})
        if not epw_rules and not idf_rules:
            return  # Nothing to do — preserve existing behaviour

        if df_types is None:
            df_types = [
                'parametric', 'parametric_hourly', 'parametric_monthly',
                'optimisation', 'optimisation_hourly', 'optimisation_monthly',
            ]

        df_attr_map = {
            'parametric':            'outputs_param_simulation',
            'parametric_hourly':     'outputs_param_simulation_hourly',
            'parametric_monthly':    'outputs_param_simulation_monthly',
            'optimisation':          'outputs_optimisation',
            'optimisation_hourly':   'outputs_optimisation_hourly',
            'optimisation_monthly':  'outputs_optimisation_monthly',
        }

        # Detect name collisions between EPW and IDF categories and build a
        # safe rename map for EPW categories that conflict with IDF ones.
        epw_idf_collisions = set(epw_rules.keys()) & set(idf_rules.keys())
        if epw_idf_collisions:
            warnings.warn(
                f"[apply_category_mapping] The following category name(s) are used for "
                f"BOTH EPW and IDF mappings: {sorted(epw_idf_collisions)}. "
                f"The EPW categories will be automatically renamed with an 'epw_' prefix "
                f"(e.g. 'type' -> 'epw_type') to avoid silent data loss. "
                f"Update your highlight_dict / col / row / hue arguments accordingly.",
                UserWarning,
                stacklevel=find_stack_level(),
            )
        # Build the effective EPW rules dict with collision-safe names
        safe_epw_rules = {
            (f'epw_{cat}' if cat in epw_idf_collisions else cat): rules
            for cat, rules in epw_rules.items()
        }

        for df_key in df_types:
            attr = df_attr_map.get(df_key)
            if not attr:
                continue
            df = getattr(self, attr, None)
            if df is None or df.empty:
                continue

            # ---- EPW categories ----
            if safe_epw_rules and 'epw' in df.columns:
                epw_insert_pos = df.columns.get_loc('epw') + 1
                for category, rules in safe_epw_rules.items():
                    col_values = df['epw'].apply(
                        lambda v: self._resolve_category_for_value(str(v), rules)
                    )
                    if category in df.columns:
                        warnings.warn(
                            f"Column '{category}' already exists in {attr} and will be overwritten.",
                            UserWarning,
                            stacklevel=find_stack_level(),
                        )
                        df[category] = col_values
                    else:
                        df.insert(epw_insert_pos, category, col_values)
                        epw_insert_pos += 1  # keep inserting after previous new column

            # ---- IDF categories ----
            if idf_rules and 'idf' in df.columns:
                idf_insert_pos = df.columns.get_loc('idf') + 1
                for category, rules in idf_rules.items():
                    col_values = df['idf'].apply(
                        lambda v: self._resolve_category_for_value(str(v), rules)
                    )
                    if category in df.columns:
                        warnings.warn(
                            f"Column '{category}' already exists in {attr} and will be overwritten.",
                            UserWarning,
                            stacklevel=find_stack_level(),
                        )
                        df[category] = col_values
                    else:
                        df.insert(idf_insert_pos, category, col_values)
                        idf_insert_pos += 1

            setattr(self, attr, df)
            n_new = len(safe_epw_rules) + len(idf_rules)
            print(f'  [info] apply_category_mapping: added/updated {n_new} category column(s) in {attr}.')

            # --- Persist mapping rules in DataFrame.attrs so they survive pickle/load ---
            df.attrs['epw_mapping_rules'] = epw_rules
            df.attrs['idf_mapping_rules'] = idf_rules

            # Overwrite the last saved .pkl of this table with the updated data (the hourly and monthly tables have
            # no file of their own, and that of the results must not be replaced with them)
            pkl_attr = {
                'parametric': 'outputs_param_simulation_filepath',
                'optimisation': 'outputs_optimisation_filepath',
            }.get(df_key)
            last_path = getattr(self, pkl_attr, None) if pkl_attr else None
            if last_path and str(last_path).endswith('.csv'):
                pkl_path = f'{os.path.splitext(last_path)[0]}.pkl'
                if os.path.isfile(pkl_path):
                    try:
                        df.to_pickle(pkl_path)
                        print(f'  [info] Mapping rules persisted to {pkl_path}')
                    except Exception as _e:
                        print(f'  [!] Could not update {pkl_path}: {_e}')

    @staticmethod
    def _epw_suffix_categories_of(epws, suffix_map: dict, fallback: str = 'historical') -> list:
        """The category of each weather file by the suffix of its name: the text after its last ``'_'``.

        The rule of :meth:`add_epw_suffix_category`, and of the results that are loaded with its categories. The names
        of the files, and the suffixes of the map, may have the extension or not: 'Seville_tmy' and 'Seville_tmy.epw'
        are the same (until 2026-12-29, the names with the extension got the fallback).

        :param epws: the names of the weather files (the column ``epw`` of the results), with their folder or without.
        :param suffix_map: ``{suffix: category}``.
        :param fallback: the category of the files whose suffix is not in ``suffix_map``.
        :return: the category of each name, in their order.

        Usage
        -----
        Use `SimulationBase._epw_suffix_categories_of` within ACCIM parametric and optimisation workflows.

        Examples
        --------
        result = self._epw_suffix_categories_of(['Seville_tmy.epw'], {'tmy': 'typical'})  # ['typical']
        """
        def stem(name) -> str:
            name = str(name).replace('\\', '/').rsplit('/', 1)[-1]
            return name[:-len('.epw')] if name.lower().endswith('.epw') else name

        categories = {stem(suffix): category for (suffix, category) in suffix_map.items()}
        return [categories.get(stem(epw).rsplit('_', 1)[-1], fallback) for epw in epws]

    def _restore_epw_suffix_categories(self, df: pd.DataFrame) -> None:
        """Write again, in some loaded results, the columns of :meth:`add_epw_suffix_category` that their attrs say.

        :param df: the loaded results, which are changed in place.

        Usage
        -----
        Use `SimulationBase._restore_epw_suffix_categories` within ACCIM parametric and optimisation workflows.
        """
        rules = df.attrs.get('epw_suffix_categories')
        if not rules:
            return
        self.epw_suffix_categories = rules
        if 'epw' in df.columns:
            for (col_name, rule) in rules.items():
                df[col_name] = self._epw_suffix_categories_of(
                    df['epw'], rule['suffix_map'], rule.get('fallback', 'historical'))
        print(f'  [info] epw_suffix_categories restored: {list(rules)}')

    def add_epw_suffix_category(
        self,
        col_name: str,
        suffix_map: dict,
        fallback: str = 'historical',
        df_types: list = None,
    ) -> None:
        """Adds a new category column derived from the last ``'_'``-separated suffix
        of each EPW value and persists the rule in ``DataFrame.attrs`` so it is
        automatically re-applied every time results are loaded from a pickle.
        
        This is the recommended way to create EPW-based derived categories that are
        **not** covered by the keyword rules of :meth:`set_category_mapping` (e.g.
        distinguishing TMY/MET/historical based on a filename suffix).
        
        The rule is stored both on the instance (``self.epw_suffix_categories``) and
        inside ``df.attrs['epw_suffix_categories']``, which survives ``DataFrame.to_pickle``
        / ``pd.read_pickle`` round-trips.  When :meth:`load_outputs_parametric` or
        :meth:`load_outputs_optimisation` loads a pickle that contains these attrs, it
        automatically re-derives the columns without requiring any manual intervention.
        
        Example::
        
            # Call once after loading results:
            sim.add_epw_suffix_category(
                col_name='weather_type',
                suffix_map={'tmy': 'tmy', 'met': 'met'},
                fallback='historical',
            )
            # From now on, every sim.load_outputs_parametric(...) will automatically
            # recreate the 'weather_type' column.
        
        :param col_name: Name of the new column to create / overwrite.
        :param suffix_map: Mapping from EPW filename suffix (the last ``'_'``-delimited
            token, without the extension of the file) to the desired category label.
            Example: ``{'tmy': 'tmy', 'met': 'met'}``.
        :param fallback: Label assigned when the suffix is not found in ``suffix_map``.
            Default ``'historical'``.
        :param df_types: List of DataFrame keys to process.  Same values accepted as
            in :meth:`apply_category_mapping`.  ``None`` processes all available DFs.
        
        Usage
        -----
        Use `SimulationBase.add_epw_suffix_category` within ACCIM parametric and optimisation workflows.
        """
        if not hasattr(self, 'epw_suffix_categories'):
            self.epw_suffix_categories = {}
        self.epw_suffix_categories[col_name] = {
            'suffix_map': suffix_map,
            'fallback': fallback,
        }

        if df_types is None:
            df_types = [
                'parametric', 'parametric_hourly', 'parametric_monthly',
                'optimisation', 'optimisation_hourly', 'optimisation_monthly',
            ]

        df_attr_map = {
            'parametric':            'outputs_param_simulation',
            'parametric_hourly':     'outputs_param_simulation_hourly',
            'parametric_monthly':    'outputs_param_simulation_monthly',
            'optimisation':          'outputs_optimisation',
            'optimisation_hourly':   'outputs_optimisation_hourly',
            'optimisation_monthly':  'outputs_optimisation_monthly',
        }

        for df_key in df_types:
            attr = df_attr_map.get(df_key)
            if not attr:
                continue
            df = getattr(self, attr, None)
            if df is None or (hasattr(df, 'empty') and df.empty):
                continue
            if 'epw' not in df.columns:
                continue

            df[col_name] = self._epw_suffix_categories_of(df['epw'], suffix_map, fallback)

            # Persist rule in DataFrame.attrs so it survives pickle/load
            if 'epw_suffix_categories' not in df.attrs:
                df.attrs['epw_suffix_categories'] = {}
            df.attrs['epw_suffix_categories'][col_name] = {
                'suffix_map': suffix_map,
                'fallback': fallback,
            }
            setattr(self, attr, df)
            print(
                f'  [info] add_epw_suffix_category: column "{col_name}" added to {attr} '
                f'({df[col_name].value_counts().to_dict()}).'
            )

        # Overwrite the last saved .pkl on disk so the rule persists there too
        for pkl_attr in ('outputs_param_simulation_filepath', 'outputs_optimisation_filepath'):
            last_path = getattr(self, pkl_attr, None)
            if not last_path:
                continue
            pkl_path = (
                last_path.replace('.csv', '.pkl')
                if last_path.endswith('.csv')
                else last_path
            )
            if pkl_path.endswith('.pkl') and os.path.isfile(pkl_path):
                df_attr = (
                    'outputs_param_simulation'
                    if 'param' in pkl_attr
                    else 'outputs_optimisation'
                )
                _df = getattr(self, df_attr, None)
                if _df is not None:
                    try:
                        _df.to_pickle(pkl_path)
                        print(f'  [info] epw_suffix_categories persisted to {pkl_path}')
                    except Exception as _e:
                        print(f'  [!] Could not update {pkl_path}: {_e}')

    def preview_category_mapping(self) -> dict:
        """Returns a dictionary containing DataFrames showing the category labels that would be assigned to each
        EPW and IDF currently registered in this instance, based on the rules defined
        via :meth:`set_category_mapping`. The DataFrames are also saved in the attribute
        `category_mapping_preview_dfs`.
        
        Use this **before running any simulation** to verify that the mapping rules
        produce the expected results.
        
        :return: a dictionary with keys ``'epw'`` and ``'idf'``, where each value is a pandas DataFrame.
            Returns empty DataFrames if no mapping rules have been set.
        
        Example::
        
            preview = parametric.preview_category_mapping()
            print(preview['epw'].to_string(index=False))
            # file                       city      scenario
            # seville_2024.epw           seville   historical
            # london_gatwick_rcp85.epw   london    future
            print(preview['idf'].to_string(index=False))
            # file                       typology
            # office_building_A.idf      None
        
        Usage
        -----
        Use `SimulationBase.preview_category_mapping` within ACCIM parametric and optimisation workflows.
        """
        epw_rules = getattr(self, 'epw_mapping_rules', {})
        idf_rules = getattr(self, 'idf_mapping_rules', {})
        
        epw_rows = []
        idf_rows = []

        # EPW rows
        if epw_rules:
            epws = getattr(self, 'epws', [])
            for epw in epws:
                row = {'file': os.path.basename(epw)}
                for category, rules in epw_rules.items():
                    row[category] = self._resolve_category_for_value(str(epw), rules)
                epw_rows.append(row)

        # IDF rows
        if idf_rules:
            buildings = getattr(self, 'buildings', [])
            for idx, b in enumerate(buildings):
                idf_name = self._get_idf_identifier(b, idx)
                row = {'file': idf_name}
                for category, rules in idf_rules.items():
                    row[category] = self._resolve_category_for_value(idf_name, rules)
                idf_rows.append(row)

        epw_df = pd.DataFrame(epw_rows)
        idf_df = pd.DataFrame(idf_rows)

        if not epw_rules and not idf_rules:
            print('  [info] No category mapping rules are defined. Call set_category_mapping() first.')

        # Warn about any files that didn't match any category
        unmatched = []
        if epw_rules and not epw_df.empty:
            category_cols = list(epw_rules.keys())
            for _, r in epw_df.iterrows():
                # The None of a column of texts is a NaN with pandas 3
                unmatched_cats = [c for c in category_cols if c in r and pd.isna(r[c])]
                if unmatched_cats:
                    unmatched.append(f"  EPW '{r['file']}' -> no match for: {unmatched_cats}")

        if idf_rules and not idf_df.empty:
            category_cols = list(idf_rules.keys())
            for _, r in idf_df.iterrows():
                unmatched_cats = [c for c in category_cols if c in r and pd.isna(r[c])]
                if unmatched_cats:
                    unmatched.append(f"  IDF '{r['file']}' -> no match for: {unmatched_cats}")

        if unmatched:
            print('[!] Warning: the following files did not match any keyword for some categories:')
            for msg in unmatched:
                print(msg)

        self.category_mapping_preview_dfs = {'epw': epw_df, 'idf': idf_df}
        return self.category_mapping_preview_dfs

    def _get_configured_category_columns(self) -> list[str]:
        """Return effective category-column names from configured mapping rules."""
        epw_rules = getattr(self, 'epw_mapping_rules', {}) or {}
        idf_rules = getattr(self, 'idf_mapping_rules', {}) or {}
        collisions = set(epw_rules.keys()) & set(idf_rules.keys())
        epw_cols = [f'epw_{cat}' if cat in collisions else cat for cat in epw_rules.keys()]
        return epw_cols + list(idf_rules.keys())

    def _ensure_grouping_category_column(self, df: pd.DataFrame, split_by: str) -> tuple[pd.DataFrame, str]:
        """Ensure grouping category exists as a DataFrame column (derive from rules if needed)."""
        category = str(split_by).strip()
        if len(category) == 0:
            raise ValueError("Argument 'split_by' cannot be empty.")
        if category in df.columns:
            return df, category

        epw_rules = getattr(self, 'epw_mapping_rules', {}) or {}
        idf_rules = getattr(self, 'idf_mapping_rules', {}) or {}
        collisions = set(epw_rules.keys()) & set(idf_rules.keys())
        safe_epw_name = f'epw_{category}' if category in collisions else category
        if safe_epw_name in df.columns:
            return df, safe_epw_name

        df_out = df.copy()

        if category in idf_rules and 'idf' in df_out.columns:
            rules = idf_rules[category]
            df_out[category] = df_out['idf'].apply(lambda v: self._resolve_category_for_value(str(v), rules))
            return df_out, category

        if category in epw_rules and 'epw' in df_out.columns:
            rules = epw_rules[category]
            col_name = safe_epw_name
            df_out[col_name] = df_out['epw'].apply(lambda v: self._resolve_category_for_value(str(v), rules))
            return df_out, col_name

        if category.startswith('epw_') and len(category) > 4 and 'epw' in df_out.columns:
            raw_category = category[4:]
            if raw_category in epw_rules:
                rules = epw_rules[raw_category]
                df_out[category] = df_out['epw'].apply(lambda v: self._resolve_category_for_value(str(v), rules))
                return df_out, category

        configured = self._get_configured_category_columns()
        raise ValueError(
            f"Category '{split_by}' was not found in dataframe columns and could not be derived from rules. "
            f"Available configured category names: {configured}"
        )
