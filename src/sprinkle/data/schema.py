"""Schema definitions for household dataset."""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field, field_validator, model_validator


VALID_REGIONS = {"South West", "Mid West", "East", "North", "Central"}
VALID_CYCLES = {"A", "B"}


class HouseholdRecord(BaseModel):
    """One row in the household_predictions table.

    Field names mirror the source Excel columns exactly so that the ingestion
    script can do a direct dict-unpack from a pandas row without renaming.
    Boolean columns come in as Python bool from openpyxl; int/float columns
    are validated and coerced explicitly.
    """

    # --- Identifiers --------------------------------------------------------
    id: int = Field(..., description="Surrogate integer primary key from source")
    household_id: str = Field(..., description="Unique household string identifier")
    district: str = Field(..., description="Administrative district name")
    village: str = Field(..., description="Village name")
    cluster: str = Field(
        ...,
        description=(
            "Group of neighboring villages sharing resources and infrastructure "
            "such as water sources and markets"
        ),
    )
    region: str = Field(..., description="Program region (one of 5 values)")
    cohort: int = Field(
        ..., description="Group of clusters by launch year (2023–2025)"
    )
    cycle: str = Field(
        ..., description="Activity period cycle – 'A' or 'B'"
    )
    evaluation_month: int = Field(
        ...,
        ge=1,
        le=36,
        description="Month number within the program at which evaluation was conducted",
    )

    # --- Crop adoption flags ------------------------------------------------
    cassava: bool = Field(..., description="Household is growing cassava")
    maize: bool = Field(..., description="Household is growing maize")
    ground_nuts: bool = Field(..., description="Household is growing ground nuts")
    irish_potatoes: bool = Field(..., description="Household is growing Irish potatoes")
    sweet_potatoes: bool = Field(..., description="Household is growing sweet potatoes")
    perennial_crops_grown_food_banana: bool = Field(
        ..., description="Household is growing food banana"
    )

    # --- Household characteristics ------------------------------------------
    tot_hhmembers: int = Field(
        ..., ge=1, description="Total number of household members"
    )
    business_participation: bool = Field(
        ...,
        description="At least one household member participates in a business",
    )
    Land_size_for_Crop_Agriculture_Acres: int = Field(
        ..., ge=0, description="Total land under crop agriculture in acres"
    )
    farm_implements_owned: int = Field(
        ..., ge=0, description="Total number of farm implements owned by the household"
    )
    vsla_participation: bool = Field(
        ...,
        description="At least one household member participates in a VSLA",
    )

    # --- Water & outcomes ---------------------------------------------------
    Average_Water_Consumed_Per_Day: int = Field(
        ..., ge=0, description="Average water consumed per day in jerrycans"
    )
    prediction: bool = Field(
        ..., description="Household is predicted to hit its income/production target"
    )
    predicted_income: float = Field(
        ..., ge=0.0, description="Predicted income + production value (USD)"
    )
    date: datetime = Field(..., description="Date of data collection")
    created_at: str = Field(..., description="ISO timestamp of database insertion")

    # --- Validators ---------------------------------------------------------

    @field_validator("region")
    @classmethod
    def validate_region(cls, v: str) -> str:
        if v not in VALID_REGIONS:
            raise ValueError(
                f"Unknown region '{v}'. Expected one of {VALID_REGIONS}"
            )
        return v

    @field_validator("cycle")
    @classmethod
    def validate_cycle(cls, v: str) -> str:
        if v not in VALID_CYCLES:
            raise ValueError(
                f"Unknown cycle '{v}'. Expected one of {VALID_CYCLES}"
            )
        return v

    @field_validator("predicted_income", mode="before")
    @classmethod
    def round_income(cls, v: float) -> float:
        """Round to 6 dp to avoid float noise from Excel."""
        return round(float(v), 6)

    @model_validator(mode="after")
    def cohort_range(self) -> "HouseholdRecord":
        if not (2020 <= self.cohort <= 2030):
            raise ValueError(f"Cohort year {self.cohort} looks implausible")
        return self

    # --- Helpers ------------------------------------------------------------

    def to_db_tuple(self) -> tuple:
        """Return values in the exact column order used by INSERT statements."""
        return (
            self.id,
            self.household_id,
            self.district,
            self.village,
            self.cluster,
            self.region,
            self.cohort,
            self.cycle,
            self.evaluation_month,
            int(self.cassava),
            int(self.maize),
            int(self.ground_nuts),
            int(self.irish_potatoes),
            int(self.sweet_potatoes),
            int(self.perennial_crops_grown_food_banana),
            self.tot_hhmembers,
            int(self.business_participation),
            self.Land_size_for_Crop_Agriculture_Acres,
            self.farm_implements_owned,
            int(self.vsla_participation),
            self.Average_Water_Consumed_Per_Day,
            int(self.prediction),
            self.predicted_income,
            self.date.strftime("%Y-%m-%d"),
            self.created_at,
        )


