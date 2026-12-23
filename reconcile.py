"""Source-preserving table import and deterministic reconciliation."""

import csv
import io
import re
import zipfile
from collections import Counter, defaultdict
from datetime import datetime

from openpyxl import load_workbook
from openpyxl.utils import get_column_letter

ALIASES = {
    "学号": ("学生编号", "编号", "学生学号", "studentid"),
    "姓名": ("学生姓名", "名字", "员工姓名", "name"),
    "专业": ("专业名称", "所属专业"),
    "班级": ("所在班级", "班级名称"),
    "工号": ("员工编号", "职工号"),
    "手机号": ("联系电话", "手机号码"),
}


def canonical(value):
    name = value.strip().replace(" ", "")
    for field, choices in ALIASES.items():
        if name == field or name.lower() in choices:
            return field
    return name


def make_sheet(filename, title, rows):
    candidates = list(enumerate(rows[:25]))
    if not candidates or not any(any(row) for _, row in candidates):
        return None

    def score(item):
        _, row = item
        values = [canonical(v) for v in row if v]
        return (sum(v in ALIASES for v in values), min(len(set(values)), 10))

    header = max(candidates, key=score)[0]
    return dict(
        file=filename,
        sheet=title,
        rows=rows,
        header=header,
        names=[canonical(value) for value in rows[header]],
    )


def display(cell):
    value = cell.value
    if value is None:
        return ""
    if cell.data_type in ("f", "e"):
        return ""
    if isinstance(value, datetime):
        return value.isoformat(sep=" ") if value.time() else value.date().isoformat()
    if isinstance(value, int) and re.fullmatch("0{2,}", cell.number_format):
        return str(value).zfill(len(cell.number_format))
    return str(value).strip()


def parse(filename, content):
    if filename.lower().endswith(".xlsx"):
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            if sum(x.file_size for x in archive.infolist()) > 80_000_000:
                raise ValueError("工作簿解压后超过 80 MB，请分批核查。")
        # 使用 Excel 最近一次保存的计算结果读取公式。
        book = load_workbook(io.BytesIO(content), read_only=True, data_only=True, keep_links=False)
        sheets = []
        try:
            for tab in book.worksheets:
                if tab.sheet_state != "visible":
                    continue
                if (tab.max_column or 0) > 256:
                    raise ValueError("请将工作表整理至 256 列以内。")
                rows = []
                leading_blanks = 0
                trailing_blanks = 0
                nonempty_rows = 0
                for row in tab.iter_rows():
                    values = [display(c) for c in row]
                    if any(values):
                        rows.append(values)
                        nonempty_rows += 1
                        leading_blanks = trailing_blanks = 0
                    elif nonempty_rows:
                        rows.append(values)
                        trailing_blanks += 1
                        if trailing_blanks >= 1000:
                            break
                    elif leading_blanks < 25:
                        rows.append(values)
                        leading_blanks += 1
                    else:
                        break
                    if nonempty_rows > 100_000:
                        raise ValueError("单个工作表的有效数据行不能超过 10 万行。")
                sheet = make_sheet(filename, tab.title, rows)
                if sheet:
                    sheets.append(sheet)
            return sheets
        finally:
            book.close()
    if not filename.lower().endswith(".csv"):
        raise ValueError("请使用 .xlsx 或 .csv 格式。")
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = content.decode("gb18030")
    delimiter = "\t" if text.count("\t") > text.count(",") else ","
    reader = csv.reader(io.StringIO(text, newline=""), delimiter=delimiter)
    rows, lines = [], []
    next_line = 1
    for row in reader:
        lines.append(next_line)
        rows.append([cell.strip() for cell in row])
        next_line = reader.line_num + 1
    sheet = make_sheet(filename, "CSV", rows)
    if sheet:
        sheet["lines"] = lines
    return [sheet] if sheet else []


