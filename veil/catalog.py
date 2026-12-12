from dataclasses import dataclass

K = 2                        # max rows kept per person
TABLE = "patients"

SEXES = ("F", "M")
ZIPS = ("110", "120", "130", "140", "150", "160", "170", "180", "190", "200",
        "210", "220", "230", "240", "250", "260", "270", "280", "290", "560")
COMMON_DIAGNOSES = ("asthma", "diabetes", "hypertension", "flu",
                    "fracture", "anxiety", "migraine")
DIAGNOSES = COMMON_DIAGNOSES + ("rare_x",)
AGE_BANDS = ("0-17", "18-34", "35-49", "50-64", "65+")
COST_BANDS = ("low", "mid", "high")


class CatalogError(Exception):
    pass


@dataclass(frozen=True)
class Column:
    name: str
    role: str                         # "identifier", "numeric" or "categorical"
    lo: int | None = None             # bounds, for numeric columns
    hi: int | None = None
    domain: tuple[str, ...] | None = None   # public values, for categorical columns


COLUMNS = {c.name: c for c in [
    Column("user_id", "identifier"),
    Column("age", "numeric", lo=0, hi=100),
    Column("cost", "numeric", lo=0, hi=10000),
    Column("sex", "categorical", domain=SEXES),
    Column("zip3", "categorical", domain=ZIPS),
    Column("diagnosis", "categorical", domain=DIAGNOSES),
    Column("age_band", "categorical", domain=AGE_BANDS),
    Column("cost_band", "categorical", domain=COST_BANDS),
]}


def get_column(name: str) -> Column:
    try:
        return COLUMNS[name]
    except KeyError:
        raise CatalogError(f"unknown column {name!r}") from None