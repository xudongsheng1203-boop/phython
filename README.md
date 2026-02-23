# phython

用于在**自己的电脑**上整理 CRS 相关境外金融账户交易，并按中国税务申报常用口径输出 FIFO 成本匹配结果。

## 1. 文档说明

- `CRS_境外金融账户交易申报说明（FIFO版）.md`：申报口径、数据字段、模板与注意事项。

## 2. 在你电脑本地建议的文件夹层级（可直接照抄）

先建立一个总目录（例如 `crs_tax_work`），结构如下：

```text
crs_tax_work/
├─ tools/                         # 放脚本
│  ├─ fifo_tax_report.py
│  └─ pdf_to_transactions.py
├─ data/
│  ├─ raw_pdfs/                   # 原始PDF（按券商分目录）
│  │  ├─ tiger/
│  │  ├─ zunjia/
│  │  └─ bbae/
│  ├─ draft_csv/                  # PDF转出的草稿CSV
│  ├─ checked_csv/                # 人工复核后的正式CSV
│  └─ output/                     # FIFO脚本输出结果
└─ docs/
   └─ CRS_境外金融账户交易申报说明（FIFO版）.md
```

### 一键创建目录命令（Mac/Linux）

```bash
mkdir -p crs_tax_work/{tools,data/raw_pdfs/{tiger,zunjia,bbae},data/draft_csv,data/checked_csv,data/output,docs}
```

### Windows PowerShell 创建目录

```powershell
mkdir crs_tax_work
mkdir crs_tax_work\tools
mkdir crs_tax_work\data\raw_pdfs\tiger
mkdir crs_tax_work\data\raw_pdfs\zunjia
mkdir crs_tax_work\data\raw_pdfs\bbae
mkdir crs_tax_work\data\draft_csv
mkdir crs_tax_work\data\checked_csv
mkdir crs_tax_work\data\output
mkdir crs_tax_work\docs
```

## 3. 典型使用场景（你当前这种）

对方提供的主要是 **PDF / 扫描件**（如尊嘉、老虎、BBAE 对账单），可按两步走：

1) 先用 `pdf_to_transactions.py` 把 PDF 预处理为 `transactions_draft.csv`（草稿，需人工复核）。
2) 再把复核后的 CSV 输入 `fifo_tax_report.py` 生成年度汇总与 FIFO 明细。

## 4. 本地工具

### 4.1 `pdf_to_transactions.py`（PDF/扫描件 -> CSV草稿）

```bash
python pdf_to_transactions.py \
  --input-dir ./data/raw_pdfs/tiger \
  --account TIGER_US \
  --default-currency USD \
  --default-fx 7.10 \
  --output ./data/draft_csv/tiger_draft.csv
```

- 支持优先读取文本型 PDF（`pdftotext`）。
- 如果是扫描 PDF，会自动尝试 OCR（`pdftoppm + tesseract`）。
- 输出包含 `source_file` 和 `raw_line`，方便人工核对。

> 建议按券商分别跑一次（例如 `TIGER_US`、`ZUNJIA_HK`、`BBAE_US`），最后合并 CSV 统一复核。

### 4.2 `fifo_tax_report.py`（复核CSV -> 申报底稿）

```bash
python fifo_tax_report.py --input ./data/checked_csv/transactions_checked.csv --out-dir ./data/output
```

输出：
- `data/output/annual_summary.csv`（年度汇总）
- `data/output/fifo_match_details.csv`（FIFO 匹配明细）

## 5. 运行环境

- Python 3.9+
- `fifo_tax_report.py` 无第三方依赖（仅标准库）
- 若需处理扫描 PDF，需本机安装：
  - `pdftotext`（推荐）
  - 或 `pdftoppm` + `tesseract`（OCR兜底）

## 6. 输入 CSV 格式（给 FIFO 脚本）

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

## 7. 快速测试

```bash
python fifo_tax_report.py --input examples/sample_transactions.csv --out-dir output
```

> 提示：本工具为申报辅助底稿生成，不构成正式税务意见。正式申报建议由税务专业人士复核。
