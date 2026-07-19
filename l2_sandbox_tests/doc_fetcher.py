import requests
from bs4 import BeautifulSoup

class DocFetcher:
    def fetch(self, doc_urls):

        text_chunks = []
        headers = {"User-Agent": "Mozilla/5.0"}

        for url in doc_urls:
            try:
                html = requests.get(url, headers=headers, timeout=20).text
                text = BeautifulSoup(html, "html.parser").get_text(" ", strip=True)
                text_chunks.append(f"### {url}\n{text}")

                print(f"Fetched {url} -> {len(text)} chars")

            except Exception as e:
                print(f"Fetch FAILED {url}: {e}")

        return "\n\n".join(text_chunks)

