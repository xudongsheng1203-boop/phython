#!/usr/bin/env python3
"""将券商PDF（含扫描件）预处理为交易CSV草稿。

适配场景：尊嘉 / 老虎 / BBAE 等对账单，常见为PDF或扫描版PDF。
输出为 `transactions_draft.csv`，用于人工复核后再喂给 `fifo_tax_report.py`。

依赖系统命令（无需pip）：
- pdftotext（优先）
- pdftoppm + tesseract（扫描件OCR兜底）
"""

from __future__ import annotations

import argparse
import csv
import re
import shutil
import subprocess
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Iterable, List

HEADER = [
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
    "source_file",
    "raw_line",
]

DATE_RE = re.compile(r"(20\d{2}[-/.]\d{1,2}[-/.]\d{1,2})")
SYMBOL_RE = re.compile(r"\b[A-Z]{1,6}\b")
NUMBER_RE = re.compile(r"-?\d+(?:,\d{3})*(?:\.\d+)?")

BUY_WORDS = {"BUY", "买入"}
SELL_WORDS = {"SELL", "卖出"}
DIV_WORDS = {"DIVIDEND", "股息", "分红"}
INT_WORDS = {"INTEREST", "利息"}


def run(cmd: List[str]) -> str:
    p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if p.returncode != 0:
        raise RuntimeError(f"命令失败: {' '.join(cmd)}\n{p.stderr.strip()}")
    return p.stdout


def normalize_date(text: str) -> str:
    text = text.replace("/", "-").replace(".", "-")
    dt = datetime.strptime(text, "%Y-%m-%d")
    return dt.strftime("%Y-%m-%d")


def extract_text_from_pdf(pdf: Path) -> str:
    if shutil.which("pdftotext"):
        with tempfile.NamedTemporaryFile(suffix=".txt", delete=False) as f:
            txt = Path(f.name)
        try:
            run(["pdftotext", "-layout", str(pdf), str(txt)])
            content = txt.read_text(encoding="utf-8", errors="ignore")
            if content.strip():
                return content
        finally:
            txt.unlink(missing_ok=True)

    if not (shutil.which("pdftoppm") and shutil.which("tesseract")):
        raise RuntimeError("缺少 pdftotext，且未安装 pdftoppm+tesseract，无法处理扫描PDF")

    with tempfile.TemporaryDirectory() as td:
        base = Path(td) / "page"
        run(["pdftoppm", "-r", "300", "-png", str(pdf), str(base)])
        lines: List[str] = []
        for img in sorted(Path(td).glob("page-*.png")):
            out = run(["tesseract", str(img), "stdout", "-l", "chi_sim+eng"]).strip()
            if out:
                lines.append(out)
        return "\n".join(lines)


def guess_type(line_upper: str) -> str:
    if any(w in line_upper for w in BUY_WORDS):
        return "BUY"
    if any(w in line_upper for w in SELL_WORDS):
        return "SELL"
    if any(w in line_upper for w in DIV_WORDS):
        return "DIVIDEND"
    if any(w in line_upper for w in INT_WORDS):
        return "INTEREST"
    return ""


def first_symbol(tokens: Iterable[str]) -> str:
    for t in tokens:
        if t in {"BUY", "SELL", "DIVIDEND", "INTEREST", "USD", "HKD", "CNY"}:
            continue
        if 1 <= len(t) <= 6 and t.isalpha() and t.isupper():
            return t
    return ""


def parse_lines(text: str, account: str, source_file: str, default_currency: str, default_fx: float) -> List[dict]:
    rows: List[dict] = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        d = DATE_RE.search(line)
        if not d:
            continue
        date = normalize_date(d.group(1))
        line_upper = line.upper()
        tp = guess_type(line_upper)
        if not tp:
            continue

        currency = "USD" if "USD" in line_upper else ("HKD" if "HKD" in line_upper else default_currency)
        nums = [n.replace(",", "") for n in NUMBER_RE.findall(line)]
        words = re.findall(r"\b[A-Z]{1,6}\b", line_upper)
        symbol = first_symbol(words)

        quantity, unit_price, fee, tax, gross, withheld = "", "", "", "", "", ""
        if tp in {"BUY", "SELL"}:
            if len(nums) >= 2:
                quantity, unit_price = nums[-2], nums[-1]
            if len(nums) >= 3:
                fee = nums[-3]
            if len(nums) >= 4:
                tax = nums[-4]
        else:
            if nums:
                gross = nums[-1]
            if len(nums) >= 2:
                withheld = nums[-2]

        rows.append(
            {
                "date": date,
                "account": account,
                "symbol": symbol,
                "currency": currency,
                "type": tp,
                "quantity": quantity,
                "unit_price": unit_price,
                "fee": fee,
                "tax": tax,
                "gross_amount": gross,
                "withheld_tax": withheld,
                "fx_to_cny": f"{default_fx}",
                "source_file": source_file,
                "raw_line": line,
            }
        )
    return rows


def main() -> int:
    parser = argparse.ArgumentParser(description="PDF/扫描件转交易CSV草稿")
    parser.add_argument("--input-dir", required=True, help="PDF目录")
    parser.add_argument("--account", required=True, help="账户名称（示例: TIGER_US）")
    parser.add_argument("--default-currency", default="USD", help="默认币种")
    parser.add_argument("--default-fx", type=float, default=7.0, help="默认汇率")
    parser.add_argument("--output", default="transactions_draft.csv", help="输出CSV")
    args = parser.parse_args()

    pdfs = sorted(Path(args.input_dir).glob("*.pdf"))
    if not pdfs:
        raise SystemExit("未找到PDF文件")

    all_rows: List[dict] = []
    for pdf in pdfs:
        text = extract_text_from_pdf(pdf)
        all_rows.extend(
            parse_lines(
                text=text,
                account=args.account,
                source_file=pdf.name,
                default_currency=args.default_currency.upper(),
                default_fx=args.default_fx,
            )
        )

    with Path(args.output).open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=HEADER)
        w.writeheader()
        w.writerows(all_rows)

    print(f"已生成草稿: {args.output}（共{len(all_rows)}行，需人工复核）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
