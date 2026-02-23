# phython

用于在**自己的电脑**上整理 CRS 相关境外金融账户交易，并按中国税务申报常用口径输出 FIFO 成本匹配结果。

## 1. 文档说明

- `CRS_境外金融账户交易申报说明（FIFO版）.md`：申报口径、数据字段、模板与注意事项。

## 2. 典型使用场景（你当前这种）

对方提供的主要是 **PDF / 扫描件**（如尊嘉、老虎、BBAE 对账单），可按两步走：

1) 先用 `pdf_to_transactions.py` 把 PDF 预处理为 `transactions_draft.csv`（草稿，需人工复核）。
2) 再把复核后的 CSV 输入 `fifo_tax_report.py` 生成年度汇总与 FIFO 明细。

## 3. 本地工具

### 3.1 `pdf_to_transactions.py`（PDF/扫描件 -> CSV草稿）

```bash
python pdf_to_transactions.py \
  --input-dir ./pdfs_tiger \
  --account TIGER_US \
  --default-currency USD \
  --default-fx 7.10 \
  --output transactions_draft.csv
```

- 支持优先读取文本型 PDF（`pdftotext`）。
- 如果是扫描 PDF，会自动尝试 OCR（`pdftoppm + tesseract`）。
- 输出包含 `source_file` 和 `raw_line`，方便人工核对。

> 建议按券商分别跑一次（例如 `TIGER_US`、`ZUNJIA_HK`、`BBAE_US`），最后合并 CSV 统一复核。

### 3.2 `fifo_tax_report.py`（复核CSV -> 申报底稿）

```bash
python fifo_tax_report.py --input transactions_checked.csv --out-dir output
```

输出：
- `output/annual_summary.csv`（年度汇总）
- `output/fifo_match_details.csv`（FIFO 匹配明细）

## 4. 运行环境

- Python 3.9+
- `fifo_tax_report.py` 无第三方依赖（仅标准库）
- 若需处理扫描 PDF，需本机安装：
  - `pdftotext`（推荐）
  - 或 `pdftoppm` + `tesseract`（OCR兜底）

## 5. 输入 CSV 格式（给 FIFO 脚本）

字段名固定：

- `date`：交易日期，`YYYY-MM-DD`
- `account`：账户名
- `symbol`：证券代码
- `currency`：币种（如 USD）
- `type`：`BUY` / `SELL` / `DIVIDEND` / `INTEREST`
- `quantity`：买卖数量（BUY/SELL 必填）
- `unit_price`：买卖单价（BUY/SELL 必填）
- `fee`：手续费（可空）
- `tax`：交易税费（可空）
- `gross_amount`：股息或利息税前金额（DIVIDEND/INTEREST 必填）
- `withheld_tax`：预提税（可空）
- `fx_to_cny`：汇率（1 单位原币对应人民币）

## 6. 快速测试

```bash
python fifo_tax_report.py --input examples/sample_transactions.csv --out-dir output
```

> 提示：本工具为申报辅助底稿生成，不构成正式税务意见。正式申报建议由税务专业人士复核。
