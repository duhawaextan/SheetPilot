# SheetPilot · 本地数据核查工作台

> 一个纯本机运行的多表格数据核对工具。把「基础名单」和若干「提交名单」一起拖进去，系统自动识别表头、推荐基础表，按学号 / 工号 / 订单号等匹配列逐条比对，标出重复提交、漏报、多报、信息不一致、缺少编号五类异常，支持人工复核标注、分组统计，一键导出 Excel 核查表与 Word 报告。**数据全程留在本机，无需联网。**

![核查工作台界面](preview.png)

---

## 核心能力

- **自动分表与表头识别** — 一次拖入全部表格，自动从列名（含学号 / 工号 / 编号等别名）和文件名推断基础表与待核表，并从前 25 行定位表头。
- **五类异常核对** — 重复提交、漏报、多报、字段不一致、缺少编号，逐项给出左右两侧的来源文件、工作表、单元格定位和提示。
- **分组统计** — 按班级 / 部门等字段归组，对比基础表、提交与通过的计数。
- **复核进度追踪** — 逐条标记「已复核 / 待复核」、填写备注，进度持久化到本地 SQLite，可保存任务续作、存规则模板复用。
- **Excel + Word 报告** — 统计、异常明细、待处理清单、提交汇总，一键导出。
- **离线优先，可选 AI 规则** — 默认本地关键词规则；配置兼容 Chat Completions 的接口后，可让模型从表头生成核查规则（只发送列名，不发送数据）。

## 技术栈

| 层 | 技术 |
| --- | --- |
| 前端 | Vue 3（Composition API）· TypeScript · Vite · Lucide 图标 |
| 后端 | Python 3.14 · FastAPI · Uvicorn |
| 存储 | SQLite（本地任务 / 模板持久化） |
| 报表 | OpenPyXL（Excel）· python-docx（Word） |
| 测试 | pytest · Playwright（浏览器端到端） |
| 打包 | PyInstaller（单文件 exe） |

## 亮点（面试可展开）

- **测试覆盖**：9 个 pytest 用例覆盖解析、别名映射、单元格定位、公式读取、导出、模型工具校验等核心路径，另有 Playwright 浏览器端到端测试与 1 万行 × 30 份表的性能基准脚本。
- **安全加固**：仅监听 `127.0.0.1` 回环地址、`TrustedHostMiddleware` 白名单、同源校验、80 MB 请求上限、CSP / `nosniff` 响应头，敏感数据不出本机。
- **数据健壮性**：支持 XLSX 与 UTF-8 / GB18030 编码的 CSV，容忍前置说明行与合计行，Excel 公式按最近保存的计算结果读取，纯零数字格式保留前导零。
- **零依赖演示**：启动即载入一组完全合成的学生数据，120 条基础记录、121 条提交，可完整走通「上传 → 核对 → 复核 → 导出」全流程。

## 快速开始

开发环境：Windows · Python 3.14 · Node.js 22+（已在 3.14.2 / 22.16 验证）。

```powershell
# 1. 后端依赖
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt

# 2. 构建前端静态资源
npm.cmd ci
npm.cmd run build

# 3. 启动（自动打开浏览器，载入示例数据）
.\.venv\Scripts\python.exe main.py
```

打包为单文件 exe：

```powershell
.\.venv\Scripts\python.exe -m PyInstaller --onefile --windowed --name SheetPilot `
  --add-data "dist;dist" --collect-data docx --distpath release main.py
```

## 架构

```
浏览器 (Vue 3 + TS，Vite 构建为静态资源)
        │  fetch /api/*（仅 127.0.0.1）
        ▼
FastAPI (main.py)
  ├─ /api/import  → reconcile.parse   解析 XLSX / CSV，识别表头
  ├─ /api/check   → reconcile.compare 核对引擎（五类异常）
  ├─ /api/profile → profile           单表数据质量诊断
  ├─ /api/export  → reports           生成 Excel / Word
  ├─ /api/plan    → 本地规则 / 可选模型生成核查规则
  └─ /api/items   → SQLite            任务与模板持久化
```

## 项目结构

```
SheetPilot/
├─ main.py            FastAPI 应用与本地服务生命周期
├─ reconcile.py       解析 + 核对引擎（核心逻辑）
├─ profile.py         单表数据质量诊断
├─ reports.py         Excel / Word 报告生成
├─ samples.py         合成示例数据
├─ benchmark.py       1 万行 × 30 表的端到端计时
├─ src/               Vue 3 + TypeScript 前端
│  ├─ App.vue         主工作台（列表 / 复核 / 历史 / 模板）
│  ├─ Wizard.vue      新建核查向导
│  └─ api.ts          API 封装与类型定义
├─ tests/             pytest 用例 + 浏览器 e2e
└─ dist/              Vite 构建产物
```

## 测试与基准

```powershell
# 单元与集成测试
.\.venv\Scripts\python.exe -m pytest -q

# 性能基准（内存造数，覆盖导入 / 核对 / 导出）
.\.venv\Scripts\python.exe benchmark.py

# 浏览器端到端（需安装 Edge）
$env:SHEETPILOT_HOME = Join-Path $env:TEMP 'SheetPilot-test'
$env:SHEETPILOT_PORT = '18427'
$env:SHEETPILOT_NO_BROWSER = '1'
.\.venv\Scripts\python.exe main.py   # 另开终端执行：
npm.cmd run test:e2e
```

## 可选模型配置

默认离线可用。如需启用模型生成规则，启动前设置环境变量：

- `SHEETPILOT_API_URL` — 兼容 Chat Completions 的接口地址
- `SHEETPILOT_MODEL` — 模型名
- `SHEETPILOT_API_KEY` — 服务商要求的密钥

仅在主动勾选模型时，才发送基础表列名与输入的需求；模型只返回结构化的列选择，核对仍由 Python 本地执行。

## 数据与隐私

程序只监听本机回环地址。保存的任务（选中字段、异常值、来源与备注）以明文存入 `%LOCALAPPDATA%\SheetPilot\local.db`，可在「历史任务」中删除；`SHEETPILOT_HOME` 可覆盖存储目录。演示数据为完全合成。
