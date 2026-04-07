"""
Debug script: показывает все ссылки на странице поиска 2GIS.
Запуск: python3 debug_links.py
"""
from parser_2gis.chrome.options import ChromeOptions
from parser_2gis.chrome.remote import ChromeRemote
from parser_2gis.parser.utils import blocked_requests

URL = 'https://2gis.kz/almaty/search/%D1%83%D0%BB%D0%B8%D1%86%D0%B0%20%D0%9A%D0%B0%D1%80%D0%B0%D1%81%D0%B0%D0%B9%20%D0%B1%D0%B0%D1%82%D1%8B%D1%80%D0%B0/filters/sort=name'

chrome_options = ChromeOptions(headless=True, disable_images=True)
remote = ChromeRemote(chrome_options=chrome_options, response_patterns=[])
remote.start()
remote.add_blocked_requests(blocked_requests(extended=True))

print(f'Открываю: {URL}')
remote.navigate(URL, referer='https://google.com', timeout=60)
remote.wait(3)

dom = remote.get_document()
links = dom.search(lambda n: n.local_name == 'a' and 'href' in n.attributes)

print(f'\nНайдено ссылок: {len(links)}')
print('\n--- Все href-ы ---')
for link in links:
    href = link.attributes['href']
    if any(x in href for x in ['/geo/', '/firm/', '/search/', 'stat=']):
        print(href)

remote.stop()
