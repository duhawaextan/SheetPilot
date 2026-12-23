import json
import os
import socket
import sqlite3
import threading
import time
import webbrowser
import zipfile
from contextlib import closing
from pathlib import Path

import httpx
import uvicorn
from fastapi import FastAPI, HTTPException, Request, UploadFile
from fastapi.responses import JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from reconcile import compare, parse
from profile import profile
from reports import document, workbook
from samples import build_samples

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(
    TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"]
)
base = Path(__file__).resolve().parent
storage = Path(
    os.environ.get("SHEETPILOT_HOME")
    or Path(os.environ.get("LOCALAPPDATA", Path.home())) / "SheetPilot"
)
last_ping = time.monotonic()
model = os.environ.get("SHEETPILOT_MODEL", "")
endpoint = os.environ.get("SHEETPILOT_API_URL", "")
server = None


@app.middleware("http")
async def local_only(request: Request, call_next):
    origin = request.headers.get("origin")
    if origin and origin != f"http://{request.headers['host']}":
        return JSONResponse({"detail": "仅允许本机工作台访问。"}, 403)
    if int(request.headers.get("content-length", "0")) > 80_000_000:
        return JSONResponse({"detail": "数据超过 80 MB，请分批处理。"}, 413)
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Cache-Control"] = "no-store"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; object-src 'none'"
    )
    return response


@app.get("/api/status")
def status():
    global last_ping
    last_ping = time.monotonic()
    return {"model": model if endpoint else ""}


@app.post("/api/quit")
def quit_app():
    if server:
        server.should_exit = True
    return {"ok": True}


@app.get("/api/sample")
def sample():
    return build_samples()


@app.post("/api/import")
def import_files(files: list[UploadFile]):
    sheets = []
    for upload in files:
        try:
            content = upload.file.read(16_000_001)
            if len(content) > 16_000_000:
                raise ValueError("单文件请控制在 16 MB 以内。")
            parsed = parse(upload.filename or "", content)
            if not parsed:
                raise ValueError("没有可读取的工作表，请检查表头和数据。")
            sheets.extend(parsed)
        except (UnicodeError, zipfile.BadZipFile):
            raise HTTPException(400, f"{upload.filename} 无法读取。请使用 XLSX 或 UTF-8 / GB18030 CSV，旧版 XLS 请先另存为 XLSX。")
        except ValueError as exc:
            raise HTTPException(400, f"{upload.filename} · {exc}")
        except Exception:
            raise HTTPException(
                400, f"{upload.filename} 解析失败，请检查文件是否损坏或加密。"
            )
    return sheets


@app.post("/api/check")
def run_check(payload: dict):
    try:
        return compare(
            payload["master"],
            payload["reports"],
            payload["key"],
            payload["fields"],
            payload.get("group", ""),
        )
    except (KeyError, TypeError, AttributeError, IndexError):
        raise HTTPException(400, "表格数据或核查规则不完整。")
    except ValueError as exc:
        raise HTTPException(400, str(exc))


@app.post("/api/profile")
def run_profile(payload: dict):
    try:
        return profile(payload["sheets"])
    except (KeyError, TypeError, AttributeError, IndexError) as exc:
        raise HTTPException(400, "文件结构不完整，无法生成诊断。") from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc))


@app.post("/api/export/{kind}")
def export(kind: str, result: dict):
    formats = {
        "xlsx": (workbook, "spreadsheetml.sheet"),
        "docx": (document, "wordprocessingml.document"),
    }
    if kind not in formats:
        raise HTTPException(400, "请选择 Excel 或 Word 格式。")
    render, mime = formats[kind]
    try:
        return Response(
            render(result),
            media_type="application/vnd.openxmlformats-officedocument." + mime,
            headers={
                "Content-Disposition": f'attachment; filename="SheetPilot.{kind}"'
            },
        )
    except Exception:
        raise HTTPException(400, "导出失败，请检查数据中是否包含非法字符。")


def database():
    storage.mkdir(exist_ok=True, parents=True)
    db = sqlite3.connect(storage / "local.db", timeout=10)
    db.execute("""CREATE TABLE IF NOT EXISTS items (
        kind TEXT, id TEXT, name TEXT, content TEXT, updated INTEGER, PRIMARY KEY(kind,id))""")
    return db


@app.get("/api/items")
def items():
    with closing(database()) as db:
        db.row_factory = sqlite3.Row
        return [
            dict(row)
            for row in db.execute(
                "SELECT id,kind,name,updated FROM items ORDER BY updated DESC"
            )
        ]


@app.get("/api/items/{kind}/{item_id}")
def load_item(kind: str, item_id: str):
    with closing(database()) as db:
        row = db.execute(
            "SELECT content FROM items WHERE kind=? AND id=?", (kind, item_id)
        ).fetchone()
        if not row:
            raise HTTPException(404, "记录已删除。")
        return json.loads(row[0])


