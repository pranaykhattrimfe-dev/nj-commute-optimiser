"""Downloads from Overture Maps (public S3, built from OpenStreetMap and government open data):
road segments, NJ municipalities and address points. One helper opens any theme/type."""
from __future__ import annotations
import pyarrow as pa, pyarrow.compute as pc, pyarrow.dataset as ds, pyarrow.parquet as pq, shapely
from pyarrow import fs
from ..config import PATHS, REGION


def dataset(theme: str, typ: str, release: str = REGION.overture_release) -> ds.Dataset:
    s3 = fs.S3FileSystem(anonymous=True, region="us-west-2")
    return ds.dataset(f"overturemaps-us-west-2/release/{release}/theme={theme}/type={typ}",
                      filesystem=s3, format="parquet")


def bbox_filter(inside: bool = False):
    b = REGION
    if inside:
        return ((pc.field("bbox", "xmin") > b.xmin) & (pc.field("bbox", "xmax") < b.xmax)
                & (pc.field("bbox", "ymin") > b.ymin) & (pc.field("bbox", "ymax") < b.ymax))
    return ((pc.field("bbox", "xmin") < b.xmax) & (pc.field("bbox", "xmax") > b.xmin)
            & (pc.field("bbox", "ymin") < b.ymax) & (pc.field("bbox", "ymax") > b.ymin))


def fetch_roads(out=PATHS.roads):
    d = dataset("transportation", "segment")
    flt = bbox_filter() & (pc.field("subtype") == "road")
    cols = ["id", "class", "subclass", "connectors", "access_restrictions", "speed_limits", "geometry"]
    writer, n = None, 0
    for frag in d.get_fragments(filter=flt):
        for rg in frag.split_by_row_group(filter=flt):
            t = rg.to_table(columns=cols, filter=flt)
            if not t.num_rows: continue
            writer = writer or pq.ParquetWriter(out, t.schema, compression="zstd")
            writer.write_table(t); n += t.num_rows
    if writer: writer.close()
    return n


def fetch_towns(out=PATHS.towns):
    """NJ municipalities: boundary, label point (moved inside if needed), county, population."""
    nj = pc.field("region") == "US-NJ"
    div = dataset("divisions", "division").to_table(
        filter=nj, columns=["id", "names", "population", "hierarchies", "geometry"])
    area = dataset("divisions", "division_area").to_table(
        filter=nj & (pc.field("subtype") == "locality") & (pc.field("class") == "land"),
        columns=["division_id", "geometry"])
    by_id = {r["id"]: r for r in div.to_pylist()}
    rows = []
    for r in area.to_pylist():
        d = by_id.get(r["division_id"])
        if not d: continue
        county = next((h["name"].replace(" County", "") for h in (d["hierarchies"] or [[]])[0]
                       if h["subtype"] == "county"), None)
        poly, pt = shapely.from_wkb(r["geometry"]), shapely.from_wkb(d["geometry"])
        if not poly.contains(pt): pt = poly.point_on_surface()
        rows.append(dict(division_id=d["id"], name=d["names"]["primary"], county=county,
                         population=d["population"], lat=pt.y, lon=pt.x, wkb=shapely.to_wkb(poly)))
    pq.write_table(pa.Table.from_pylist(rows), out)
    return len(rows)


def fetch_addresses(out=PATHS.addresses):
    d = dataset("addresses", "address")
    t = d.to_table(columns=["number", "street", "unit", "postcode", "postal_city", "bbox"],
                   filter=(pc.field("country") == "US") & bbox_filter(inside=True))
    t = (t.append_column("lat", pc.struct_field(t["bbox"], "ymin"))
          .append_column("lon", pc.struct_field(t["bbox"], "xmin")).drop(["bbox"]))
    pq.write_table(t, out)
    return t.num_rows
