# accim - Adaptive-Comfort-Control-Implemented Model
# Copyright (C) 2021-2026 Daniel Sánchez-García
# Distributed under the GNU General Public License v3 or later.

"""The names of the data in the texts of the figures (those of :class:`~accim.data.postprocessing.main.Table` and the
hourly ones of the parametric module): the names of the columns, of the zones and of the files are written as they are.

Matplotlib takes the text between two ``$`` for a formula, and leaves the data whose names begin with ``_`` out of the
legends without a message. The labels that the user writes do not go through here: they may have formulas on purpose.
"""


def literal(name) -> str:
    """A name of the data as matplotlib has to get it to write it as it is, also with ``$``."""
    return str(name).replace('$', r'\$')


def legend_label(name) -> str:
    """The label of the data with a name, for their legend: a name that begins with ``_`` gets a space before, which
    :func:`align_legends` takes off once the legend is made."""
    name = literal(name)
    return f' {name}' if name.startswith('_') else name


def align_legends(fig) -> None:
    """Take the space of :func:`legend_label` off the names in the legends of a figure."""
    from matplotlib.legend import Legend

    for legend in fig.findobj(Legend):
        for text in legend.get_texts():
            if text.get_text().startswith(' _'):
                text.set_text(text.get_text()[1:])
