import io
from collections import Counter

from docx import Document
from docx.oxml.ns import qn
from docx.shared import Pt, RGBColor
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter


def position(cell):
    if not cell:
        return ""
    line = f" · 文本行 {cell['line']}" if cell.get("line") else ""
    return f"{cell['file']} · {cell['sheet']}!{cell['cell']}{line}"


def issue_rows(result):
    for item in result["issues"]:
        yield [
            item["kind"],
            item["key"],
            item["field"],
            (item["left"] or {}).get("value", ""),
            (item["right"] or {}).get("value", ""),
            position(item["left"]),
            position(item["right"]),
            item["hint"],
            "已复核" if item["reviewed"] else "待复核",
            item["note"],
        ]


def summary(result):
    yield ["基础表记录", result["total"]]
    yield ["提交记录", result["received"]]
    yield ["核对通过", result["passed"]]
    yield ["异常项", len(result["issues"])]
    yield ["已复核", sum(row["reviewed"] for row in result["issues"])]
    yield from Counter(row["kind"] for row in result["issues"]).items()


def write_table(sheet, headers, records):
    sheet.append(headers)
    for row in records:
        sheet.append(row)
    for index, column in enumerate(sheet.columns, 1):
        width = 10
        for cell in column:
            if isinstance(cell.value, str):
                cell.data_type = "s"
                width = max(width, len(cell.value.encode("utf-8")) * 0.8 + 4)
        sheet.column_dimensions[get_column_letter(index)].width = min(65, width)
    for cell in sheet[1]:
        cell.font = Font(name="Microsoft YaHei", color="FFFFFF", bold=True)
        cell.fill = PatternFill("solid", fgColor="5144B4")
    sheet.row_dimensions[1].height = 24
    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = sheet.dimensions


def workbook(result):
    book = Workbook()
    book.active.title = "核查统计"
    write_table(book.active, ["指标", "数量"], summary(result))
    if result.get("groups"):
        write_table(
            book.create_sheet("分组统计"),
            [result["group"], "基础表记录", "提交记录", "核对通过"],
            (
                [r["value"] or "（空值）", r["expected"], r["received"], r["passed"]]
                for r in result["groups"]
            ),
        )
    headers = [
        "异常类型",
        result["key"],
        "字段",
        "基准或首次值",
        "提交值",
        "基准或首次位置",
        "提交位置",
        "提示",
        "复核状态",
        "备注",
    ]
    write_table(book.create_sheet("异常明细"), headers, issue_rows(result))
    write_table(
        book.create_sheet("待处理"),
        headers,
        (r for r in issue_rows(result) if r[8] == "待复核"),
    )
    fields = [result["key"], *result["fields"]]
    merged = (
        [row["values"][field] for field in fields]
        + [row["file"], row["sheet"], row["row"]]
        for row in result["merged"]
    )
    write_table(
        book.create_sheet("提交汇总"), fields + ["来源文件", "工作表", "原始行"], merged
    )
    buffer = io.BytesIO()
    book.save(buffer)
    return buffer.getvalue()


def document(result):
    doc = Document()
    for name in ["Normal", "Title", "Heading 1"]:
        style = doc.styles[name]
        style.font.name = "Microsoft YaHei"
        style.element.rPr.rFonts.set(qn("w:eastAsia"), "微软雅黑")
        style.font.size = Pt({"Normal": 10, "Heading 1": 14, "Title": 22}[name])
        style.font.color.rgb = RGBColor.from_string("232944")
    doc.add_heading("数据核查报告", 0)
    doc.add_paragraph(result.get("title", "SheetPilot"))
    doc.add_paragraph(
        "匹配列  "
        + result["key"]
        + "     核查字段  "
        + ("、".join(result["fields"]) or "仅核对编号")
    )
    table = doc.add_table(rows=0, cols=2)
    table.style = "Light Shading Accent 1"
    for label, count in summary(result):
        a, b = table.add_row().cells
        a.text, b.text = label, str(count)
    doc.add_heading("待复核事项", 1)
    pending = [row for row in issue_rows(result) if row[8] == "待复核"]
    if not pending:
        doc.add_paragraph("当前没有待复核事项。")
    for row in pending[:30]:
        doc.add_paragraph(
            f"{row[0]}  ·  {row[1] or '空编号'}  ·  {row[2]}\n"
            + "    ".join(x for x in row[5:7] if x)
            + ("\n" + row[9] if row[9] else "")
        )
    if len(pending) > 30:
        doc.add_paragraph("以上列出前 30 项，完整明细请查看配套 Excel 工作簿。")
    doc.add_paragraph(
        "统计口径为每个异常单独计数。复核标记只记录处理进度，原始数据由填报人修正后重新核查。"
    )
    output = io.BytesIO()
    doc.save(output)
    return output.getvalue()
