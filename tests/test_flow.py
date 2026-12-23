import io

import openpyxl

from reconcile import compare, parse


def test_aliases_and_source_cells():
    master = parse(
        "底册.csv", "年级名单\n学号,姓名,专业\n001,李四,软件\n002,周五,金融".encode()
    )[0]
    report = parse(
        "上报.csv",
        "学生姓名,编号,所属专业\n李四,001,会计\n李四,001,软件\n刘六,003,机电".encode(),
    )[0]
    result = compare(master, [report], "学号", ["姓名", "专业"])
    assert sorted(item["kind"] for item in result["issues"]) == [
        "信息不一致",
        "多报",
        "漏报",
        "重复提交",
    ]
    diff = next(item for item in result["issues"] if item["kind"] == "信息不一致")
    assert diff["left"]["cell"] == "C3"
    assert diff["right"]["cell"] == "C2"
    assert diff["key"] == "001"
    assert result["passed"] == 0


def test_sheet_selection_header_and_padded_id():
    book = openpyxl.Workbook()
    book.active.append(["请阅读填表须知"])
    sheet = book.create_sheet("二班")
    sheet.append(["报名汇总"])
    sheet.append(["学生编号", "姓名"])
    sheet.append([7, "马一"])
    sheet["A3"].number_format = "0000"
    data = io.BytesIO()
    book.save(data)
    table = parse("报名.xlsx", data.getvalue())[1]
    assert table["sheet"] == "二班"
    assert table["rows"][2] == ["0007", "马一"]
    assert table["header"] == 1


def test_review_survives_export_as_text():
    from docx import Document

    from reports import document, workbook

    base = parse("表.csv", b"id,city\n001,A")[0]
    data = parse("班.csv", b"id,city\n001,=SUM(1)")[0]
    result = compare(base, [data], "id", ["city"])
    result["issues"][0].update(reviewed=True, note="已联系")
    book = openpyxl.load_workbook(io.BytesIO(workbook(result)))
    assert book["提交汇总"]["B2"].data_type == "s"
    assert book["异常明细"]["I2"].value == "已复核"
    assert book["异常明细"]["J2"].value == "已联系"
    assert "数据核查报告" in Document(io.BytesIO(document(result))).paragraphs[0].text


def test_demo_uses_real_workbooks_and_same_api():
    from fastapi.testclient import TestClient

    from main import app

    with TestClient(app) as client:
        samples = client.get("/api/sample").json()
        res = client.post(
            "/api/check",
            json=dict(
                master=samples[0],
                reports=samples[1:],
                key="学号",
                fields=["姓名", "专业", "班级"],
            ),
        )
        assert res.status_code == 200
        assert res.json()["total"] == 120
        assert {x["kind"] for x in res.json()["issues"]} == {
            "漏报",
            "多报",
            "重复提交",
            "信息不一致",
        }
        assert client.post("/api/export/xlsx", json=res.json()).content.startswith(
            b"PK"
        )


def test_csv_multiline_source_is_physical_line_and_empty_key_is_flagged():
    base = parse("base.csv", b'id,note\n001,"a\nb"\n002,old')[0]
    data = parse("in.csv", b'id,note\n001,"a\nb"\n002,new\n,unknown')[0]
    result = compare(base, [data], "id", ["note"])
    assert result["issues"][0]["right"]["line"] == 4
    assert result["issues"][0]["right"]["cell"] == "B3"
    assert result["issues"][1]["right"]["line"] == 5


def test_xlsx_formula_is_read_from_saved_values_without_blocking_import():
    book = openpyxl.Workbook()
    sheet = book.active
    sheet.title = "明细"
    sheet.append(["编号", "金额"])
    sheet.append(["001", 12])
    sheet.append(["002", "=SUM(B2:B2)"])
    output = io.BytesIO()
    book.save(output)
    tables = parse("含公式.xlsx", output.getvalue())
    assert tables[0]["names"] == ["学号", "金额"]
    assert tables[0]["rows"][2][1] == ""


def test_profile_returns_business_table_diagnostics():
    from profile import profile

    tables = [parse("明细.csv", "日期,客户,数量\n2026-10-01,A,10\n2026-10-02,A,\n".encode())[0]]
    result = profile(tables)
    assert result["mode"] == "profile"
    assert result["profile"]["total"] == 2
    assert result["profile"]["missing"] == 1


def test_group_totals_distinguish_submissions_from_expected_counts():
    base = parse("base.csv", b"id,team\n1,A\n2,B\n3,A")[0]
    data = parse("data.csv", b"id,team\n1,A\n1,A\n3,B")[0]
    result = compare(base, [data], "id", ["team"], group="team")
    assert result["groups"] == [
        {"value": "A", "expected": 2, "received": 2, "passed": 0},
        {"value": "B", "expected": 1, "received": 1, "passed": 0},
    ]


def test_model_tool_accepts_only_known_columns_and_sends_no_records(monkeypatch):
    import json
    import main
    from fastapi.testclient import TestClient

    monkeypatch.setattr(main, "endpoint", "http://127.0.0.1:9090/v1/chat/completions")
    monkeypatch.setattr(main, "model", "stub")
    selection = {"key": "学号", "fields": ["专业"], "group": "专业"}

    def completion(url, **kwargs):
        sent = kwargs["json"]
        assert "张小明" not in json.dumps(sent, ensure_ascii=False)
        assert sent["tools"][0]["function"]["name"] == "plan_reconciliation"
        call = {
            "function": {
                "name": "plan_reconciliation",
                "arguments": json.dumps(selection),
            }
        }
        return main.httpx.Response(
            200,
            request=main.httpx.Request("POST", url),
            json={"choices": [{"message": {"tool_calls": [call]}}]},
        )

    monkeypatch.setattr(main.httpx, "post", completion)
    payload = {
        "ai": True,
        "headers": ["学号", "专业"],
        "prompt": "按学号核对专业并分组",
        "rows": ["张小明"],
    }
    with TestClient(main.app) as client:
        assert client.post("/api/plan", json=payload).json() == selection
        selection["fields"] = ["虚构字段"]
        assert client.post("/api/plan", json=payload).status_code == 400
