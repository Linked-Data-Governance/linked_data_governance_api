import pandas as pd
from io import StringIO
from enum import Enum


class ProjectStatus(Enum):
    Draft = 1
    Published = 2


def convert_csv_text_to_dataframe(csv_text: str) -> pd.DataFrame:
    """
    Convert CSV text into a pandas DataFrame.

    Args:
        csv_text (str): CSV data in string format.

    Returns:
        pd.DataFrame: DataFrame containing the parsed CSV data.
    """
    return pd.read_csv(StringIO(csv_text))
