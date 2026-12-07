import functools
import json

import numpy as np
import pandas as pd
import plotly.express as px
from langchain_core.tools import StructuredTool

MAX_PLOT_ROWS = 5000
OPERATIONS = ("mean", "sum", "min", "max", "median", "count")
CHART_TYPES = ("histogram", "bar", "scatter", "box", "line", "pie")


def _safe(fn):
    """Return errors to the model as text so it can correct itself."""
    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except Exception as exc:  # noqa: BLE001
            return f"Tool error: {exc}"
    return wrapper


def build_analysis_tools(df, output_store):
    """Create the analysis tools for one DataFrame.

    Tables and charts are written to `output_store` for the Flask response.
    """

    def resolve(column):
        if column in df.columns:
            return column
        normalised = str(column).strip().lower().replace(" ", "_")
        if normalised in df.columns:
            return normalised
        raise ValueError(
            f"Column '{column}' does not exist. Available columns: {list(df.columns)}"
        )

    def numeric(column):
        return pd.to_numeric(df[column], errors="coerce").replace([np.inf, -np.inf], np.nan)

    def store_table(frame):
        output_store["table"] = json.loads(frame.to_json(orient="records", date_format="iso"))

    @_safe
    def dataset_overview():
        return json.dumps({
            "rows": int(df.shape[0]),
            "columns": int(df.shape[1]),
            "data_types": {c: str(t) for c, t in df.dtypes.items()},
            "missing_values": {c: int(n) for c, n in df.isnull().sum().items() if n},
            "duplicate_rows": int(df.duplicated().sum()),
            "sample_records": json.loads(df.head(5).to_json(orient="records", date_format="iso")),
        }, default=str)

    @_safe
    def numeric_summary(column: str):
        column = resolve(column)
        series = numeric(column).dropna()
        if series.empty:
            return f"No valid numerical values found in {column}."
        return json.dumps({
            "column": column,
            "count": int(series.count()),
            "mean": round(float(series.mean()), 3),
            "median": round(float(series.median()), 3),
            "minimum": round(float(series.min()), 3),
            "maximum": round(float(series.max()), 3),
            "standard_deviation": round(float(series.std()), 3) if len(series) > 1 else None,
            "sum": round(float(series.sum()), 3),
        })

    @_safe
    def grouped_analysis(group_column: str, metric_column: str, operation: str = "mean"):
        group, metric = resolve(group_column), resolve(metric_column)
        operation = operation.lower().strip()
        if operation not in OPERATIONS:
            return "Unsupported operation. Use one of: " + ", ".join(OPERATIONS)

        values = df[metric] if operation == "count" else numeric(metric)
        frame = pd.DataFrame({"group": df[group], "value": values})
        result = (frame.groupby("group", dropna=False)["value"].agg(operation)
                  .reset_index()
                  .rename(columns={"group": group, "value": f"{operation}_{metric}"})
                  .sort_values(f"{operation}_{metric}", ascending=False).head(30))

        store_table(result)
        return result.to_string(index=False)

    @_safe
    def top_records(column: str, n: int = 5, ascending: bool = False):
        column = resolve(column)
        n = max(1, min(int(n), 20))
        result = df.sort_values(by=column, ascending=ascending, na_position="last").head(n)
        store_table(result)
        return result.iloc[:, :15].to_string(index=False)  # cap width for token use

    @_safe
    def column_correlation(column1: str, column2: str):
        c1, c2 = resolve(column1), resolve(column2)
        value = numeric(c1).corr(numeric(c2))
        if pd.isna(value):
            return "Correlation could not be calculated. Both columns need numeric values with variation."
        return json.dumps({"column_1": c1, "column_2": c2,
                           "pearson_correlation": round(float(value), 4)})

    @_safe
    def value_counts(column: str, top_n: int = 10):
        column = resolve(column)
        top_n = max(1, min(int(top_n), 30))
        counts = df[column].value_counts(dropna=False).head(top_n).reset_index()
        counts.columns = ["value", "count"]
        counts["percent"] = (counts["count"] / len(df) * 100).round(2)
        store_table(counts)
        return counts.to_string(index=False)

    @_safe
    def create_visualization(chart_type: str, x_column: str, y_column: str = ""):
        x = resolve(x_column)
        y = resolve(y_column) if y_column else None
        chart_type = chart_type.lower().strip()
        if chart_type not in CHART_TYPES:
            return "Supported chart types: " + ", ".join(CHART_TYPES) + "."

        # Point-level charts use a sample; aggregate charts use all rows.
        plot_df = df if len(df) <= MAX_PLOT_ROWS else df.sample(MAX_PLOT_ROWS, random_state=42)
        template = "plotly_white"

        def aggregate(limit):
            if y:
                agg = pd.DataFrame({x: df[x], y: numeric(y)})
                agg = agg.groupby(x, dropna=False)[y].sum().reset_index()
                return agg.sort_values(y, ascending=False).head(limit), y
            agg = df[x].value_counts(dropna=False).head(limit).reset_index()
            agg.columns = [x, "count"]
            return agg, "count"

        if chart_type == "histogram":
            fig = px.histogram(plot_df, x=x, title=f"Distribution of {x}", template=template)
        elif chart_type == "bar":
            agg, value = aggregate(20)
            fig = px.bar(agg, x=x, y=value, title=f"{value} by {x}", template=template)
        elif chart_type == "pie":
            agg, value = aggregate(10)
            fig = px.pie(agg, names=x, values=value, title=f"{value} by {x}", template=template)
        elif chart_type == "scatter":
            if not y:
                return "A y_column is required for a scatter plot."
            fig = px.scatter(plot_df, x=x, y=y, title=f"{x} vs {y}", template=template)
        elif chart_type == "line":
            if not y:
                return "A y_column is required for a line chart."
            fig = px.line(plot_df.sort_values(x), x=x, y=y, title=f"{y} over {x}", template=template)
        else:  # box
            fig = (px.box(plot_df, x=x, y=y, title=f"Box plot: {y} by {x}", template=template)
                   if y else px.box(plot_df, y=x, title=f"Box plot: {x}", template=template))

        fig.update_layout(height=420, margin=dict(l=40, r=20, t=50, b=40))
        output_store["chart"] = json.loads(fig.to_json())
        return f"Successfully created a {chart_type} chart using {x}" + (f" and {y}." if y else ".")

    def tool(func, name, description):
        return StructuredTool.from_function(func=func, name=name, description=description)

    return [
        tool(dataset_overview, "dataset_overview",
             "Dataset size, column names, data types, missing values, duplicate rows and sample records."),
        tool(numeric_summary, "numeric_summary",
             "Count, mean, median, min, max, standard deviation and sum of one numerical column (exact column name)."),
        tool(grouped_analysis, "grouped_analysis",
             "Group by one column and calculate mean, sum, min, max, median or count of another. "
             "Example: average salary by department. Shows a table to the user."),
        tool(top_records, "top_records",
             "Highest or lowest rows by a column. Use ascending=false for highest, true for lowest. Shows a table."),
        tool(column_correlation, "column_correlation",
             "Pearson correlation between two numerical columns."),
        tool(value_counts, "value_counts",
             "Most frequent values of a column with counts and percentages. Shows a table."),
        tool(create_visualization, "create_visualization",
             "Create an interactive chart. Types: histogram (x), bar (x, optional y summed), pie (x, optional y), "
             "scatter (x, y), line (x, y), box (x, optional y)."),
    ]
