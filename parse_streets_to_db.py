"""
Параллельный парсинг улиц 2GIS с сохранением координат в PostgreSQL.

Использование:
    python parse_streets_to_db.py
    python parse_streets_to_db.py --headless            # без окна браузера
    python parse_streets_to_db.py --headless --workers 10
    python parse_streets_to_db.py --headless --limit 1  # тест на первых URL-ах
"""
from __future__ import annotations

import argparse
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed

import psycopg2

from parser_2gis.chrome.options import ChromeOptions
from parser_2gis.logger import setup_cli_logger
from parser_2gis.logger.options import LogOptions
from parser_2gis.parser.factory import get_parser
from parser_2gis.parser.options import ParserOptions
from parser_2gis.writer.options import WriterOptions
from parser_2gis.writer.writers.pg_writer import PGWriter

DB = dict(
    host='10.100.200.150',
    port=5439,
    dbname='sitcenter_postgis_datalake',
    user='la_noche_estrellada',
    password='Cfq,thNb13@',
)

URLS_FILE = 'streets_almaty_from_db.txt'

# Global counters
_lock = threading.Lock()
_total_updated = 0
_total_not_found = 0
_total_done = 0


def process_url(url: str, chrome_options: ChromeOptions,
                parser_options: ParserOptions,
                writer_options: WriterOptions,
                total: int) -> tuple[int, int]:
    """Parse one URL and write results to DB. Each call uses its own Chrome + DB connection."""
    global _total_done

    writer = PGWriter('', writer_options, DB)
    writer.__enter__()
    try:
        with get_parser(url, chrome_options, parser_options) as parser:
            parser.parse(writer)
    except Exception as e:
        writer.__exit__(type(e), e, None)
        raise
    else:
        writer.__exit__(None, None, None)

    with _lock:
        _total_done += 1
        done = _total_done
    print(f'[{done}/{total}] готово: {url[:80]}... '
          f'(обновлено: {writer._updated}, не найдено: {writer._not_found})')

    return writer._updated, writer._not_found


def main():
    global _total_updated, _total_not_found

    arg_parser = argparse.ArgumentParser(description='Парсинг улиц 2GIS → PostgreSQL')
    arg_parser.add_argument('--headless', action='store_true', help='Chrome без окна')
    arg_parser.add_argument('--workers', type=int, default=5, help='Кол-во параллельных воркеров (по умолч. 5)')
    arg_parser.add_argument('--limit', type=int, default=10, help='Макс. записей на URL (по умолч. 10)')
    arg_parser.add_argument('--urls-file', default=URLS_FILE, help='Файл с URL-ами')
    args = arg_parser.parse_args()

    setup_cli_logger(LogOptions())

    with open(args.urls_file, encoding='utf-8') as f:
        urls = [line.strip() for line in f if line.strip()]

    print(f'Загружено {len(urls)} URL-ов, воркеров: {args.workers}')

    # Test DB connection before starting
    try:
        conn = psycopg2.connect(**DB)
        conn.close()
        print('Соединение с БД: OK')
    except Exception as e:
        print(f'Ошибка подключения к БД: {e}')
        return

    chrome_options = ChromeOptions(
        headless=args.headless,
        disable_images=True,
    )
    parser_options = ParserOptions(
        max_records=args.limit,
        skip_404_response=True,
    )
    writer_options = WriterOptions(verbose=False)  # quiet in parallel mode

    total = len(urls)

    with ThreadPoolExecutor(max_workers=args.workers) as executor:
        futures = {
            executor.submit(process_url, url, chrome_options,
                            parser_options, writer_options, total): url
            for url in urls
        }

        try:
            for future in as_completed(futures):
                url = futures[future]
                try:
                    updated, not_found = future.result()
                    with _lock:
                        _total_updated += updated
                        _total_not_found += not_found
                except KeyboardInterrupt:
                    raise
                except Exception as e:
                    print(f'  Ошибка [{url[:60]}]: {e}')
        except KeyboardInterrupt:
            print('\nПрервано пользователем.')
            executor.shutdown(wait=False, cancel_futures=True)

    print(f'\nГотово. Всего обновлено: {_total_updated}, не найдено: {_total_not_found}')


if __name__ == '__main__':
    main()
