import numpy as np
import pandas as pd


class OutlierDetector:

    @staticmethod
    def detect_outliers(df):
        results = {}

        for column in df.select_dtypes(include=np.number).columns:
            values = pd.to_numeric(df[column], errors="coerce").replace(
                [np.inf, -np.inf], np.nan
            )
            series = values.dropna()

            if len(series) < 4:
                continue

            q1, q3 = series.quantile(0.25), series.quantile(0.75)
            iqr = q3 - q1
            lower, upper = q1 - 1.5 * iqr, q3 + 1.5 * iqr

            mask = ((values < lower) | (values > upper)).to_numpy()
            positions = np.flatnonzero(mask)  # row positions, works for any index type

            results[column] = {
                "q1": round(float(q1), 3),
                "q3": round(float(q3), 3),
                "iqr": round(float(iqr), 3),
                "lower_bound": round(float(lower), 3),
                "upper_bound": round(float(upper), 3),
                "outlier_count": int(len(positions)),
                "outlier_percentage": round(len(positions) / len(series) * 100, 2),
                "outlier_indices": positions[:100].tolist(),
                "outlier_values": [float(v) for v in values.iloc[positions[:20]]],
            }

        return results
