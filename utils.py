from datetime import date, datetime
from dateutil import parser
from openpyxl.utils.datetime import from_excel

EMPTY_VALUES = {"", "-", "--", "—", "不详", "暂无", "无", "nan", "none", "null", "未定"}
PROJECT_STATUSES = ["未开始", "进行中", "待客户补资料", "待内部处理", "待付款", "已完成", "已续费", "暂停", "终止"]
FOLLOWUP_TYPES = ["首次沟通", "月度沟通", "季度沟通", "年度沟通", "续费沟通", "收款沟通", "税务风险沟通", "客户补资料", "内部处理", "其他"]
FOLLOWUP_STATUSES = ["待处理", "处理中", "待客户反馈", "待内部确认", "已完成", "暂停"]
RISK_TYPES = ["往来挂账", "私户收款", "个税风险", "暂估成本", "发票风险", "税务核查", "收入确认", "成本费用真实性", "股东借款", "关联交易", "社保风险", "合同风险", "其他"]
RISK_LEVELS = ["低", "中", "高", "重大"]
DELIVERABLE_TYPES = ["合规管理报表", "利润测算表", "税负测算表", "往来账核对表", "风险提示函", "专项报告", "会议纪要", "合同", "其他"]


def is_empty(value):
    return value is None or str(value).strip().lower() in EMPTY_VALUES


def clean_text(value):
    if is_empty(value):
        return None
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def parse_float(value):
    if is_empty(value):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip().replace(",", "").replace("¥", "").replace("￥", "")
    if text.endswith("%"):
        try:
            return float(text[:-1]) / 100
        except ValueError:
            return None
    try:
        return float(text)
    except ValueError:
        return None


def parse_int(value):
    parsed = parse_float(value)
    return int(parsed) if parsed is not None else None


def parse_date(value):
    if is_empty(value):
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, (int, float)):
        if value < 1000 or (isinstance(value, float) and not value.is_integer()):
            return None
        try:
            return from_excel(value).date()
        except (ValueError, TypeError, OverflowError):
            return None
    text = str(value).strip()
    if text.count(".") == 1:
        left, right = text.split(".")
        if len(left) <= 2 and len(right) <= 2:
            return None
    try:
        return parser.parse(text, fuzzy=False).date()
    except (ValueError, TypeError, OverflowError):
        return None


def format_date(value):
    return value.strftime("%Y-%m-%d") if value else "-"


def format_amount(value):
    if value is None:
        return "-"
    return f"{value:,.2f}"


def is_yes(value):
    return clean_text(value) in {"是", "已付款", "已收", "已续费", "Y", "y", "yes", "Yes", "YES", "1"}


def is_unpaid_project(project):
    return (not is_yes(project.payment_status)) or not project.annual_payment_amount or project.annual_payment_amount <= 0


def days_until(end_date, today=None):
    if not end_date:
        return None
    today = today or date.today()
    return (end_date - today).days


def is_expiring_project(project, today=None):
    days = days_until(project.contract_end_date, today)
    return days is not None and days <= 60 and not is_yes(project.is_renewed)


def is_overdue_renewal(project, today=None):
    days = days_until(project.contract_end_date, today)
    return days is not None and days < 0 and not is_yes(project.is_renewed)


def renewal_status(project, latest_record=None, today=None):
    if latest_record and latest_record.renewal_status:
        return latest_record.renewal_status
    if is_yes(project.is_renewed):
        return "已续费"
    days = days_until(project.contract_end_date, today)
    if days is None:
        return "未到续费期"
    if days < 0:
        return "逾期未续费"
    if days <= 30:
        return "重点跟进"
    if days <= 60:
        return "待续费沟通"
    return "未到续费期"


def payment_status(receivable, received):
    receivable = receivable or 0
    received = received or 0
    if received <= 0:
        return "未收款"
    if received < receivable:
        return "部分收款"
    return "已收款"
