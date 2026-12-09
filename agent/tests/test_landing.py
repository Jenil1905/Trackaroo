"""Keep the public product page, its shipped assets and the service desk reachable."""

from html.parser import HTMLParser


from agent.tests.advisor_auth import authorized_client
from agent.api import app


class PageLinks(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = set()
        self.links = []
        self.assets = set()

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        if "id" in values:
            self.ids.add(values["id"])
        if tag == "a":
            self.links.append(values["href"])
        elif tag == "img":
            self.assets.add(values["src"])
        elif tag == "link":
            self.assets.add(values["href"])


def test_product_page_links_and_static_assets():
    with authorized_client(app) as client:
        page = client.get("/")
        assert page.status_code == 200 and page.headers["content-type"].startswith("text/html")
        assert client.get("/favicon.ico").headers["content-type"] == "image/svg+xml"
        links = PageLinks()
        links.feed(page.text)
        assert {"#features", "#workflow", "#preview", "/app"} <= set(links.links)
        for href in set(links.links):
            if href.startswith("#"):
                assert href[1:] in links.ids
            else:
                assert client.get(href).status_code == 200
        for url in links.assets:
            response = client.get(url)
            assert response.status_code == 200
            assert not response.headers["content-type"].startswith("text/html")
        assert client.get("/app").text != page.text
