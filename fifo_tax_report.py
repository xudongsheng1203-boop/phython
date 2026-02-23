#!/usr/bin/env python3
"""CRS境外账户FIFO申报辅助脚本（本地可直接运行）

输入：一份交易CSV
输出：年度汇总CSV + 明细匹配CSV

CSV字段（表头固定）：
- date: 交易日期，格式 YYYY-MM-DD
- account: 账户名
- symbol: 证券代码或现金项（如 CASH）
- currency: 币种（如 USD/HKD）
- type: BUY/SELL/DIVIDEND/INTEREST
- quantity: 数量（BUY/SELL必填）
- unit_price: 单价（BUY/SELL必填）
- fee: 手续费（可空，默认0）
- tax: 交易税费（可空，默认0）
- gross_amount: 现金分红/利息税前金额（DIVIDEND/INTEREST必填）
- withheld_tax: 预提税（DIVIDEND/INTEREST可空，默认0）
- fx_to_cny: 当日汇率（1单位原币=多少人民币）
"""

from __future__ import annotations

import argparse
import csv
from collections import defaultdict, deque
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Tuple


@dataclass
class Lot:
    quantity: float
    unit_cost_cny: float


def fnum(value: str, default: float = 0.0) -> float:
    value = (value or "").strip()
    return float(value) if value else default


def parse_date(text: str) -> datetime:
    return datetime.strptime(text.strip(), "%Y-%m-%d")


def load_rows(path: Path) -> List[dict]:
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    required = {
        "date",
        "account",
        "symbol",
        "currency",
        "type",
        "quantity",
        "unit_price",
        "fee",
        "tax",
        "gross_amount",
        "withheld_tax",
        "fx_to_cny",
    }
    missing = required - set(rows[0].keys() if rows else [])
    if missing:
        raise ValueError(f"CSV缺少字段: {sorted(missing)}")
    rows.sort(key=lambda r: parse_date(r["date"]))
    return rows


def process(rows: List[dict]) -> Tuple[List[dict], List[dict]]:
    holdings: Dict[Tuple[str, str, str], deque[Lot]] = defaultdict(deque)
    yearly = defaultdict(lambda: defaultdict(float))
    matches: List[dict] = []

    for r in rows:
        d = parse_date(r["date"])
        year = d.year
        account = r["account"].strip()
        symbol = r["symbol"].strip()
        currency = r["currency"].strip().upper()
        rtype = r["type"].strip().upper()
        qty = fnum(r["quantity"])
        unit_price = fnum(r["unit_price"])
        fee = fnum(r["fee"])
        tax = fnum(r["tax"])
        gross = fnum(r["gross_amount"])
        withheld = fnum(r["withheld_tax"])
        fx = fnum(r["fx_to_cny"], default=1.0)

        key = (account, symbol, currency)
        yk = (year, account, currency)

        if rtype == "BUY":
            if qty <= 0:
                raise ValueError(f"BUY数量必须>0: {r}")
            total_cost_cny = (qty * unit_price + fee + tax) * fx
            unit_cost_cny = total_cost_cny / qty
            holdings[key].append(Lot(quantity=qty, unit_cost_cny=unit_cost_cny))
            yearly[yk]["buy_amount_cny"] += total_cost_cny
            yearly[yk]["buy_qty"] += qty

        elif rtype == "SELL":
            if qty <= 0:
                raise ValueError(f"SELL数量必须>0: {r}")
            sell_net_cny = (qty * unit_price - fee - tax) * fx
            remaining = qty
            matched_cost_cny = 0.0

            while remaining > 1e-12:
                if not holdings[key]:
                    raise ValueError(f"卖出超持仓，无法FIFO匹配: {r}")
                lot = holdings[key][0]
                take = min(remaining, lot.quantity)
                piece_cost = take * lot.unit_cost_cny
                matched_cost_cny += piece_cost

                matches.append(
                    {
                        "sell_date": r["date"],
                        "account": account,
                        "symbol": symbol,
                        "currency": currency,
                        "matched_quantity": f"{take:.8f}",
                        "matched_unit_cost_cny": f"{lot.unit_cost_cny:.8f}",
                        "matched_cost_cny": f"{piece_cost:.2f}",
                    }
                )

                lot.quantity -= take
                remaining -= take
                if lot.quantity <= 1e-12:
                    holdings[key].popleft()

            gain = sell_net_cny - matched_cost_cny
            yearly[yk]["sell_net_amount_cny"] += sell_net_cny
            yearly[yk]["sell_qty"] += qty
            yearly[yk]["fifo_cost_cny"] += matched_cost_cny
            yearly[yk]["property_transfer_income_cny"] += gain

        elif rtype == "DIVIDEND":
            dividend_cny = gross * fx
            withheld_cny = withheld * fx
            yearly[yk]["dividend_gross_cny"] += dividend_cny
            yearly[yk]["dividend_withheld_tax_cny"] += withheld_cny
            yearly[yk]["dividend_net_cny"] += (gross - withheld) * fx

        elif rtype == "INTEREST":
            interest_cny = gross * fx
            withheld_cny = withheld * fx
            yearly[yk]["interest_gross_cny"] += interest_cny
            yearly[yk]["interest_withheld_tax_cny"] += withheld_cny
            yearly[yk]["interest_net_cny"] += (gross - withheld) * fx

        else:
            raise ValueError(f"不支持的type: {rtype}")

    summary_rows = []
    for (year, account, currency), m in sorted(yearly.items()):
        summary_rows.append(
            {
                "year": year,
                "account": account,
                "currency": currency,
                "buy_qty": f"{m['buy_qty']:.8f}",
                "buy_amount_cny": f"{m['buy_amount_cny']:.2f}",
                "sell_qty": f"{m['sell_qty']:.8f}",
                "sell_net_amount_cny": f"{m['sell_net_amount_cny']:.2f}",
                "fifo_cost_cny": f"{m['fifo_cost_cny']:.2f}",
                "property_transfer_income_cny": f"{m['property_transfer_income_cny']:.2f}",
                "dividend_gross_cny": f"{m['dividend_gross_cny']:.2f}",
                "dividend_withheld_tax_cny": f"{m['dividend_withheld_tax_cny']:.2f}",
                "interest_gross_cny": f"{m['interest_gross_cny']:.2f}",
                "interest_withheld_tax_cny": f"{m['interest_withheld_tax_cny']:.2f}",
            }
        )

    return summary_rows, matches


def write_csv(path: Path, rows: List[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


def main() -> int:
    parser = argparse.ArgumentParser(description="CRS境外账户FIFO申报辅助工具")
    parser.add_argument("--input", required=True, help="输入交易CSV路径")
    parser.add_argument("--out-dir", default="output", help="输出目录")
    args = parser.parse_args()

    in_path = Path(args.input)
    out_dir = Path(args.out_dir)

    rows = load_rows(in_path)
    summary, matches = process(rows)

    write_csv(out_dir / "annual_summary.csv", summary)
    write_csv(out_dir / "fifo_match_details.csv", matches)

    print(f"已生成: {out_dir / 'annual_summary.csv'}")
    print(f"已生成: {out_dir / 'fifo_match_details.csv'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
