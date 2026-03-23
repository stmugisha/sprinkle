"""Load Excel Test data into DB."""

import os
import sqlite3
import pandas as pd

DATA_DIR = "./raw/test_data.xlsx"

def to_sql(data_dir: os.PathLike):
	"""Load data in data_dir into a sqlite database."""
	data_df = pd.read_excel(DATA_DIR)
	print(f"test data_shape: {data_df.shape}")
	# create sqlite db
	conn = sqlite3.connect('sprinkle.db')