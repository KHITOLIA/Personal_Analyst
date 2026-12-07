import re

import pandas as pd


class DataPreprocessor:

    @staticmethod
    def clean_column_names(df):
        """Lower-case, snake_case column names. Collisions get a numeric suffix."""
        df = df.copy()
        seen, names = {}, []

        for col in df.columns:
            base = re.sub(r"\s+", "_", str(col).strip()).lower() or "column"
            count = seen.get(base, 0)
            seen[base] = count + 1
            names.append(base if count == 0 else f"{base}_{count + 1}")

        df.columns = names
        return df

    @staticmethod
    def parse_datetime_columns(df):
        """Convert text columns that clearly contain dates to datetime."""
        df = df.copy()

        for col in df.select_dtypes(include=["object", "string"]).columns:
            values = df[col].dropna().astype(str)
            if values.empty:
                continue

            sample = values.head(200)
            if sample.str.contains(r"[-/:]", regex=True).mean() < 0.9:
                continue

            parsed = pd.to_datetime(sample, errors="coerce", format="mixed")
            if parsed.notna().mean() < 0.95:
                continue

            full = pd.to_datetime(df[col], errors="coerce", format="mixed")
            if full.notna().sum() >= 0.95 * df[col].notna().sum():
                df[col] = full

        return df

    @staticmethod
    def prepare(df):
        """Single entry point used by every route so all pages see the same data."""
        return DataPreprocessor.parse_datetime_columns(
            DataPreprocessor.clean_column_names(df)
        )

    @staticmethod
    def identify_column_types(df):
        numerical, categorical, datetime_columns, boolean_columns = [], [], [], []

        for column in df.columns:
            dtype = df[column].dtype

            if pd.api.types.is_bool_dtype(dtype):
                boolean_columns.append(column)
            elif pd.api.types.is_numeric_dtype(dtype):
                numerical.append(column)
            elif pd.api.types.is_datetime64_any_dtype(dtype):
                datetime_columns.append(column)
            else:
                categorical.append(column)

        return {
            "numerical": numerical,
            "categorical": categorical,
            "datetime": datetime_columns,
            "boolean": boolean_columns,
        }

    @staticmethod
    def get_missing_values(df):
        missing = df.isnull().sum()
        return {col: int(n) for col, n in missing.items() if n > 0}

    @staticmethod
    def remove_duplicates(df):
        cleaned = df.drop_duplicates().copy()
        return cleaned, len(df) - len(cleaned)

    @staticmethod
    def get_data_quality(df):
        total_cells = df.size
        missing_cells = int(df.isnull().sum().sum())
        completeness = ((total_cells - missing_cells) / total_cells * 100) if total_cells else 0

        return {
            "total_cells": int(total_cells),
            "missing_cells": missing_cells,
            "duplicate_rows": int(df.duplicated().sum()),
            "completeness": round(completeness, 2),
        }
