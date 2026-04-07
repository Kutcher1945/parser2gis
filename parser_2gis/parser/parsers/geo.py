from __future__ import annotations

import re
from typing import TYPE_CHECKING

from ...chrome.dom import DOMNode
from .main import MainParser

if TYPE_CHECKING:
    pass


class GeoParser(MainParser):
    """Parser for geo-objects (streets, roads, crossroads) provided by 2GIS.

    URL pattern for such cases:
        https://2gis.<domain>/<city_id>/search/<query>/geo/<geo_id>/<coords>
    """

    @staticmethod
    def url_pattern():
        """URL pattern for the parser."""
        return r'https?://2gis\.[^/]+/[^/]+/search/.*/geo/\d+/.*'

    def _get_links(self) -> list[DOMNode]:
        """Extracts geo DOM node links from current DOM snapshot."""
        def valid_link(node: DOMNode) -> bool:
            if node.local_name == 'a' and 'href' in node.attributes:
                return bool(re.match(
                    r'.*/geo/\d+[/?].*stat=[a-zA-Z0-9%+/=_-]+',
                    node.attributes['href']
                ))
            return False

        dom_tree = self._chrome_remote.get_document()
        return dom_tree.search(valid_link)
