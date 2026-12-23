from collections import Counter
from datetime import datetime


def blank(value):
    return value is None or str(value).strip() == ""


def profile(tables):
    if not tables:
        raise ValueError("没有可分析的工作表。")

    summaries = []
    issues = []
    total = 0
    missing = 0
    duplicate_rows = 0

    for table in tables:
        header = table["header"]
        rows = [row for row in table["rows"][header + 1 :] if any(row)]
        names = [name for name in table["names"] if name]
        total += len(rows)

        missing_by_column = {}
        for index, name in enumerate(table["names"]):
            if not name:
                continue
            count = sum(index >= len(row) or blank(row[index]) for row in rows)
            if count:
                missing_by_column[name] = count
                missing += count

        normalized_rows = [
            tuple(str(row[index]).strip() if index < len(row) else "" for index in range(len(table["names"])))
            for row in rows
        ]
        duplicates = len(normalized_rows) - len(set(normalized_rows))
        duplicate_rows += max(0, duplicates)

        numeric = []
        for index, name in enumerate(table["names"]):
            values = [row[index] for row in rows if index < len(row) and not blank(row[index])]
            numbers = [
                value for value in values
                if isinstance(value, (int, float)) and not isinstance(value, bool)
            ]
            if numbers and len(numbers) >= max(2, len(values) // 2):
                numeric.append({
                    "name": name,
                    "count": len(numbers),
                    "sum": round(sum(numbers), 2),
                    "min": min(numbers),
                    "max": max(numbers),
                })

        if len(rows) <= 3:
            kind = "汇总或说明表"
        elif any("汇总" in str(name) or "合计" in str(name) for name in names):
            kind = "汇总表"
        else:
            kind = "业务明细表"

        if missing_by_column:
            detail = "、".join(f"{name}（{count}）" for name, count in list(missing_by_column.items())[:4])
            issues.append({
                "kind": "缺失值",
                "key": table["file"],
                "name": table["sheet"],
                "field": detail,
                "hint": "这些字段存在空值，请确认空值是否允许。",
                "left": None,
                "right": None,
                "reviewed": False,
                "note": "",
            })
        if duplicates:
            issues.append({
                "kind": "重复行",
                "key": table["file"],
                "name": table["sheet"],
                "field": str(duplicates),
                "hint": "发现内容完全相同的重复行，请确认是重复录入还是合法重复。",
                "left": None,
                "right": None,
                "reviewed": False,
                "note": "",
            })

        summaries.append({
            "file": table["file"],
            "sheet": table["sheet"],
            "kind": kind,
            "rows": len(rows),
            "columns": len(names),
            "names": names,
            "missing": sum(missing_by_column.values()),
            "duplicates": duplicates,
            "numeric": numeric[:8],
        })

    if not issues:
        issues.append({
            "kind": "通过",
            "key": "全部工作表",
            "name": "",
            "field": "",
            "hint": "没有发现空值或完全重复行。",
            "left": None,
            "right": None,
            "reviewed": False,
            "note": "",
        })

    return {
        "mode": "profile",
        "title": "业务报表诊断",
        "key": "工作表",
        "fields": ["数据质量"],
        "total": total,
        "received": len(tables),
        "passed": max(0, total - missing - duplicate_rows),
        "issues": issues,
        "merged": [],
        "profile": {
            "tables": summaries,
            "total": total,
            "missing": missing,
            "duplicates": duplicate_rows,
        },
    }
