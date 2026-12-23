"""Reproducible end-to-end API timing with 30 synthetic submissions."""

import io
from time import perf_counter

import openpyxl
from fastapi.testclient import TestClient

from main import app


def build_rows(indices, reported):
    book = openpyxl.Workbook(write_only=True)
    sheet = book.create_sheet("Data")
    sheet.append(["学生编号" if reported else "学号", "姓名", "专业", "班级"])
    for n in indices:
        major = "软件工程" if reported and n % 100 == 0 else "计算机"
        sheet.append([f"{n:06}", f"样本{n}", major, str(n % 30)])
    output = io.BytesIO()
    book.save(output)
    return output.getvalue()


def benchmark():
    master = build_rows(range(1, 10001), False)
    files = [("files", ("master.xlsx", master))]
    for index in range(30):
        files.append(
            ("files", (f"{index}.xlsx", build_rows(range(index + 1, 10001, 30), True)))
        )
    with TestClient(app) as client:
        start = perf_counter()
        sheets = client.post("/api/import", files=files).raise_for_status().json()
        loaded = perf_counter()
        result = (
            client.post(
                "/api/check",
                json=dict(
                    master=sheets[0],
                    reports=sheets[1:],
                    key="学号",
                    fields=["姓名", "专业", "班级"],
                ),
            )
            .raise_for_status()
            .json()
        )
        checked = perf_counter()
        assert len(result["issues"]) == 100 and result["received"] == 10000
        assert result["passed"] == 9900 and all(
            i["field"] == "专业" for i in result["issues"]
        )
        for kind in ["xlsx", "docx"]:
            assert (
                client.post("/api/export/" + kind, json=result)
                .raise_for_status()
                .content.startswith(b"PK")
            )
        end = perf_counter()
    print(
        f"import={loaded - start:.2f}s compare={checked - loaded:.2f}s export={end - checked:.2f}s total={end - start:.2f}s"
    )


if __name__ == "__main__":
    benchmark()
