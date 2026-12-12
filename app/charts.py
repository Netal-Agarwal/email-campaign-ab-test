"""Small Altair chart helpers: dot-and-whisker charts with 95% intervals.

Dots with error bars (not plain bars) so every estimate shows its
uncertainty. Thin marks, recessive axes, tooltips on every mark.
"""

import altair as alt
import pandas as pd

AXIS = dict(labelColor="#666666", titleColor="#666666", gridColor="#e7e7e7",
            domainColor="#c2c2c2", tickColor="#c2c2c2")


def dot_whisker(df: pd.DataFrame, y: str, colour_field: str, colour_map: dict,
                x_title: str, fmt: str, tooltip: list, height: int = 160,
                zero_line: bool = False, y_offset: str | None = None,
                opacity_field: str | None = None, opacity_domain: list | None = None,
                legend: bool = True) -> alt.Chart:
    """df needs columns value, ci_low, ci_high, plus y and colour_field."""
    scale = alt.Scale(domain=list(colour_map), range=list(colour_map.values()))
    enc_y = alt.Y(f"{y}:N", sort=None, title=None, axis=alt.Axis(labelLimit=260, **AXIS))
    base = alt.Chart(df).encode(y=enc_y)
    if y_offset:
        base = base.encode(yOffset=alt.YOffset(f"{y_offset}:N", sort=list(colour_map)))

    colour = alt.Color(f"{colour_field}:N", scale=scale,
                       legend=alt.Legend(title=None, orient="top") if legend else None)
    whisker = base.mark_rule(strokeWidth=2).encode(
        x=alt.X("ci_low:Q", title=x_title, axis=alt.Axis(format=fmt, **AXIS)),
        x2="ci_high:Q", color=colour, tooltip=tooltip)
    dot = base.mark_point(filled=True, size=110, stroke="white", strokeWidth=1.5).encode(
        x="value:Q", color=colour, tooltip=tooltip)
    if opacity_field:
        # Fade the interval line too, so thin estimates don't look solid
        opacity = alt.Opacity(f"{opacity_field}:N", legend=alt.Legend(title=None, orient="top"),
                              scale=alt.Scale(domain=opacity_domain, range=[1.0, 0.3]))
        whisker, dot = whisker.encode(opacity=opacity), dot.encode(opacity=opacity)
    layers = [whisker, dot]
    if zero_line:
        layers.insert(0, alt.Chart(pd.DataFrame({"x": [0]})).mark_rule(
            color="#c2c2c2", strokeDash=[4, 3]).encode(x="x:Q"))
    return alt.layer(*layers).properties(height=height).configure_view(stroke=None)


def lines_with_band(df: pd.DataFrame, x: str, colour_field: str, colour_map: dict,
                    x_title: str, y_title: str, x_fmt: str, y_fmt: str,
                    marker_x: float | None = None, height: int = 300) -> alt.Chart:
    """Lines (value) with a shaded 95% band (ci_low..ci_high), one per colour."""
    scale = alt.Scale(domain=list(colour_map), range=list(colour_map.values()))
    colour = alt.Color(f"{colour_field}:N", scale=scale, legend=alt.Legend(title=None, orient="top"))
    base = alt.Chart(df).encode(x=alt.X(f"{x}:Q", title=x_title, axis=alt.Axis(format=x_fmt, **AXIS)))
    band = base.mark_area(opacity=0.15).encode(
        y=alt.Y("ci_low:Q", title=y_title, axis=alt.Axis(format=y_fmt, **AXIS)), y2="ci_high:Q", color=colour)
    line = base.mark_line(strokeWidth=2).encode(
        y="value:Q", color=colour,
        tooltip=[alt.Tooltip(f"{colour_field}:N", title="Email"),
                 alt.Tooltip(f"{x}:Q", title=x_title, format=x_fmt),
                 alt.Tooltip("value:Q", title=y_title, format=y_fmt),
                 alt.Tooltip("ci_low:Q", title="95% low", format=y_fmt),
                 alt.Tooltip("ci_high:Q", title="95% high", format=y_fmt)])
    zero = alt.Chart(pd.DataFrame({"y": [0]})).mark_rule(color="#c2c2c2").encode(y="y:Q")
    layers = [band, zero, line]
    if marker_x is not None:
        layers.append(alt.Chart(pd.DataFrame({"x": [marker_x]})).mark_rule(
            color="#191919", strokeDash=[4, 3]).encode(x="x:Q"))
    return alt.layer(*layers).properties(height=height).configure_view(stroke=None)