@app.put("/api/items/{kind}/{item_id}")
def save(kind: str, item_id: str, payload: dict):
    if kind not in ("template", "task") or not payload.get("name", "").strip():
        raise HTTPException(400, "请填写名称。")
    with closing(database()) as db, db:
        db.execute(
            "INSERT OR REPLACE INTO items VALUES(?,?,?,?,?)",
            (
                kind,
                item_id,
                payload["name"],
                json.dumps(payload, ensure_ascii=False),
                int(time.time() * 1000),
            ),
        )
    return {"ok": True}


@app.delete("/api/items/{kind}/{item_id}")
def remove(kind: str, item_id: str):
    with closing(database()) as db, db:
        db.execute("DELETE FROM items WHERE kind=? AND id=?", (kind, item_id))
    return {"ok": True}


@app.post("/api/plan")
def plan(data: dict):
    headers = data.get("headers", [])
    prompt = data.get("prompt", "").strip()
    if not prompt or not headers or len(prompt) > 500:
        raise HTTPException(400, "请输入 1–500 字核查需求并选择表头。")
    group = ""
    if data.get("ai"):
        if not endpoint or not model:
            raise HTTPException(400, "请先配置模型接口。")
        key = os.environ.get("SHEETPILOT_API_KEY", "")
        column = {"type": "string", "enum": headers}
        tool = {
            "type": "function",
            "function": {
                "name": "plan_reconciliation",
                "description": "提出待用户确认的核查规则，group 留空代表不分组",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "key": column,
                        "fields": {"type": "array", "items": column},
                        "group": {"type": "string", "enum": ["", *headers]},
                    },
                    "required": ["key", "fields", "group"],
                    "additionalProperties": False,
                },
            },
        }
        try:
            response = httpx.post(
                endpoint,
                timeout=30,
                headers={"Authorization": "Bearer " + key} if key else {},
                json={
                    "model": model,
                    "tools": [tool],
                    "tool_choice": {
                        "type": "function",
                        "function": {"name": "plan_reconciliation"},
                    },
                    "messages": [
                        {
                            "role": "system",
                            "content": "选择匹配列和核查字段。分组列必须是核查字段之一。仅通过工具提出规则。",
                        },
                        {
                            "role": "user",
                            "content": json.dumps(
                                {"headers": headers, "request": prompt},
                                ensure_ascii=False,
                            ),
                        },
                    ],
                },
            )
            response.raise_for_status()
            calls = response.json()["choices"][0]["message"]["tool_calls"]
            if len(calls) != 1 or calls[0]["function"]["name"] != "plan_reconciliation":
                raise ValueError
            result = json.loads(calls[0]["function"]["arguments"])
            group = result.get("group", "")
            selected, fields = result["key"], result["fields"]
            if (
                selected not in headers
                or not isinstance(fields, list)
                or any(x not in headers for x in fields)
                or selected in fields
                or (group and group not in fields)
            ):
                raise ValueError
        except (
            httpx.HTTPError,
            KeyError,
            ValueError,
            IndexError,
            TypeError,
            AttributeError,
        ):
            raise HTTPException(
                400, "模型请求失败或返回了无效列名，请检查接口或使用本地规则。"
            )
    else:
        mentioned = sorted((h for h in headers if h and h in prompt), key=prompt.index)
        selected = next(
            (h for h in mentioned if h in ("学号", "工号", "编号", "ID", "订单号")),
            mentioned[0]
            if mentioned and prompt.startswith(("用", "按", "以"))
            else data.get("key"),
        )
        if not selected or selected not in headers:
            raise HTTPException(400, "请指定匹配列，例如“按学号核对姓名和专业”。")
        fields = [h for h in mentioned if h != selected]
        group = next(
            (h for h in fields if f"按{h}分组" in prompt or f"按{h}统计" in prompt), ""
        )
        if not fields and not any(
            x in prompt for x in ["漏报", "多报", "重复", "只核对编号"]
        ):
            raise HTTPException(400, "请写明要核对的字段，或选择手动设置。")
    return {
        "key": selected,
        "group": group,
        "fields": list(dict.fromkeys(x for x in fields if x != selected)),
    }


if (base / "dist").exists():
    app.mount("/", StaticFiles(directory=base / "dist", html=True))


def launch():
    global server
    sock = socket.socket()
    sock.bind(("127.0.0.1", int(os.environ.get("SHEETPILOT_PORT", "0"))))
    url = f"http://127.0.0.1:{sock.getsockname()[1]}"
    server = uvicorn.Server(
        uvicorn.Config(
            app, log_config=None, access_log=False, loop="asyncio", http="h11"
        )
    )

    def watch():
        while not server.started and not server.should_exit:
            time.sleep(0.1)
        if not os.environ.get("SHEETPILOT_NO_BROWSER"):
            webbrowser.open(url)
        while not server.should_exit:
            time.sleep(10)
            if time.monotonic() - last_ping > 600:
                server.should_exit = True

    threading.Thread(target=watch, daemon=True).start()
    server.run(sockets=[sock])


if __name__ == "__main__":
    launch()
