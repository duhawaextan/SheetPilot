import io

from openpyxl import Workbook

from reconcile import parse


def student(number):
    family = "陈林周张李王郑刘吴杨孙黄徐马许"
    given = ["雨桐", "明轩", "一诺", "思远", "子涵", "书言", "若曦", "嘉宁", "子墨"]
    name = family[(number - 1) % 15] + given[(number - 1) // 15]
    group = (number - 1) // 40
    major = ["计算机科学与技术", "软件工程", "网络工程"][group]
    return [f"2026{number:04}", name, major, f"{group + 1} 班"]


def sample_files():
    for index in range(4):
        book = Workbook()
        tab = book.active
        tab.title = "学籍名单" if index == 0 else "信息核对"
        filename = "学生总名单.xlsx" if index == 0 else f"{index}班提交名单.xlsx"
        tab.append(["2026 级学生信息核对"])
        tab.append(
            ["学号", "姓名", "专业", "班级"]
            if index == 0
            else ["学生编号", "学生姓名", "专业名称", "所在班级"]
        )
        numbers = range(1, 121) if not index else range(40 * index - 39, 40 * index + 1)
        for n in numbers:
            if index and n in (10, 49, 85, 116):
                continue
            row = student(n)
            if index and n in (3, 39, 67, 96):
                row[2] = "信息管理与信息系统" if n != 3 else "软件工程"
            tab.append(row)
            if index and n in (8, 54, 103):
                tab.append(row)
            if index and n in (25, 90):
                tab.append(
                    [f"20269{n:03}", "何悠" if n == 25 else "杜悦", row[2], row[3]]
                )
        buffer = io.BytesIO()
        book.save(buffer)
        yield filename, buffer.getvalue()


def build_samples():
    return [
        sheet for filename, data in sample_files() for sheet in parse(filename, data)
    ]
