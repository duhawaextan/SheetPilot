<script setup lang="ts">
import { ref, computed, onMounted, watch, shallowRef, reactive, markRaw } from 'vue';
import {
  Layers,
  Columns3,
  History,
  LayoutTemplate,
  BookOpen,
  ShieldCheck,
  Power,
  ChevronRight,
  ChevronLeft,
  Plus,
  Download,
  Search,
  Check,
  Bookmark,
  ClipboardCheck,
  ListChecks,
  FileSpreadsheet,
  CircleAlert,
  CircleCheck,
  FileText,
  Trash2,
  X,
  Save,
  ArrowUpRight,
  Inbox,
  RotateCcw,
  ChevronDown,
  Database,
  Menu,
} from 'lucide-vue-next';
import { request, saveBlob, type Result, type Rule, type Item, type Issue, type Sheet } from './api';
import Wizard from './Wizard.vue';

const nav = ['核查工作台', '历史任务', '规则模板', '使用帮助'];
const icons = [Columns3, History, LayoutTemplate, BookOpen];
const view = ref(0);
const model = ref('');
const mobile = ref(false);
const modal = ref('');
const message = ref('');
const error = ref('');
const busy = ref(false);
const isDemo = ref(true);
const taskId = ref('');
const result = shallowRef<Result>();
const rule = ref<Rule>({ key: '', fields: [], aliases: {} });
const preset = ref<Rule | null>(null);
const library = ref<Item[]>([]);
const query = ref('');
const category = ref('');
const filter = ref('');
const page = ref(0);
const size = 8;
const active = ref<Issue>();
const dirty = ref(false);
const closed = ref(false);
const templateName = ref('');
let timer = 0;
let ping = 0;
const issues = computed(() => result.value?.issues || []);
const kinds = ['信息不一致', '重复提交', '漏报', '多报', '缺少编号'];
const reviewed = computed(() => issues.value.filter((i) => i.reviewed).length);
const waiting = computed(() => issues.value.length - reviewed.value);
const filtered = computed(() =>
  issues.value.filter(
    (i) =>
      (!category.value || i.kind === category.value) &&
      (!filter.value || (i.reviewed ? '已复核' : '待复核') === filter.value) &&
      (!query.value.trim() ||
        [i.key, i.name, i.field, i.left?.value, i.right?.value, i.right?.file, i.left?.file]
          .join(' ')
          .toLowerCase()
          .includes(query.value.trim().toLowerCase())),
  ),
);
const rows = computed(() => filtered.value.slice(page.value * size, (page.value + 1) * size));
const pages = computed(() => Math.max(1, Math.ceil(filtered.value.length / size)));
const currentItems = computed(() =>
  library.value.filter((i) => i.kind === (view.value === 1 ? 'task' : 'template')),
);
const files = computed(() => Array.from(new Set(result.value?.merged.map((row) => row.file))));
const number = (n: number) => n.toLocaleString('zh-CN');
const metrics = computed(() => {
  const r = result.value!;
  if (r.mode === 'profile') {
    return [
      { label: '有效记录', value: r.profile?.total || 0, icon: Database, foot: '来自 ' + (r.profile?.tables.length || 0) + ' 个工作表', color: 'violet' },
      { label: '工作表', value: r.received, icon: FileSpreadsheet, foot: '已完成结构识别', color: 'blue' },
      { label: '缺失值', value: r.profile?.missing || 0, icon: CircleAlert, foot: '需要业务确认', color: 'orange' },
      { label: '重复行', value: r.profile?.duplicates || 0, icon: CircleAlert, foot: '建议复核', color: 'green' },
    ];
  }
  return [
    {
      label: '基础表记录',
      value: r.total,
      icon: Database,
      foot: '按' + r.key + '匹配',
      color: 'violet',
    },
    {
      label: '提交记录',
      value: r.received,
      icon: FileSpreadsheet,
      foot: files.value.length + ' 份待核文件',
      color: 'blue',
    },
    {
      label: '核对通过',
      value: r.passed,
      icon: CircleCheck,
      foot: '通过率 ' + ((100 * r.passed) / r.total).toFixed(1) + '%',
      color: 'green',
    },
    {
      label: '异常项',
      value: issues.value.length,
      icon: CircleAlert,
      foot: waiting.value + ' 项待复核',
      color: 'orange',
    },
  ];
});
watch([category, query, filter], () => {
  page.value = 0;
  active.value = rows.value[0];
});
watch(page, () => {
  active.value = rows.value[0];
});
function toast(s: string) {
  message.value = s;
  clearTimeout(timer);
  timer = window.setTimeout(() => (message.value = ''), 3000);
}
async function action(fn: () => Promise<void>) {
  if (busy.value) return;
  busy.value = true;
  error.value = '';
  try {
    await fn();
  } catch (e) {
    error.value = (e as Error).message;
  } finally {
    busy.value = false;
  }
}
function loadResult(data: Result, settings: Rule, id = '', example = false) {
  result.value = { ...data, merged: markRaw(data.merged), issues: reactive(data.issues) };
  taskId.value = id;
  rule.value = settings;
  isDemo.value = example;
  modal.value = '';
  view.value = 0;
  filter.value = query.value = category.value = '';
  page.value = 0;
  active.value = rows.value[0];
  dirty.value = !id && !example;
}
async function demo() {
  const [master, ...reports]: Sheet[] = await request('sample');
  const settings = { key: '学号', fields: ['姓名', '专业', '班级'], aliases: {}, group: '班级' };
  const data = await request('check', { master, reports, ...settings });
  data.title = '2026 级学生信息核查';
  loadResult(data, settings, '', true);
}
async function refresh() {
  library.value = await request('items');
}
onMounted(() =>
  action(async () => {
    model.value = (await request('status')).model;
    ping = window.setInterval(
      () =>
        request('status').catch(() => {
          error.value = '本地服务已关闭，请重新启动 SheetPilot。';
          clearInterval(ping);
        }),
      45000,
    );
    await demo();
    await refresh();
  }),
);
function confirmLoss() {
  return !dirty.value || window.confirm('当前任务尚未保存到本机，继续将替换当前结果。');
}
function create(input: Rule | null = null) {
  if (!confirmLoss()) return;
  preset.value = input;
  modal.value = 'create';
  mobile.value = false;
}
function show(index: number) {
  view.value = index;
  mobile.value = false;
  if (index === 1 || index === 2) action(refresh);
}
function save(template = false) {
  action(async () => {
    const id = template ? crypto.randomUUID() : taskId.value || crypto.randomUUID();
    const data = template
      ? { name: templateName.value, rule: rule.value }
      : { name: result.value!.title, result: result.value, rule: rule.value, example: isDemo.value };
    await request('items/' + (template ? 'template/' : 'task/') + id, data, 'PUT');
    if (!template) {
      taskId.value = id;
      dirty.value = false;
    }
    modal.value = '';
    toast(template ? '规则模板已保存' : '核查结果与复核进度已保存到本机');
    await refresh();
  });
}
function openItem(item: Item) {
  action(async () => {
    const data = await request('items/' + item.kind + '/' + item.id);
    if (item.kind === 'template') create(data.rule);
    else if (confirmLoss()) loadResult(data.result, data.rule, item.id, data.example);
  });
}
function remove(item: Item) {
  if (!confirm('确定删除「' + item.name + '」的本机记录？')) return;
  action(async () => {
    await request('items/' + item.kind + '/' + item.id, undefined, 'DELETE');
    if (taskId.value === item.id) taskId.value = '';
    await refresh();
  });
}
function review(item: Issue) {
  const oldIndex = filtered.value.indexOf(item);
  item.reviewed = !item.reviewed;
  dirty.value = true;
  const next =
    filtered.value.find((s, i) => i >= oldIndex && !s.reviewed) ||
    filtered.value.find((i) => !i.reviewed);
  if (item.reviewed && next) {
    page.value = Math.floor(filtered.value.indexOf(next) / size);
    active.value = next;
  } else {
    page.value = Math.min(page.value, pages.value - 1);
    if (!filtered.value.includes(item)) active.value = rows.value[0];
  }
  toast(item.reviewed ? '已标记复核，剩余 ' + waiting.value + ' 项' : '已恢复为待复核');
}
function download(kind: string) {
  action(async () => {
    const blob = await request('export/' + kind, result.value);
    saveBlob(
      blob,
      result.value!.title + (kind === 'xlsx' ? '_数据核查表' : '_数据核查报告') + '.' + kind,
    );
    modal.value = '';
    toast('导出完成');
  });
}
function quit() {
  if (dirty.value && !confirm('当前进度尚未保存，确定退出？')) return;
  action(async () => {
    await request('quit', {});
    dirty.value = false;
    clearInterval(ping);
    closed.value = true;
  });
}
window.addEventListener('beforeunload', (e) => {
  if (dirty.value && !closed.value) {
    e.preventDefault();
    e.returnValue = true;
  }
});
</script>

