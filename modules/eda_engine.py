import json

import numpy as np
import pandas as pd
import plotly.express as px
from scipy.stats import kurtosis, skew

from modules.insight_generator import InsightGenerator
from modules.outlier_detection import OutlierDetector

MAX_SAMPLE = 5000            # rows sent to the browser per chart
MAX_NUMERIC_CHARTS = 8
MAX_CATEGORICAL_CHARTS = 6
MAX_HEATMAP_COLUMNS = 20
MAX_CATEGORY_CARDINALITY = 50


def _finite(value, digits=3):
    """Round a number, or return None for NaN/inf (NaN is invalid JSON)."""
    try:
        value = float(value)
    except (TypeError, ValueError):
        return None
    return round(value, digits) if np.isfinite(value) else None


def _fig(fig, height):
    fig.update_layout(height=height, margin=dict(l=40, r=20, t=50, b=40))
    return json.loads(fig.to_json())


class EDAEngine:

    @staticmethod
    def analyze(df, include_charts=True):
        df = df.copy().replace([np.inf, -np.inf], np.nan)

        numerical = df.select_dtypes(include=np.number).columns.tolist()
        categorical = df.select_dtypes(
            include=["object", "category", "string"]
        ).columns.tolist()

        # 1. Statistics
        statistics = {}
        for column in numerical:
            series = pd.to_numeric(df[column], errors="coerce").dropna()
            if series.empty:
                continue

            varies = series.nunique() > 1  # skew/kurtosis are undefined for constants
            statistics[column] = {
                "count": int(series.count()),
                "mean": _finite(series.mean()),
                "median": _finite(series.median()),
                "std": _finite(series.std()),
                "min": _finite(series.min()),
                "max": _finite(series.max()),
                "skewness": (_finite(skew(series)) or 0.0) if varies and len(series) > 2 else 0.0,
                "kurtosis": (_finite(kurtosis(series)) or 0.0) if varies and len(series) > 3 else 0.0,
            }

        # 2. Correlations (undefined pairs, e.g. constant columns, are skipped
        #    rather than reported as 0)
        corr = df[numerical].corr() if len(numerical) >= 2 else pd.DataFrame()
        correlations = []
        for i, c1 in enumerate(numerical):
            for c2 in numerical[i + 1:]:
                value = corr.loc[c1, c2]
                if pd.notna(value):
                    correlations.append({
                        "column1": c1, "column2": c2, "correlation": round(float(value), 3)
                    })
        correlations.sort(key=lambda x: abs(x["correlation"]), reverse=True)

        # 3. Outliers
        outliers = OutlierDetector.detect_outliers(df)

        # 4. Charts
        charts = {}
        sampled = len(df) > MAX_SAMPLE

        if include_charts:
            sample = df.sample(MAX_SAMPLE, random_state=42) if sampled else df
            plot_cols = [c for c in numerical if c in statistics][:MAX_NUMERIC_CHARTS]

            for col in plot_cols:
                charts[f"hist_{col}"] = _fig(px.histogram(
                    sample, x=col, nbins=30, title=f"Distribution of {col}",
                    template="plotly_white"), 360)
                charts[f"box_{col}"] = _fig(px.box(
                    sample, y=col, title=f"Box plot: {col}",
                    template="plotly_white"), 360)

            if len(numerical) >= 2:
                heat_cols = numerical[:MAX_HEATMAP_COLUMNS]
                charts["correlation_heatmap"] = _fig(px.imshow(
                    corr.loc[heat_cols, heat_cols], text_auto=".2f",
                    color_continuous_scale="RdBu_r", zmin=-1, zmax=1,
                    title="Correlation heatmap", aspect="auto"),
                    max(380, 28 * len(heat_cols) + 120))

            shown = 0
            for col in categorical:
                if shown >= MAX_CATEGORICAL_CHARTS:
                    break
                if df[col].nunique(dropna=True) > MAX_CATEGORY_CARDINALITY:
                    continue  # ID/name-like columns make unreadable bar charts
                counts = (df[col].fillna("Missing").astype(str)
                          .value_counts().head(15).reset_index())
                counts.columns = ["Category", "Count"]
                charts[f"bar_{col}"] = _fig(px.bar(
                    counts, x="Category", y="Count",
                    title=f"Category distribution: {col}",
                    template="plotly_white"), 360)
                shown += 1

            for pair in correlations[:3]:
                c1, c2 = pair["column1"], pair["column2"]
                charts[f"scatter_{c1}_{c2}"] = _fig(px.scatter(
                    sample, x=c1, y=c2, title=f"{c1} vs {c2}",
                    template="plotly_white"), 380)

            missing = df.isnull().sum()
            missing = missing[missing > 0].sort_values(ascending=False).head(20)
            if not missing.empty:
                charts["missing_values"] = _fig(px.bar(
                    x=missing.index.astype(str), y=missing.values,
                    labels={"x": "Column", "y": "Missing values"},
                    title="Missing values by column", template="plotly_white"), 340)

        # 5. Insights
        insights = InsightGenerator.generate_insights(df, statistics, correlations, outliers)

        return {
            "statistics": statistics,
            "correlations": correlations,
            "outliers": outliers,
            "insights": insights,
            "charts": charts,
            "numerical_columns": numerical,
            "categorical_columns": categorical,
            "meta": {
                "rows": int(len(df)),
                "sampled": bool(sampled and include_charts),
                "sample_size": MAX_SAMPLE,
            },
        }
