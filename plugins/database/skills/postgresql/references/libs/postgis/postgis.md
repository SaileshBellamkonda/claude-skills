# PostGIS

Spatial types, SRIDs, spatial indexes and the index-friendly query patterns in PostGIS; open it for any geometry or
geography column, distance and radius queries, or deciding whether PostgreSQL's built-in geometric types suffice.

Applies to: PostGIS 3.7.0 on PostgreSQL 15 to 19 (3.7 "requires GEOS 3.10+, PostgreSQL 14-19, Proj 6.1+, and libgmp"; the
ranges of earlier releases were not checked)

## Contents

- [When to choose it](#when-to-choose-it)
- [Install and enable](#install-and-enable)
- [Geometry or geography](#geometry-or-geography)
- [SRIDs and coordinate order](#srids-and-coordinate-order)
- [Tables and indexes](#tables-and-indexes)
- [Queries that use the index](#queries-that-use-the-index)
- [Nearest neighbour](#nearest-neighbour)
- [Gotchas](#gotchas)
- [Sources](#sources)

## When to choose it

Core PostgreSQL has `point`, `box`, `circle` and `polygon` with GiST support: flat, unitless, with no coordinate
reference systems and no GIS functions. Choose PostGIS when you need real coordinates (longitude and latitude),
distances in metres, reprojection or any GIS function. For containment tests in a private flat space (a floor plan, a
pixel grid) the built-in types with a GiST index are lighter and enough.

## Install and enable

```sql
CREATE EXTENSION IF NOT EXISTS postgis;
```

- Raster and topology are separate extensions (`postgis_raster`, `postgis_topology`); create them only when needed.
- The installed PostGIS must support your PostgreSQL major; 3.7.0 supports 14 to 19.

## Geometry or geography

| | `geometry` | `geography` |
|---|---|---|
| Model | planar, any SRS | longitude and latitude on the spheroid; "Only lon/lat coordinate systems are supported" |
| Distance and area units | those of the SRID (degrees for 4326) | metres; "Query and measurement functions use units of meters" |
| Default SRID | set explicitly | 4326 |

- Use `geography` for global lon/lat data. Use `geometry` in a projected SRS for local data: it is faster and has more
  functions.
- `ST_Distance` on `geometry` with SRID 4326 returns degrees, not metres. Cast to `geography` or transform to a metric
  SRID first.
- A cast in `WHERE` or `ORDER BY` stops the planner from using an index built on the uncast column; store the type you
  query, or index the cast expression.

## SRIDs and coordinate order

| Function | Use |
|---|---|
| `ST_SetSRID(geom, srid)` | label the coordinates; "does not transform the geometry coordinates" |
| `ST_Transform(geom, srid)` | reproject |
| `ST_MakePoint(x, y)` | "For geodetic coordinates, X is longitude and Y is latitude": **lon, lat order** |

```sql
-- Insert a point: longitude first
INSERT INTO sales.stores (name, location)
VALUES ('Contoso Central', ST_SetSRID(ST_MakePoint(-122.3321, 47.6062), 4326)::geography);
```

- Latitude-first input (map UIs, many APIs) is the usual bug; swap at the boundary, not inside queries.
- `ST_MakePoint` returns a point with no SRID; wrap it in `ST_SetSRID` before comparing with 4326 data.

## Tables and indexes

```sql
CREATE TABLE sales.stores (
	id         UUID                   NOT NULL DEFAULT uuidv7(),   -- 18+; else uuid_generate_v4()
	name       TEXT                   NOT NULL,
	location   geography(Point, 4326) NOT NULL,
	created_at TIMESTAMPTZ            NOT NULL DEFAULT now(),
	CONSTRAINT pk_stores PRIMARY KEY (id),
	CONSTRAINT chk_stores_name CHECK (char_length(name) BETWEEN 1 AND 200)
);

CREATE INDEX idx_stores_location ON sales.stores USING gist (location);
```

- Constrain the type and SRID in the column definition (`geometry(Polygon, 4326)`) so wrong shapes and SRIDs are
  rejected at insert.
- A GiST index is the default spatial index.

## Queries that use the index

| Intent | Use | Not this |
|---|---|---|
| Within a radius | `ST_DWithin(a, b, distance)` | `ST_Distance(a, b) < n` |

- `ST_DWithin` "uses indexes via bounding-box comparison"; "Functions such as ST_Distance do not use indexes".
- The distance argument is in metres for `geography` (`ST_DWithin(geography, geography, distance_meters, use_spheroid =
  true)`) and in the SRID's units for `geometry` (`ST_DWithin(geometry, geometry, distance_of_srid)`).

```sql
-- Stores within 5 km of a point (geography: metres)
SELECT s.id, s.name
FROM sales.stores s
WHERE ST_DWithin(s.location, ST_SetSRID(ST_MakePoint($1, $2), 4326)::geography, 5000);
```

- Filter with `ST_DWithin` and compute `ST_Distance` only in the select list or `ORDER BY` of the surviving rows.

## Nearest neighbour

The `<->` operator in `ORDER BY` gives an index-assisted nearest-neighbour search:

```sql
SELECT s.id, s.name
FROM sales.places s
ORDER BY s.geom <-> 'SRID=3005;POINT(1011102 450541)'::geometry
LIMIT 10;
```

- "Index only kicks in if one of the geometries is a constant (not in a subquery/cte)". A comparison point computed in a
  subquery or CTE falls back to a full scan and sort; pass the point as a literal or bind parameter in the `ORDER BY`.
- For radius plus nearest, combine `WHERE ST_DWithin(...)` with `ORDER BY ... <-> ... LIMIT k`.

## Gotchas

| Mistake | Fix |
|---|---|
| `ST_MakePoint(lat, lon)` | longitude first: `ST_MakePoint(lon, lat)` |
| `ST_MakePoint` without `ST_SetSRID` | set the SRID (4326 for lon/lat) |
| `ST_SetSRID` used to reproject | it only relabels; use `ST_Transform` |
| `ST_Distance(a, b) < n` in `WHERE` | `ST_DWithin(a, b, n)` |
| Distances in degrees from `geometry` 4326 | use `geography` or transform to a metric SRID |
| Cast on the indexed column in `WHERE` | index the cast expression or store the right type |
| KNN with the reference point in a subquery or CTE | put the point in the `ORDER BY` as a constant |

## Sources

- https://postgis.net/documentation/
- https://postgis.net/news/
- https://postgis.net/docs/manual-3.7/en/
- https://postgis.net/docs/ST_DWithin.html
- https://postgis.net/docs/ST_MakePoint.html
- https://postgis.net/docs/ST_SetSRID.html
- https://postgis.net/docs/geometry_distance_knn.html
- https://postgis.net/docs/using_postgis_dbmanagement.html
- https://postgis.net/docs/using_postgis_query.html

Verified against PostGIS 3.7.0 on 2026-12-06.