<template>
  <div v-if="closed" class="empty">SheetPilot 已退出，可以关闭标签页。</div>
  <div class="shell" v-else>
    <aside :class="{ expanded: mobile }">
      <div class="logo">
        <span><Layers /></span>SheetPilot<button class="icon mobile end" @click="mobile = false">
          <X />
        </button>
      </div>
      <button class="primary new" @click="create()"><Plus />新建核查</button>
      <nav>
        <button v-for="(name, i) in nav" :class="{ on: view === i }" @click="show(i)">
          <component :is="icons[i]" />{{ name }}
        </button>
      </nav>
      <div class="sidefoot">
        <div class="local">
          <ShieldCheck />
          <div>
            <b>本机工作区</b
            ><small>{{ model ? '模型已配置，按需启用' : '离线处理 · 数据留在本机' }}</small>
          </div>
        </div>
        <button @click="quit"><Power />退出程序</button>
      </div>
    </aside>
    <div class="main">
      <header class="top">
        <button class="icon mobile" @click="mobile = true"><Menu /></button> <span>工作空间</span
        ><ChevronRight /><b>{{ nav[view] }}</b>
        <button
          class="flat end"
          @click="
            action(async () => {
              if (confirmLoss()) await demo();
            })
          "
        >
          <RotateCcw />载入示例
        </button>
      </header>
      <div v-if="error" role="alert" class="warning flex">
        {{ error }}<button class="icon end" @click="error = ''"><X /></button>
      </div>
      <div v-if="busy" class="loading"></div>
      <main class="content" v-if="!view && result">
        <div class="flex wrap heading">
          <div class="title">
            <h1>{{ result.title }}</h1>
            <span v-if="isDemo" class="example">示例数据</span>
          </div>
          <div class="actions flex wrap">
            <button v-if="result.groups?.length" @click="modal = 'groups'">
              <ListChecks />分组统计
            </button>
            <button
              title="保存核查规则，下次可换表复用"
              @click="
                templateName = result.title + '模板';
                modal = 'template';
              "
            >
              <Bookmark />存为模板
            </button>
            <button @click="save()" :disabled="busy">
              <Save />{{ taskId && !dirty ? '已保存' : '保存任务' }}
            </button>
            <button class="primary" @click="modal = 'export'">
              <Download />导出结果<ChevronDown />
            </button>
          </div>
        </div>
        <div class="metrics">
          <div v-for="m in metrics" class="metric" :class="m.color">
            <div class="metricHead">
              {{ m.label }}<span><component :is="m.icon" /></span>
            </div>
            <div class="count">{{ number(m.value) }}</div>
            <small>{{ m.foot }}</small>
          </div>
        </div>
        <div class="work">
          <section class="panel list">
            <div class="listHead flex wrap">
              <h2>{{ result.mode === 'profile' ? '诊断明细' : '异常明细' }}</h2>
              <span class="badge">{{ filtered.length }}</span>
              <div class="search end">
                <Search /><input
                  type="search"
                  aria-label="搜索记录"
                  v-model="query"
                  :placeholder="'搜索' + result.key + '、姓名或值'"
                />
              </div>
              <select aria-label="复核状态" v-model="filter">
                <option value="">全部状态</option>
                <option>待复核</option>
                <option>已复核</option>
              </select>
            </div>
            <div class="tabs">
              <button
                v-for="k in ['', ...kinds.filter((k) => issues.some((x) => x.kind === k))]"
                :class="{ selected: category === k }"
                @click="category = k"
              >
                {{ k || '全部'
                }}<span>{{ k ? issues.filter((i) => i.kind === k).length : issues.length }}</span>
              </button>
            </div>
            <div class="scroll">
              <table class="issueTable">
                <thead>
                  <tr>
                    <th>{{ result.mode === 'profile' ? '文件' : result.key }}</th>
                    <th v-if="result.mode !== 'profile' && result.fields.includes('姓名')">姓名</th>
                    <th>类型</th>
                    <th>说明</th>
                    <th>状态</th>
                    <th></th>
                  </tr>
                </thead>
                <tbody>
                  <tr
                    v-for="i in rows"
                    tabindex="0"
                    :class="{ highlight: active === i }"
                    @click="active = i"
                    @keydown.enter="active = i"
                  >
                    <td>{{ i.key || '空值' }}</td>
                    <td v-if="result.mode !== 'profile' && result.fields.includes('姓名')">{{ i.name || '—' }}</td>
                    <td>
                      <span :class="'pill k' + kinds.indexOf(i.kind)">{{ i.kind }}</span>
                    </td>
                    <td>{{ i.field || i.hint }}</td>
                    <td>
                      <span class="state" :class="{ ok: i.reviewed }">{{
                        i.reviewed ? '已确认' : '待确认'
                      }}</span>
                    </td>
                    <td><ChevronRight /></td>
                  </tr>
                </tbody>
              </table>
            </div>
            <div class="empty" v-if="!rows.length">
              <Inbox />{{ issues.length ? '没有符合筛选条件的记录' : '核查完成，所有记录均一致' }}
            </div>
            <footer class="flex">
              <small>共 {{ filtered.length }} 项</small>
              <button class="icon end" aria-label="上一页" :disabled="!page" @click="page--">
                <ChevronLeft />
              </button>
              <span>{{ page + 1 }} / {{ pages }}</span>
              <button class="icon" aria-label="下一页" :disabled="page >= pages - 1" @click="page++">
                <ChevronRight />
              </button>
            </footer>
          </section>
          <section class="panel detail">
            <div class="flex">
              <h2>差异复核</h2>
              <small class="end">{{ reviewed }} / {{ issues.length }} 已复核</small>
            </div>
            <div class="progress">
              <div
                :style="{ width: (issues.length ? (100 * reviewed) / issues.length : 100) + '%' }"
              ></div>
            </div>
            <template v-if="active">
              <div class="flex subject">
                <b>{{ active.name || active.key || '空编号' }}</b><small v-if="active.name">{{
                  active.key
                }}</small
                ><span :class="'pill end k' + kinds.indexOf(active.kind)">{{ active.kind }}</span>
              </div>
              <p>{{ active.hint }}</p>
              <div v-if="result.mode !== 'profile'" class="evidence" v-for="(cell, j) in [active.left, active.right]">
                <div class="flex">
                  <small
                    >{{ j ? '提交记录' : active.kind === '重复提交' ? '首次提交' : '基础表' }} ·
                    {{ active.field }}</small
                  ><span v-if="cell" class="address end">{{ cell.cell }}</span>
                </div>
                <b>{{ cell ? cell.value || '（空值）' : '未找到记录' }}</b>
                <small v-if="cell"
                  ><FileSpreadsheet />{{ cell.file }} · {{ cell.sheet
                  }}{{ cell.line ? ' · 文本行 ' + cell.line : '' }}</small
                >
              </div>
              <p v-if="result.mode === 'profile'">{{ active.hint }}</p>
              <label class="form"
                >处理备注<textarea
                  v-model="active.note"
                  @input="dirty = true"
                  maxlength="500"
                  rows="2"
                  placeholder="记录核实情况或处理意见"
                ></textarea>
              </label>
              <button class="primary wide" @click="review(active)">
                <Check />{{
                  active.reviewed ? '恢复待复核' : waiting > 1 ? '确认复核并查看下一项' : '确认复核'
                }}
              </button>
            </template>
            <div v-else class="empty"><ClipboardCheck />暂无待查看记录</div>
          </section>
        </div>
      </main>
      <main class="content" v-else-if="view">
        <h1>{{ nav[view] }}</h1>
        <section class="panel library" v-if="view !== 3">
          <div v-if="!currentItems.length" class="empty">
            <Inbox />{{
              view === 1 ? '保存任务后，可在此继续复核。' : '将核查规则存为模板，下次导入新表即可复用。'
            }}<button @click="show(0)">回到工作台</button>
          </div>
          <div v-for="item in currentItems" class="fileRow wrap">
            <ListChecks /><b>{{ item.name }}</b
            ><small>{{ new Date(item.updated).toLocaleString() }}</small>
            <button class="end" @click="openItem(item)">
              {{ view === 1 ? '打开任务' : '应用模板' }}<ArrowUpRight /></button
            ><button class="icon" aria-label="删除" @click="remove(item)"><Trash2 /></button>
          </div>
        </section>
        <section v-else class="panel guide">
          <h2>核对两份或多份名单</h2>
          <p>
            点击「新建核查」，选择一张基础工作表和一张或多张待核工作表。选择匹配列时，优先用基础表中每行唯一的学号、工号或订单号。编号建议保存为文本。
          </p>
          <h2>表头和核查字段</h2>
          <p>
            系统会从前 25
            行中建议表头。请逐表检查行号，编辑映射列名。核查按去掉首尾空白后的值精确匹配，请事先清理签字行、总计行和公式。缺失的前导零只能通过原表文本或纯零数字格式保留。
          </p>
          <h2>复核与统计口径</h2>
          <p>
            一条记录可以有多个异常项。存在重复、漏报或字段不一致的基础记录均计为未通过。多报与空编号单独列出。复核仅标记处理进度。完成修正后请重新导入核查。
          </p>
          <h2>保存与导出</h2>
          <p>
            点击「保存任务」将选中字段、差异和备注保存在本机 SQLite
            数据库，可从历史任务删除。规则模板仅保留列名和映射。导出包含全部核查结果，筛选仅影响页面显示。
          </p>
          <h2>本地规则与模型</h2>
          <p>
            默认采用本地规则。可通过环境变量配置兼容 Chat Completions
            的模型，再在规则页手动启用。只发送基础表列名和你输入的需求，请避免在需求里填写个人信息。
          </p>
        </section>
      </main>
    </div>
  </div>
  <Wizard
    v-if="modal === 'create'"
    :model="model"
    :preset="preset"
    @close="modal = ''"
    @done="loadResult"
  />
  <div class="shade" v-else-if="modal" @click.self="modal = ''">
    <section class="modal compact" role="dialog">
      <header>
        <h2>
          {{
            modal === 'template' ? '存为规则模板' : modal === 'groups' ? '分组统计' : '导出全部核查结果'
          }}
        </h2>
        <button class="icon end" aria-label="关闭" @click="modal = ''"><X /></button>
      </header>
      <main v-if="modal === 'groups' && result">
        <p>按{{ result.group }}统计，提交记录包含重复提交。通过数按基础表归组。</p>
        <div class="preview">
          <table>
            <thead>
              <tr>
                <th>{{ result.group }}</th>
                <th>基础表</th>
                <th>提交</th>
                <th>通过</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="g in result.groups">
                <td :title="g.value">{{ g.value || '（空值）' }}</td>
                <td>{{ g.expected }}</td>
                <td>{{ g.received }}</td>
                <td>{{ g.passed }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </main>
      <main v-else-if="modal === 'template'">
        <label class="form">模板名称<input v-model="templateName" maxlength="80" /></label>
        <p>匹配列 · {{ rule.key }}</p>
        <p>核查字段 · {{ rule.fields.join('、') || '仅核对编号' }}</p>
        <button class="primary wide" @click="save(true)" :disabled="busy || !templateName.trim()">
          保存模板
        </button>
      </main>
      <main v-else>
        <button class="option" @click="download('xlsx')" :disabled="busy">
          <FileSpreadsheet />
          <div>Excel 核查表<small>统计、异常明细、待处理及提交汇总</small></div>
          <Download class="end" />
        </button>
        <button class="option" @click="download('docx')" :disabled="busy">
          <FileText />
          <div>Word 核查报告<small>任务摘要、统计及前 30 条待复核事项</small></div>
          <Download class="end" />
        </button>
      </main>
      <p v-if="error" class="warning">{{ error }}</p>
    </section>
  </div>
  <div v-if="message" class="toast"><Check />{{ message }}</div>
</template>