# ---------------------------------------------------------------------------
# DDL — generated from the model above so it never drifts out of sync
# ---------------------------------------------------------------------------

CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS household_predictions (
    -- Identifiers
    id                                   INTEGER PRIMARY KEY,
    household_id                         TEXT    NOT NULL UNIQUE,
    district                             TEXT    NOT NULL,
    village                              TEXT    NOT NULL,
    cluster                              TEXT    NOT NULL,
    region                               TEXT    NOT NULL,
    cohort                               INTEGER NOT NULL,
    cycle                                TEXT    NOT NULL CHECK (cycle IN ('A', 'B')),
    evaluation_month                     INTEGER NOT NULL CHECK (evaluation_month BETWEEN 1 AND 36),

    -- Crop adoption (0/1 booleans stored as INTEGER for SQL aggregation)
    cassava                              INTEGER NOT NULL CHECK (cassava IN (0, 1)),
    maize                                INTEGER NOT NULL CHECK (maize IN (0, 1)),
    ground_nuts                          INTEGER NOT NULL CHECK (ground_nuts IN (0, 1)),
    irish_potatoes                       INTEGER NOT NULL CHECK (irish_potatoes IN (0, 1)),
    sweet_potatoes                       INTEGER NOT NULL CHECK (sweet_potatoes IN (0, 1)),
    perennial_crops_grown_food_banana    INTEGER NOT NULL CHECK (perennial_crops_grown_food_banana IN (0, 1)),

    -- Household characteristics
    tot_hhmembers                        INTEGER NOT NULL,
    business_participation               INTEGER NOT NULL CHECK (business_participation IN (0, 1)),
    Land_size_for_Crop_Agriculture_Acres INTEGER NOT NULL,
    farm_implements_owned                INTEGER NOT NULL,
    vsla_participation                   INTEGER NOT NULL CHECK (vsla_participation IN (0, 1)),

    -- Water & outcomes
    Average_Water_Consumed_Per_Day       INTEGER NOT NULL,
    prediction                           INTEGER NOT NULL CHECK (prediction IN (0, 1)),
    predicted_income                     REAL    NOT NULL,
    date                                 TEXT    NOT NULL,   -- stored as YYYY-MM-DD
    created_at                           TEXT    NOT NULL
);
""".strip()

CREATE_INDEXES_SQL = [
    "CREATE INDEX IF NOT EXISTS idx_hp_region   ON household_predictions (region);",
    "CREATE INDEX IF NOT EXISTS idx_hp_district ON household_predictions (district);",
    "CREATE INDEX IF NOT EXISTS idx_hp_cluster  ON household_predictions (cluster);",
    "CREATE INDEX IF NOT EXISTS idx_hp_cohort   ON household_predictions (cohort);",
    "CREATE INDEX IF NOT EXISTS idx_hp_pred     ON household_predictions (prediction);",
    # Compound index for the most common analytical pattern: region + prediction
    "CREATE INDEX IF NOT EXISTS idx_hp_region_pred ON household_predictions (region, prediction);",
]

INSERT_SQL = """
INSERT OR IGNORE INTO household_predictions VALUES (
    ?,?,?,?,?,?,?,?,?,
    ?,?,?,?,?,?,
    ?,?,?,?,?,
    ?,?,?,?,?
)
""".strip()
