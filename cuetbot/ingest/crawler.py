from __future__ import annotations

import asyncio
import heapq
from dataclasses import dataclass
from typing import Callable
from dataclasses import dataclass
from typing import Iterable
from urllib.parse import urljoin, urlparse, urlunparse

import httpx
from bs4 import BeautifulSoup


@dataclass(frozen=True)
class FetchResult:
    url: str
    final_url: str
    status_code: int
    content_type: str
    content: bytes
    etag: str | None
    last_modified: str | None


def canonicalize_url(url: str) -> str:
    p = urlparse(url)
    scheme = p.scheme.lower() or "https"
    netloc = p.netloc.lower()
    path = p.path or "/"
    # Drop fragments; keep query (notices sometimes use it).
    return urlunparse((scheme, netloc, path, "", p.query, ""))


def extract_links(base_url: str, html: bytes) -> set[str]:
    soup = BeautifulSoup(html, "html.parser")
    links: set[str] = set()
    for a in soup.find_all("a", href=True):
        href = a.get("href") or ""
        if not href:
            continue
        abs_url = urljoin(base_url, href)
        links.add(canonicalize_url(abs_url))
    return links


def is_allowed(url: str, allowed_hosts: set[str]) -> bool:
    host = urlparse(url).netloc.lower()
    return host in allowed_hosts


async def fetch(client: httpx.AsyncClient, url: str, *, timeout_s: float = 20.0) -> FetchResult:
    r = await client.get(url, timeout=timeout_s, follow_redirects=True)
    ct = (r.headers.get("content-type") or "").split(";")[0].strip().lower()
    return FetchResult(
        url=url,
        final_url=str(r.url),
        status_code=r.status_code,
        content_type=ct,
        content=r.content,
        etag=r.headers.get("etag"),
        last_modified=r.headers.get("last-modified"),
    )


async def crawl_bfs(
    *,
    seed_urls: Iterable[str],
    allowed_hosts: set[str],
    max_pages: int,
    delay_s: float,
    user_agent: str,
    prioritizer: Callable[[str], int] | None = None,
) -> list[FetchResult]:
    """
    Priority crawl (best-first). If prioritizer is None, behaves like normal BFS-ish.
    Returns a list, but for large crawls prefer using crawl_iter() to stream results.
    """
    out: list[FetchResult] = []
    async for res in crawl_iter(
        seed_urls=seed_urls,
        allowed_hosts=allowed_hosts,
        max_pages=max_pages,
        delay_s=delay_s,
        user_agent=user_agent,
        prioritizer=prioritizer,
    ):
        out.append(res)
    return out


async def crawl_iter(
    *,
    seed_urls: Iterable[str],
    allowed_hosts: set[str],
    max_pages: int,
    delay_s: float,
    user_agent: str,
    prioritizer: Callable[[str], int] | None = None,
):
    seen: set[str] = set()
    counter = 0
    heap: list[tuple[int, int, str]] = []

    def score(url: str) -> int:
        if prioritizer is None:
            return 0
        return int(prioritizer(url))

    for u in seed_urls:
        cu = canonicalize_url(u)
        if is_allowed(cu, allowed_hosts):
            counter += 1
            heapq.heappush(heap, (-score(cu), counter, cu))

    async with httpx.AsyncClient(headers={"User-Agent": user_agent}) as client:
        while heap and len(seen) < max_pages:
            _neg_score, _c, url = heapq.heappop(heap)
            if url in seen:
                continue
            seen.add(url)

            try:
                res = await fetch(client, url)
            except Exception:
                continue

            if res.status_code >= 400:
                continue

            yield res

            if res.content_type in ("text/html", "application/xhtml+xml"):
                for link in extract_links(res.final_url, res.content):
                    if link not in seen and is_allowed(link, allowed_hosts):
                        counter += 1
                        heapq.heappush(heap, (-score(link), counter, link))

            if delay_s > 0:
                await asyncio.sleep(delay_s)


IMPORTANT_KEYWORDS = [
    "notice",
    "notices",
    "news",
    "announcement",
    "circular",
    "tender",
    "admission",
    "exam",
    "result",
    "department",
    "departments",
    "dept",
    "faculty",
    "staff",
    "teacher",
    "office",
    "academic",
]


def default_prioritizer(url: str) -> int:
    """
    Higher score => crawled earlier.
    Pure heuristic: based on URL path/query keywords.
    """
    u = url.lower()
    s = 0
    for kw in IMPORTANT_KEYWORDS:
        if kw in u:
            s += 10
    # PDF notices are often important; slightly boost file-like URLs
    if u.endswith(".pdf"):
        s += 15
    # Prefer shorter paths (often index pages) a bit
    path_len = len(urlparse(u).path.strip("/").split("/"))
    s += max(0, 5 - path_len)
    return s

