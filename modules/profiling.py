import pandas as pd

from modules.preprocessing import DataPreprocessor


class DataProfiler:

    @staticmethod
    def to_records(df):
        """JSON/template-safe records: NaN -> None, datetimes -> short strings."""
        part = df.copy()

        for col in part.columns:
            if pd.api.types.is_datetime64_any_dtype(part[col]):
                part[col] = (
                    part[col].dt.strftime("%Y-%m-%d %H:%M:%S")
                    .str.replace(" 00:00:00", "", regex=False)
                )

        part = part.astype(object).where(part.notna(), None)
        return part.to_dict(orient="records")

    @staticmethod
    def generate_profile(df):
        types = DataPreprocessor.identify_column_types(df)
        total_rows = len(df)

        numerical_summary = {}
        if types["numerical"]:
            numerical_summary = df[types["numerical"]].describe().round(2).to_dict()

        column_details = []
        for column in df.columns:
            missing = int(df[column].isnull().sum())
            column_details.append({
                "name": column,
                "dtype": str(df[column].dtype),
                "non_null": int(df[column].count()),
                "missing": missing,
                "missing_pct": round(missing / total_rows * 100, 1) if total_rows else 0,
                "unique": int(df[column].nunique()),
            })

        return {
            "total_rows": int(total_rows),
            "total_columns": int(len(df.columns)),
            "numerical_columns": types["numerical"],
            "categorical_columns": types["categorical"],
            "datetime_columns": types["datetime"],
            "boolean_columns": types["boolean"],
            "missing_values": DataPreprocessor.get_missing_values(df),
            "quality": DataPreprocessor.get_data_quality(df),
            "numerical_summary": numerical_summary,
            "column_details": column_details,
            "first_five": DataProfiler.to_records(df.head(5)),
            "last_five": DataProfiler.to_records(df.tail(5)),
        }
