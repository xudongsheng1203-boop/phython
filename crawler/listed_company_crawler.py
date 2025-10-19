"""Tools for crawling public data about listed companies.

This module provides a thin wrapper around the Eastmoney Data Center
API (https://datacenter-web.eastmoney.com/) which exposes information
about companies listed on Chinese exchanges.  The crawler fetches data in
pages and can export the results to CSV for later analysis.

Example::

    from crawler.listed_company_crawler import ListedCompanyCrawler

    crawler = ListedCompanyCrawler()
    for company in crawler.iter_companies(max_pages=1):
        print(company.code, company.name)

The code only relies on the Python standard library so it can run in
restricted environments without additional dependencies.  Network
restrictions may block the Eastmoney endpoints; in such cases the module
will raise a :class:`RuntimeError` with diagnostic information.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Iterable, Iterator, List, Optional


@dataclass
class ListedCompany:
    """Container for the subset of listed company fields exposed by the API."""

    code: str
    name: str
    organisation: str
    board: str
    sector_code: str
    listing_date: str

    def to_dict(self) -> dict:
        """Return a plain dictionary representation useful for serialisation."""

        return asdict(self)


class ListedCompanyCrawler:
    """Crawler for the Eastmoney listed company dataset.

    Parameters
    ----------
    timeout:
        Timeout (in seconds) applied to HTTP requests.
    pause:
        Delay (in seconds) inserted between page requests to avoid overloading
        the upstream service.
    opener:
        Optional custom :class:`urllib.request.OpenerDirector` used for HTTP
        requests.  This makes it easy to inject proxy handling if required.
    """

    API_URL = "https://datacenter-web.eastmoney.com/api/data/v1/get"

    DEFAULT_HEADERS = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        ),
        "Accept": "application/json, text/javascript, */*; q=0.01",
        "Referer": "https://data.eastmoney.com/",
    }

    def __init__(
        self,
        *,
        timeout: float = 10.0,
        pause: float = 0.5,
        opener: Optional[urllib.request.OpenerDirector] = None,
    ) -> None:
        self.timeout = timeout
        self.pause = pause
        self.opener = opener or urllib.request.build_opener()

    # ------------------------------------------------------------------
    # Low-level HTTP helpers
    def _build_request(self, page_number: int, page_size: int) -> urllib.request.Request:
        params = {
            "reportName": "RPT_LISTED_COMPANY",
            "columns": (
                "SECURITY_CODE,SECURITY_NAME_ABBR,LISTING_DATE,ORG_NAME,"
                "LIST_BOARD,S_SECTOR_CODE"
            ),
            "pageNumber": page_number,
            "pageSize": page_size,
            "sortColumns": "SECURITY_CODE",
            "sortTypes": "1",
            "source": "WEB",
            "client": "WEB",
        }
        encoded_params = urllib.parse.urlencode(params)
        url = f"{self.API_URL}?{encoded_params}"
        return urllib.request.Request(url, headers=self.DEFAULT_HEADERS)

    def _open(self, request: urllib.request.Request) -> str:
        try:
            with self.opener.open(request, timeout=self.timeout) as response:
                payload = response.read()
        except urllib.error.URLError as exc:  # pragma: no cover - network errors
            raise RuntimeError(
                "无法连接到东方财富数据中心，请检查网络或代理设置。"
            ) from exc

        try:
            return payload.decode("utf-8")
        except UnicodeDecodeError as exc:  # pragma: no cover - unlikely
            raise RuntimeError("无法解析返回的数据编码。") from exc

    # ------------------------------------------------------------------
    # Public API
    def fetch_page(self, page_number: int, page_size: int = 50) -> List[ListedCompany]:
        """Fetch a single page of company data.

        Returns a list of :class:`ListedCompany` instances.  If the API
        responds with an unexpected payload a :class:`RuntimeError` is raised.
        """

        if page_number < 1:
            raise ValueError("page_number 必须大于等于 1")
        if page_size < 1:
            raise ValueError("page_size 必须大于等于 1")

        request = self._build_request(page_number, page_size)
        raw_text = self._open(request)

        try:
            payload = json.loads(raw_text)
        except json.JSONDecodeError as exc:
            raise RuntimeError("返回内容不是有效的 JSON 格式。") from exc

        result = payload.get("result") or {}
        data_rows = result.get("data", [])
        companies: List[ListedCompany] = []

        for row in data_rows:
            companies.append(
                ListedCompany(
                    code=str(row.get("SECURITY_CODE", "")).strip(),
                    name=str(row.get("SECURITY_NAME_ABBR", "")).strip(),
                    organisation=str(row.get("ORG_NAME", "")).strip(),
                    board=str(row.get("LIST_BOARD", "")).strip(),
                    sector_code=str(row.get("S_SECTOR_CODE", "")).strip(),
                    listing_date=str(row.get("LISTING_DATE", "")).strip(),
                )
            )

        return companies

    def iter_companies(
        self,
        *,
        page_size: int = 50,
        max_pages: Optional[int] = None,
    ) -> Iterator[ListedCompany]:
        """Iterate through all companies exposed by the API.

        Parameters
        ----------
        page_size:
            Number of records fetched per request.
        max_pages:
            Optional safety limit on the number of pages to retrieve.
        """

        page_number = 1
        fetched_pages = 0
        while True:
            if max_pages is not None and fetched_pages >= max_pages:
                break

            companies = self.fetch_page(page_number, page_size=page_size)
            if not companies:
                break

            for company in companies:
                yield company

            fetched_pages += 1
            page_number += 1

            if self.pause:
                time.sleep(self.pause)

    def export_to_csv(
        self,
        companies: Iterable[ListedCompany],
        destination: Path | str,
        *,
        encoding: str = "utf-8-sig",
    ) -> None:
        """Serialise company data to a CSV file.

        Parameters
        ----------
        companies:
            Iterable of :class:`ListedCompany` entries to serialise.
        destination:
            Output file path.  Parent directories are created automatically.
        encoding:
            Encoding used for the CSV file.  ``"utf-8-sig"`` is the default so
            that the output opens correctly in spreadsheet applications.
        """

        path = Path(destination)
        if not path.parent.exists():
            path.parent.mkdir(parents=True, exist_ok=True)

        fieldnames = [
            "code",
            "name",
            "organisation",
            "board",
            "sector_code",
            "listing_date",
        ]

        with path.open("w", newline="", encoding=encoding) as handle:
            writer = csv.DictWriter(handle, fieldnames=fieldnames)
            writer.writeheader()
            for company in companies:
                writer.writerow(company.to_dict())


# ----------------------------------------------------------------------
# Command line interface

def _parse_arguments(argv: Optional[List[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="抓取上市公司公开信息，并可选择导出为 CSV 文件。"
    )
    parser.add_argument(
        "--page-size",
        type=int,
        default=100,
        help="每页抓取的记录数量 (默认: 100)",
    )
    parser.add_argument(
        "--max-pages",
        type=int,
        default=None,
        help="最多抓取的页数，留空则持续抓取直到无更多数据。",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="将结果保存到指定的 CSV 文件 (可选)。",
    )
    parser.add_argument(
        "--pause",
        type=float,
        default=0.5,
        help="每页抓取之间的休眠时间 (秒)。",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=10.0,
        help="HTTP 请求超时时间 (秒)。",
    )

    return parser.parse_args(argv)


def main(argv: Optional[List[str]] = None) -> None:
    args = _parse_arguments(argv)

    crawler = ListedCompanyCrawler(timeout=args.timeout, pause=args.pause)

    try:
        companies = list(
            crawler.iter_companies(page_size=args.page_size, max_pages=args.max_pages)
        )
    except RuntimeError as exc:
        print(f"抓取失败：{exc}", file=sys.stderr)
        raise SystemExit(1) from exc

    if args.output:
        crawler.export_to_csv(companies, args.output)
        print(f"已将 {len(companies)} 条记录保存到 {args.output}。")
    else:
        for company in companies:
            print(json.dumps(company.to_dict(), ensure_ascii=False))
        print(f"共抓取 {len(companies)} 条记录。")


if __name__ == "__main__":  # pragma: no cover - manual execution entrypoint
    main()
