from dataclasses import dataclass, field
from openpyxl import load_workbook
from models import db, Project, Payment
from utils import clean_text, parse_date, parse_float, parse_int

FIELD_MAP = {
    "序号": "sequence_no",
    "项目编码": "project_code",
    "区域": "region",
    "企业名称": "company_name",
    "客户核心需求/情况说明": "customer_need",
    "组别": "group_name",
    "销售": "salesperson",
    "是否付款或定金": "payment_status",
    "付款时间": "payment_date",
    "年份": "payment_year",
    "付款月份": "payment_month",
    "合同金额": "contract_amount",
    "年付款金额": "annual_payment_amount",
    "是否续费": "is_renewed",
    "续费周期": "renewal_period",
    "续费金额": "renewal_amount",
    "分类/产品类别": "project_type",
    "项目跟进负责人": "project_owner",
    "首年度沟通内容合集": "first_year_communication",
    "第一轮续费周期": "first_renewal_cycle",
    "合同开始日": "contract_start_date",
    "合同结束日": "contract_end_date",
    "持续总时长": "estimated_man_days",
    "预计续费率": "expected_renewal_rate",
    "预计可转换项目": "expected_conversion_project",
}
DATE_FIELDS = {"payment_date", "contract_start_date", "contract_end_date"}
FLOAT_FIELDS = {"contract_amount", "annual_payment_amount", "renewal_amount", "expected_renewal_rate", "estimated_man_days"}
INT_FIELDS = {"sequence_no", "payment_year"}


@dataclass
class ImportResult:
    success_count: int = 0
    duplicate_count: int = 0
    failed_count: int = 0
    errors: list[str] = field(default_factory=list)


def normalize_header(value):
    return clean_text(value).replace("\n", "").replace(" ", "") if clean_text(value) else None


def build_header_indexes(sheet):
    best = {}
    best_count = -1
    for row_no in (1, 2):
        indexes = {}
        for idx, cell in enumerate(sheet[row_no], start=1):
            header = normalize_header(cell.value)
            if header in FIELD_MAP:
                indexes[idx] = FIELD_MAP[header]
        if len(indexes) > best_count:
            best = indexes
            best_count = len(indexes)
    return best


def convert_field(field_name, value):
    if field_name in DATE_FIELDS:
        return parse_date(value)
    if field_name in FLOAT_FIELDS:
        return parse_float(value)
    if field_name in INT_FIELDS:
        return parse_int(value)
    return clean_text(value)


def is_duplicate(data):
    query = Project.query.filter(Project.company_name == data.get("company_name"))
    project_type = data.get("project_type")
    start_date = data.get("contract_start_date")
    if project_type is None:
        query = query.filter(Project.project_type.is_(None))
    else:
        query = query.filter(Project.project_type == project_type)
    if start_date is None:
        query = query.filter(Project.contract_start_date.is_(None))
    else:
        query = query.filter(Project.contract_start_date == start_date)
    return db.session.query(query.exists()).scalar()


def import_projects_from_excel(file_path):
    result = ImportResult()
    workbook = load_workbook(file_path, data_only=True)
    sheet = workbook.worksheets[0]
    header_indexes = build_header_indexes(sheet)
    if not header_indexes:
        result.failed_count += 1
        result.errors.append("未识别到有效表头，请确认第 1 或第 2 行包含标准字段。")
        return result

    for row_no in range(3, sheet.max_row + 1):
        try:
            data = {}
            for col_idx, field_name in header_indexes.items():
                data[field_name] = convert_field(field_name, sheet.cell(row=row_no, column=col_idx).value)
            if not data.get("company_name"):
                if any(sheet.cell(row=row_no, column=col).value for col in header_indexes):
                    raise ValueError("企业名称为空")
                continue
            if is_duplicate(data):
                result.duplicate_count += 1
                continue
            project = Project(**data)
            if not project.project_status:
                project.project_status = "进行中"
            db.session.add(project)
            db.session.flush()
            if project.contract_amount or project.annual_payment_amount:
                receivable = project.contract_amount or project.annual_payment_amount or 0
                received = project.annual_payment_amount or 0
                db.session.add(Payment(
                    project_id=project.id,
                    receivable_amount=receivable,
                    received_amount=received,
                    unpaid_amount=max(receivable - received, 0),
                    payment_date=project.payment_date,
                    remark="Excel 导入自动生成",
                ))
            db.session.commit()
            result.success_count += 1
        except Exception as exc:  # noqa: BLE001 - 行级容错，避免整批失败
            db.session.rollback()
            result.failed_count += 1
            result.errors.append(f"第 {row_no} 行导入失败：{exc}")
    return result