def entries(table, key, fields):
    names = table["names"]
    header = table["header"]
    if not (0 <= header < len(table["rows"])) or len(names) != len(
        table["rows"][header]
    ):
        raise ValueError("请检查表头行和列数。")
    for name in [key, *fields]:
        if names.count(name) != 1:
            raise ValueError(
                f"{table['file']} · {table['sheet']} 中的「{name}」需要对应唯一一列。"
            )
    indices = {field: names.index(field) for field in [key, *fields]}
    for number, row in enumerate(table["rows"][header + 1 :], header + 2):
        if not any(row):
            continue
        values = {
            field: row[i].strip() if i < len(row) else ""
            for field, i in indices.items()
        }
        line = table["lines"][number - 1] if "lines" in table else None
        yield dict(
            file=table["file"],
            sheet=table["sheet"],
            row=number,
            line=line,
            values=values,
            indices=indices,
        )


def source(record, field):
    if record is None:
        return None
    return {
        "file": record["file"],
        "sheet": record["sheet"],
        "cell": get_column_letter(record["indices"][field] + 1) + str(record["row"]),
        "line": record["line"],
        "value": record["values"][field],
    }


def compare(master, reports, key, fields, group=""):
    if group and group not in fields:
        raise ValueError("请选择一个已勾选的核查字段作为分组。")
    if not key or not reports or len(set([key, *fields])) != len(fields) + 1:
        raise ValueError("请选择唯一的匹配列、待核表和互不重复的核查字段。")
    base = list(entries(master, key, fields))
    incoming = [record for table in reports for record in entries(table, key, fields)]
    if not base or not incoming:
        raise ValueError("基础表和待核表均需含有数据行。")
    reference = {}
    groups = defaultdict(list)
    issues = []

    def add(kind, field, left, right, hint):
        record = right or left
        values = record["values"]
        issues.append(
            dict(
                kind=kind,
                key=values[key],
                name=values.get("姓名", ""),
                field=field,
                left=source(left, field),
                right=source(right, field),
                hint=hint,
                reviewed=False,
                note="",
            )
        )

    for record in base:
        identity = record["values"][key]
        if not identity or identity in reference:
            raise ValueError(
                f"基础表第 {record['row']} 行「{key}」为空或重复。请先修正基础表，或选择其他匹配列。"
            )
        reference[identity] = record

    for record in incoming:
        identity = record["values"][key]
        if not identity:
            add("缺少编号", key, None, record, f"待核表缺少{key}，请补齐后重新核查。")
            continue
        groups[identity].append(record)
        ref = reference.get(identity)
        if not ref:
            add(
                "多报",
                key,
                None,
                record,
                "基础表中未找到此记录，请核实是否属于本次范围。",
            )
        if len(groups[identity]) > 1:
            add(
                "重复提交",
                key,
                groups[identity][0],
                record,
                "同一编号出现多次，请确认应保留的记录。",
            )
        if ref:
            for field in fields:
                if ref["values"][field] != record["values"][field]:
                    add(
                        "信息不一致",
                        field,
                        ref,
                        record,
                        f"两表的{field}不同，请核对后通知填报人。",
                    )

    for identity, record in reference.items():
        if identity not in groups:
            add(
                "漏报",
                key,
                record,
                None,
                "所有待核表中均未找到此记录，请联系填报人补交。",
            )
    flagged = {item["key"] for item in issues}
    groups_summary = []
    if group:
        expected = Counter(r["values"][group] for r in base)
        received = Counter(r["values"][group] for r in incoming)
        passed = Counter(
            r["values"][group] for r in base if r["values"][key] not in flagged
        )
        groups_summary = [
            {
                "value": v,
                "expected": expected[v],
                "received": received[v],
                "passed": passed[v],
            }
            for v in sorted(expected.keys() | received.keys())
        ]
    return dict(
        group=group,
        groups=groups_summary,
        key=key,
        fields=fields,
        total=len(base),
        received=len(incoming),
        passed=len(reference.keys() - flagged),
        issues=issues,
        merged=[
            dict(file=r["file"], sheet=r["sheet"], row=r["row"], values=r["values"])
            for r in incoming
        ],
    )
