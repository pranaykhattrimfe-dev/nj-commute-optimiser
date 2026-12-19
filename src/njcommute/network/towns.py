"""Point -> NJ municipality lookup (boundaries from sources.overture.fetch_towns)."""
from __future__ import annotations
from functools import cached_property
import pandas as pd, pyarrow.parquet as pq, shapely
from ..config import PATHS


class TownLocator:
    def __init__(self, path=PATHS.towns):
        self.path = path

    @cached_property
    def table(self) -> pd.DataFrame:
        return pq.read_table(self.path).to_pandas()

    @cached_property
    def _tree(self):
        return shapely.STRtree(shapely.from_wkb(self.table.wkb.values))

    def town(self, lat: float, lon: float) -> str | None:
        """'Name|County' of the municipality containing the point, or None outside NJ."""
        hit = self._tree.query(shapely.Point(lon, lat), predicate="within")
        if not len(hit): return None
        r = self.table.iloc[hit[0]]
        return f"{r['name']}|{r['county']}"
