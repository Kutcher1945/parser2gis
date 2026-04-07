from __future__ import annotations

import re
from typing import Any, TYPE_CHECKING

import psycopg2
import psycopg2.extras

from ...logger import logger
from .file_writer import FileWriter

if TYPE_CHECKING:
    from ..options import WriterOptions


# Abbreviation expansion map (same as in generate_street_urls_from_db.py)
ABBREV_MAP = {
    r'^ул\.': 'улица ',
    r'^пр\.': 'проспект ',
    r'^пер\.': 'переулок ',
    r'^бульв\.': 'бульвар ',
    r'^пл\.': 'площадь ',
    r'^ш\.': 'шоссе ',
    r'^наб\.': 'набережная ',
    r'^пр-д\.': 'проезд ',
    r'^туп\.': 'тупик ',
    r'^мкр\.': 'микрорайон ',
    r'^кв\.': 'квартал ',
}


def expand_abbreviation(name: str) -> str:
    """Expand street name abbreviations."""
    for pattern, replacement in ABBREV_MAP.items():
        name = re.sub(pattern, replacement, name, flags=re.IGNORECASE)
    return name.strip()


class PGWriter(FileWriter):
    """Writer that updates address_street table in PostgreSQL with 2GIS data.

    Updates the following columns:
        - coordinates_2gis: geometry from 2GIS (MULTILINESTRING or POINT)
        - marker:            centroid point from 2GIS
        - geometry_wkt:      raw WKT string of the geometry
        - geometry_length:   street length in meters from 2GIS statistics
    """

    def __init__(self, file_path: str, writer_options: WriterOptions,
                 db_params: dict) -> None:
        super().__init__(file_path, writer_options)
        self._db_params = db_params
        self._conn = None
        self._updated = 0
        self._not_found = 0

    def __enter__(self) -> PGWriter:
        # Don't open a file — open DB connection instead
        self._conn = psycopg2.connect(**self._db_params)
        self._conn.autocommit = False
        logger.info('PGWriter: подключение к БД установлено.')
        return self

    def __exit__(self, *exc_info) -> None:
        if self._conn:
            if exc_info[0] is None:
                self._conn.commit()
                logger.info('PGWriter: транзакция зафиксирована. '
                            'Обновлено: %d, не найдено: %d.',
                            self._updated, self._not_found)
            else:
                self._conn.rollback()
                logger.error('PGWriter: транзакция отменена из-за ошибки.')
            self._conn.close()

    def write(self, catalog_doc: Any) -> None:
        """Update address_street with 2GIS street data."""
        if not self._check_catalog_doc(catalog_doc):
            return

        item = catalog_doc['result']['items'][0]

        # Only process geo-objects (streets, roads, etc.)
        item_type = item.get('type', '')
        if item_type not in ('street', 'road', 'crossroad'):
            return

        # Only process items from Almaty
        city_alias = item.get('city_alias', '')
        adm_div = item.get('adm_div', [])
        city_names = {d.get('name', '').lower() for d in adm_div if d.get('type') == 'city'}
        if city_alias != 'almaty' and 'алматы' not in city_names:
            logger.debug('PGWriter: пропуск — не Алматы: %s', item.get('full_name'))
            return

        name = item.get('name') or item.get('full_name', '')
        if not name:
            return

        geometry = item.get('geometry', {})
        centroid_wkt = geometry.get('centroid')   # "POINT(lon lat)"
        selection_wkt = geometry.get('selection') # "MULTILINESTRING(...)"

        statistics = item.get('statistics', {})
        length = statistics.get('length') if statistics else None

        point = item.get('point', {})
        lat = point.get('lat') if point else None
        lon = point.get('lon') if point else None

        # Use selection geometry if available, otherwise centroid
        geom_wkt = selection_wkt or centroid_wkt

        self._update_db(name, geom_wkt, centroid_wkt, lat, lon, length)

    def _update_db(self, name: str, geom_wkt: str | None,
                   centroid_wkt: str | None, lat: float | None,
                   lon: float | None, length: float | None) -> None:
        """Match street by name and update its 2GIS fields."""
        cur = self._conn.cursor()

        # Strip full type prefix from 2GIS name to get bare name
        # e.g. "улица Карасай батыра" → "Карасай батыра"
        bare_name = re.sub(
            r'^(улица|проспект|переулок|бульвар|площадь|шоссе|набережная'
            r'|проезд|тупик|микрорайон|квартал|тракт|аллея|въезд)\s+',
            '', name, flags=re.IGNORECASE
        ).strip()

        # 1. Exact match on full name
        # 2. Match on bare name against full DB name (ул.Карасай батыра ILIKE %Карасай батыра%)
        # 3. Match normalizing DB abbreviations via REGEXP_REPLACE
        cur.execute("""
            SELECT id FROM address_street
            WHERE LOWER(street_name) = LOWER(%s)
               OR LOWER(street_name) = LOWER(%s)
               OR street_name ILIKE %s
               OR REGEXP_REPLACE(LOWER(street_name),
                    '^(ул|пр|пер|бульв|пл|ш|наб|пр-д|туп|мкр|кв|алл)\.',
                    '', 'i') ILIKE LOWER(%s)
            LIMIT 1
        """, (name, bare_name, f'%{bare_name}%', f'%{bare_name}%'))

        row = cur.fetchone()
        if row:
            street_id = row[0]
            self._do_update(cur, street_id, name, geom_wkt,
                            centroid_wkt, lat, lon, length)
            cur.close()
            return

        self._not_found += 1
        logger.debug('PGWriter: улица не найдена в БД: "%s"', name)
        cur.close()

    def _do_update(self, cur: Any, street_id: int, name: str,
                   geom_wkt: str | None, centroid_wkt: str | None,
                   lat: float | None, lon: float | None,
                   length: float | None) -> None:
        """Execute UPDATE for a matched street record."""
        updates = []
        params: list = []

        if geom_wkt:
            updates.append('coordinates_2gis = ST_GeomFromText(%s, 4326)')
            params.append(geom_wkt)

        if centroid_wkt:
            updates.append('marker = ST_GeomFromText(%s, 4326)')
            params.append(centroid_wkt)
        elif lat is not None and lon is not None:
            updates.append('marker = ST_SetSRID(ST_MakePoint(%s, %s), 4326)')
            params.extend([lon, lat])

        if geom_wkt:
            updates.append('geometry_wkt = %s')
            params.append(geom_wkt)

        if length is not None:
            updates.append('geometry_length = %s')
            params.append(length)

        if not updates:
            return

        params.append(street_id)
        sql = f"UPDATE address_street SET {', '.join(updates)} WHERE id = %s"
        cur.execute(sql, params)

        self._updated += 1
        if self._options.verbose:
            logger.info('PGWriter: обновлена улица [%d] "%s"', street_id, name)
