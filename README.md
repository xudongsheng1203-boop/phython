# phython

该项目提供了一个简单的 Python 爬虫，用于从东方财富数据中心抓取上市公司的公开数据，并支持导出为 CSV 文件。

## 快速开始

1. **克隆仓库并进入目录**

   ```bash
   git clone <repo-url>
   cd phython
   ```

2. **运行爬虫脚本**

   ```bash
   python -m crawler.listed_company_crawler --max-pages 2 --output data/listed_companies.csv
   ```

   上述命令将抓取前两页的上市公司信息，并将结果保存到 `data/listed_companies.csv` 文件。

## 可用参数

| 参数 | 说明 |
| --- | --- |
| `--page-size` | 每页抓取的记录数量，默认 100 |
| `--max-pages` | 最多抓取的页数，默认抓取全部数据 |
| `--output` | 指定 CSV 输出文件路径，留空则将结果打印到终端 |
| `--pause` | 每次请求之间的休眠时间（秒），默认 0.5 |
| `--timeout` | HTTP 请求超时时间（秒），默认 10 |

## 常见问题

- **网络访问受限或返回 403 错误**：请确保运行环境可以访问东方财富数据中心，必要时配置代理并通过 `urllib.request.build_opener` 传入自定义 opener。
- **CSV 编码问题**：默认使用 `utf-8-sig` 编码，确保在 Excel 等软件中打开时不会出现中文乱码。

## 许可证

MIT
