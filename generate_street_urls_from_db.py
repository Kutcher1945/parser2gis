"""
Генератор ссылок для парсинга улиц 2GIS из базы данных address_street.

Использование:
    python generate_street_urls_from_db.py
    python generate_street_urls_from_db.py almaty kz
"""
from __future__ import annotations

import sys
import urllib.parse

import re

import psycopg2

DB = dict(
    host='10.100.200.150',
    port=5439,
    dbname='sitcenter_postgis_datalake',
    user='la_noche_estrellada',
    password='Cfq,thNb13@',
)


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
    r'^тракт\.': 'тракт ',
}

SKIP_PATTERNS = [
    r'^\d+$',           # только цифры ("14")
    r'^СТ ',            # садовые товарищества
    r'^ДСК ',           # дачные кооперативы
    r'^ГСК ',
    r'^жилой массив',
    r'^квартал \S+$',   # квартал + одно слово без имени
]


def expand_abbreviation(name: str) -> str:
    """Раскрывает сокращения в названии улицы."""
    for pattern, replacement in ABBREV_MAP.items():
        name = re.sub(pattern, replacement, name, flags=re.IGNORECASE)
    return name.strip()


def should_skip(name: str) -> bool:
    """Пропускаем записи, которые не являются улицами."""
    for pattern in SKIP_PATTERNS:
        if re.match(pattern, name, re.IGNORECASE):
            return True
    return False


def generate_urls_from_db(city_code: str = 'almaty', domain: str = 'kz') -> list[str]:
    """Подключается к БД, берёт все названия улиц и генерирует поисковые URL 2GIS.

    Args:
        city_code: Код города в 2GIS (например 'almaty').
        domain: Домен 2GIS (например 'kz').

    Returns:
        Список URL-ов для парсинга.
    """
    print('Подключение к базе данных...')
    conn = psycopg2.connect(**DB)
    cur = conn.cursor()

    cur.execute("""
        SELECT DISTINCT street_name
        FROM address_street
        WHERE street_name IS NOT NULL
          AND street_name != ''
        ORDER BY street_name
    """)
    streets = [row[0] for row in cur.fetchall()]

    cur.close()
    conn.close()
    print(f'Найдено улиц в БД: {len(streets)}')

    base = f'https://2gis.{domain}/{city_code}/search'
    urls = []
    skipped = 0
    for street_name in streets:
        if should_skip(street_name):
            skipped += 1
            continue
        expanded = expand_abbreviation(street_name)
        query = urllib.parse.quote(expanded, safe='')
        url = f'{base}/{query}/filters/sort=name'
        urls.append(url)

    print(f'Пропущено нерелевантных записей: {skipped}')
    return urls


if __name__ == '__main__':
    city_code = sys.argv[1] if len(sys.argv) > 1 else 'almaty'
    domain = sys.argv[2] if len(sys.argv) > 2 else 'kz'

    urls = generate_urls_from_db(city_code, domain)

    output_file = f'streets_{city_code}_from_db.txt'
    with open(output_file, 'w', encoding='utf-8') as f:
        for url in urls:
            f.write(url + '\n')

    print(f'Сохранено {len(urls)} ссылок → {output_file}')
    print()
    print('Запусти парсер командой:')
    print(f'  python3 parser-2gis.py --urls-file {output_file} '
          f'-o streets_{city_code}.csv -f csv '
          f'--writer.csv.remove-duplicates=yes --chrome.headless=yes')
