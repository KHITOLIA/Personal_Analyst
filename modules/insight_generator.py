
import pandas as pd
import numpy as np


class InsightGenerator:

    @staticmethod
    def generate_insights(
        df,
        statistics,
        correlations,
        outliers
    ):

        insights = []

        # Dataset size
        insights.append({
            "type": "info",
            "title": "Dataset Overview",
            "description": (
                f"Your dataset contains {len(df):,} records "
                f"and {len(df.columns)} columns."
            )
        })

        # Skewness analysis
        for column, stats in statistics.items():

            skewness = stats.get("skewness", 0)

            if skewness > 1:

                insights.append({
                    "type": "warning",
                    "title": f"Positive Skewness: {column}",
                    "description": (
                        f"{column} has a positively skewed "
                        f"distribution (skewness: {skewness}). "
                        "High-value observations extend the right tail."
                    )
                })

            elif skewness < -1:

                insights.append({
                    "type": "warning",
                    "title": f"Negative Skewness: {column}",
                    "description": (
                        f"{column} has a negatively skewed "
                        f"distribution (skewness: {skewness}). "
                        "Low-value observations extend the left tail."
                    )
                })

        # Correlation analysis
        for item in correlations:

            correlation = item["correlation"]

            if abs(correlation) >= 0.7:

                direction = (
                    "positive"
                    if correlation > 0
                    else "negative"
                )

                insights.append({
                    "type": "success",
                    "title": "Strong Correlation Detected",
                    "description": (
                        f"{item['column1']} and {item['column2']} "
                        f"have a strong {direction} correlation "
                        f"of {correlation}."
                    )
                })

        # Outlier analysis
        for column, result in outliers.items():

            count = result["outlier_count"]

            if count > 0:

                insights.append({
                    "type": "warning",
                    "title": f"Potential Outliers: {column}",
                    "description": (
                        f"{count} potential outliers were identified "
                        f"in {column}, representing "
                        f"{result['outlier_percentage']}% "
                        "of its valid numerical observations."
                    )
                })

        # Missing values
        missing = df.isnull().sum()

        for column, count in missing.items():

            if count > 0:

                percentage = (count / len(df)) * 100

                insights.append({
                    "type": "warning",
                    "title": f"Missing Data: {column}",
                    "description": (
                        f"{count} missing values were found "
                        f"in {column} ({percentage:.2f}%)."
                    )
                })

        # Categorical concentration
        categorical_columns = df.select_dtypes(
            include=["object", "category", "string"]
        ).columns

        for column in categorical_columns:

            counts = df[column].value_counts(
                normalize=True,
                dropna=True
            )

            if not counts.empty and counts.iloc[0] >= 0.8:

                insights.append({
                    "type": "info",
                    "title": f"Category Concentration: {column}",
                    "description": (
                        f"The most frequent category in {column} "
                        f"represents {counts.iloc[0] * 100:.2f}% "
                        "of its non-missing records."
                    )
                })

        if not insights:

            insights.append({
                "type": "info",
                "title": "No Major Patterns Detected",
                "description": (
                    "No notable patterns were identified "
                    "by the current statistical rules."
                )
            })

        return insights
