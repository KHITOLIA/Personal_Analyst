
import os
import pandas as pd


class DataLoader:

    SUPPORTED_EXTENSIONS = {"csv", "xlsx", "xls"}

    MAX_ROWS = 200000
    MAX_COLUMNS = 300

    @staticmethod
    def load_dataset(file_path):

        if not os.path.exists(file_path):
            raise FileNotFoundError("Dataset does not exist.")

        extension = file_path.rsplit(".", 1)[-1].lower()

        if extension not in DataLoader.SUPPORTED_EXTENSIONS:
            raise ValueError("Unsupported dataset format.")

        try:

            if extension == "csv":

                df = None

                encodings = [
                    "utf-8",
                    "utf-8-sig",
                    "latin-1"
                ]

                for encoding in encodings:

                    try:
                        df = pd.read_csv(
                            file_path,
                            encoding=encoding,
                            on_bad_lines="error",
                            nrows=DataLoader.MAX_ROWS + 1
                        )
                        break

                    except UnicodeDecodeError:
                        continue

                if df is None:
                    raise ValueError("Unable to decode CSV file.")

            elif extension in ["xlsx", "xls"]:

                engine = "openpyxl" if extension == "xlsx" else "xlrd"

                df = pd.read_excel(
                    file_path,
                    engine=engine,
                    nrows=DataLoader.MAX_ROWS + 1
                )

            if df.empty:
                raise ValueError("The uploaded dataset is empty.")

            if len(df) > DataLoader.MAX_ROWS:
                raise ValueError(
                    f"Dataset exceeds the maximum of "
                    f"{DataLoader.MAX_ROWS} rows."
                )

            if len(df.columns) > DataLoader.MAX_COLUMNS:
                raise ValueError(
                    f"Dataset exceeds the maximum of "
                    f"{DataLoader.MAX_COLUMNS} columns."
                )

            # Clean column names
            df.columns = [
                str(col).strip() for col in df.columns
            ]

            if any(not col for col in df.columns):
                raise ValueError("Dataset contains empty column names.")

            if df.columns.duplicated().any():
                raise ValueError("Dataset contains duplicate column names.")

            return df

        except (ValueError, FileNotFoundError):
            raise

        except Exception as error:

            raise ValueError(
                f"Unable to read dataset: {str(error)}"
            ) from error
