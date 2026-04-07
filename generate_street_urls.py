"""
Генератор ссылок для парсинга улиц 2GIS.

Использование:
    python generate_street_urls.py                    # Алматы по умолчанию
    python generate_street_urls.py almaty kz          # Алматы явно
    python generate_street_urls.py moscow ru          # Москва
    python generate_street_urls.py astana kz          # Астана

Выводит список URL-ов, которые можно передать в парсер:
    parser-2gis --urls-from streets.txt -o output.csv
"""
from __future__ import annotations

import sys
import urllib.parse


# Типы улиц для поиска (покрывают все основные категории)
STREET_TYPES = [
    'улица',
    'проспект',
    'переулок',
    'бульвар',
    'микрорайон',
    'площадь',
    'шоссе',
    'набережная',
    'проезд',
    'тупик',
    'аллея',
    'въезд',
]


def generate_street_urls(city_code: str, domain: str) -> list[str]:
    """Генерирует список поисковых URL-ов для всех типов улиц в городе.

    Args:
        city_code: Код города в 2GIS (например 'almaty', 'moscow').
        domain: Домен 2GIS (например 'kz', 'ru').

    Returns:
        Список URL-ов для парсинга.
    """
    urls = []
    base = f'https://2gis.{domain}/{city_code}/search'

    for street_type in STREET_TYPES:
        query = urllib.parse.quote(street_type, safe='')
        url = f'{base}/{query}/filters/sort=name'
        urls.append(url)

    return urls


if __name__ == '__main__':
    city_code = sys.argv[1] if len(sys.argv) > 1 else 'almaty'
    domain = sys.argv[2] if len(sys.argv) > 2 else 'kz'

    urls = generate_street_urls(city_code, domain)

    output_file = f'streets_{city_code}.txt'
    with open(output_file, 'w', encoding='utf-8') as f:
        for url in urls:
            f.write(url + '\n')

    print(f'Сгенерировано {len(urls)} ссылок → {output_file}')
    print()
    for url in urls:
        print(url)

    print()
    print('Запусти парсер командой:')
    print(f'  parser-2gis -i {" ".join(urls)} -o streets_{city_code}.csv -f csv --writer.csv.remove-duplicates=yes')
