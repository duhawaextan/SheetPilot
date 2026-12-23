<script setup lang="ts">
import { ref, computed, watch, shallowRef } from 'vue';
import {
  X,
  FileSpreadsheet,
  Files,
  ArrowRight,
  WandSparkles,
  Trash2,
  Plus,
  ChevronLeft,
} from 'lucide-vue-next';
import { request, excelColumn, type Sheet, type Rule, type Result } from './api';

const props = defineProps<{ model: string; preset: Rule | null }>();
const emit = defineEmits<{ close: []; done: [result: Result, rule: Rule] }>();
const title = ref('');
const master = shallowRef<Sheet[]>([]);
const reports = shallowRef<Sheet[]>([]);
const masterIndex = ref(0);
const current = ref(0);
const ignored = ref<Set<Sheet>>(new Set());
const stage = ref(1);
const error = ref('');
const busy = ref(false);
const fields = ref<string[]>([]);
const group = ref('');
const key = ref('');
const prompt = ref('');
const ai = ref(false);
const feedback = ref('');
const autoImported = ref(false);
const profileMode = ref(false);
const base = computed(() => master.value[masterIndex.value]);
const sources = computed(() => reports.value.filter((s) => !ignored.value.has(s)));
const sheets = computed(() => [base.value, ...sources.value].filter(Boolean));
const active = computed(() => sheets.value[current.value] || base.value);
const names = computed(() => master.value[masterIndex.value]?.names.filter(Boolean) || []);
const aliases: Record<string, string> = Object.create(null);

function resetRules() {
  if (!base.value) return;
  const rule = props.preset;
  key.value =
    (rule && names.value.includes(rule.key) && rule.key) ||
    names.value.find((n) => ['学号', '工号', 'ID', '订单号'].includes(n)) ||
    names.value[0] ||
    '';
  fields.value =
    rule?.fields.filter((n) => names.value.includes(n) && n !== key.value) ||
    names.value.filter((n) => n !== key.value);
  if (rule && (rule.key !== key.value || rule.fields.length !== fields.value.length)) {
    error.value = '基础表与模板字段不同，请核对列名、匹配列和核查字段。';
  }
  group.value = rule?.group || '';
  current.value = 0;
}
function update() {
  master.value = [...master.value];
  reports.value = [...reports.value];
}
async function upload(files: FileList | null, primary: boolean) {
  if (!files?.length || busy.value) return;
  if (primary && files.length !== 1) {
    error.value = '请选择一个基础表文件。';
    return;
  }
  error.value = '';
  busy.value = true;
  try {
    const form = new FormData();
    for (const file of Array.from(files)) form.append('files', file);
    const tabs: Sheet[] = await request('import', form);
    for (const tab of tabs) {
      tab.names = tab.names.map((n, i) => mappedName(tab.rows[tab.header][i], n));
    }
    if (primary) {
      master.value = tabs;
      masterIndex.value = 0;
      if (!title.value) title.value = tabs[0].file.replace(/\.[^.]+$/, '') + '核查';
    } else {
      if (tabs.some((t) => reports.value.some((s) => s.file === t.file && s.sheet === t.sheet)))
        throw Error('已有同名文件和工作表，请先移除或重命名。');
      reports.value = [...reports.value, ...tabs];
    }
  } catch (e) {
    error.value = String((e as Error).message);
  } finally {
    busy.value = false;
  }
}
async function uploadAll(files: FileList | null) {
  if (!files?.length || busy.value) return;
  error.value = '';
  busy.value = true;
  try {
    const form = new FormData();
    for (const file of Array.from(files)) form.append('files', file);
    const tabs: Sheet[] = await request('import', form);
    for (const tab of tabs) tab.names = tab.names.map((n, i) => mappedName(tab.rows[tab.header][i], n));
    if (tabs.length < 2) throw Error('至少需要上传 1 份基础表和 1 份待核表。');
    const score = (tab: Sheet) => {
      const key = tab.names.some((name) => ['学号', '工号', '编号', 'ID', '订单号'].includes(name));
      const filename = /总名单|底册|标准|master|base/i.test(tab.file);
      return (key ? 100000 : 0) + (filename ? 10000 : 0) + (tab.rows.length - tab.header);
    };
    const candidate = tabs.slice().sort((a, b) => score(b) - score(a))[0];
    master.value = [candidate];
    masterIndex.value = 0;
    reports.value = tabs.filter((tab) => tab !== candidate);
    ignored.value = new Set();
    autoImported.value = true;
    profileMode.value = true;
    if (!title.value) title.value = candidate.file.replace(/\.[^.]+$/, '') + '核查';
    const result = await request('profile', { sheets: tabs });
    result.title = title.value.trim() + ' · 诊断';
    emit('done', result, { key: '', fields: [], aliases: {} });
  } catch (e) {
    error.value = String((e as Error).message);
  } finally {
    busy.value = false;
  }
}
function pick(e: Event, primary: boolean) {
  const input = e.target as HTMLInputElement;
  upload(input.files, primary);
  input.value = '';
}
function toggle(s: Sheet) {
  const set = new Set(ignored.value);
  if (set.has(s)) set.delete(s);
  else set.add(s);
  ignored.value = set;
}
function mappedName(name: string, fallback: string) {
  const mapping = props.preset?.aliases;
  return mapping && Object.hasOwn(mapping, name) ? mapping[name] : fallback;
}
function headerChange(e: Event) {
  const s = active.value;
  s.header = Number((e.target as HTMLSelectElement).value);
  s.names = s.rows[s.header].map((n) => mappedName(n, n.trim()));
  update();
  if (s === base.value) resetRules();
}
function rename(i: number, e: Event) {
  const s = active.value;
  s.names[i] = (e.target as HTMLInputElement).value.trim();
  update();
  if (s === base.value) resetRules();
}
function next() {
  error.value = '';
  if (!base.value || !sources.value.length || !title.value.trim()) {
    error.value = '请填写任务名称，并选择基础表和至少一张待核表。';
    return;
  }
  resetRules();
  stage.value = 2;
}
watch(key, () => {
  fields.value = fields.value.filter((n) => n !== key.value);
});
watch(
  fields,
  () => {
    if (!fields.value.includes(group.value)) group.value = '';
  },
  { deep: true },
);
const missing = computed(() =>
  sheets.value.flatMap((s, i) => {
    const bad = [key.value, ...fields.value].filter(
      (n) => !n || s.names.filter((v) => n === v).length !== 1,
    );
    return bad.length ? [{ i, text: s.file + ' · ' + s.sheet + ' 请映射或去重 ' + bad.join('、') }] : [];
  }),
);
async function suggest() {
  busy.value = true;
  error.value = '';
  feedback.value = '';
  try {
    const result = await request('plan', {
      headers: names.value,
      prompt: prompt.value,
      key: key.value,
      ai: ai.value,
    });
    key.value = result.key;
    fields.value = result.fields;
    group.value = result.group || '';
    feedback.value = '规则已填入，请确认匹配列和核查字段。';
  } catch (e) {
    error.value = (e as Error).message;
  } finally {
    busy.value = false;
  }
}
async function run() {
  if (busy.value) return;
  busy.value = true;
  error.value = '';
  try {
    if (profileMode.value) {
      const result = await request('profile', { sheets: sheets.value });
      result.title = title.value.trim() + ' · 诊断';
      emit('done', result, { key: '', fields: [], aliases: {} });
      return;
    }
    const selectedGroup = fields.value.includes(group.value) ? group.value : '';
    const result = await request('check', {
      group: selectedGroup,
      master: base.value,
      reports: sources.value,
      key: key.value,
      fields: fields.value,
    });
    for (const s of sheets.value)
      s.rows[s.header].forEach((n, i) => {
        if (n && s.names[i] !== n) aliases[n] = s.names[i];
      });
    result.title = title.value.trim();
    emit('done', result, { key: key.value, fields: fields.value, aliases, group: selectedGroup });
  } catch (e) {
    error.value = (e as Error).message;
  } finally {
    busy.value = false;
  }
}
</script>
<template>
  <div class="shade">
    <section class="modal wizard" role="dialog" aria-label="新建核查">
      <header>
        <h2>{{ stage === 1 ? '新建核查' : '确认表头与核查规则' }}</h2>
        <small>{{ stage }} / 2</small>
        <button class="icon end" aria-label="关闭" @click="emit('close')"><X /></button>
      </header>
      <main>
        <template v-if="stage === 1">
          <label class="form"
            >任务名称<input v-model="title" placeholder="例如 2026 级学生学籍核查" maxlength="70"
          /></label>
          <label class="quickDrop" @dragover.prevent @drop.prevent="uploadAll($event.dataTransfer?.files || null)">
            <FileSpreadsheet />
            <span><b>上传所有表格，自动分类</b><small>把基础名单和提交名单一次性拖进来，系统会先给出分类建议</small></span>
            <span class="link"><Plus />选择多个文件</span>
            <input type="file" multiple accept=".xlsx,.csv" aria-label="所有表格" @change="uploadAll(($event.target as HTMLInputElement).files); ($event.target as HTMLInputElement).value=''" />
          </label>
          <p v-if="autoImported" class="successTip">已自动分好基础表和待核表，请检查下面的文件列表。</p>
          <details class="manualImport">
            <summary>需要手动指定时再展开</summary>
          <div class="drops">
            <label
              v-for="(primary, i) in [true, false]"
              :key="i"
              class="drop"
              @dragover.prevent
              @drop.prevent="upload($event.dataTransfer?.files || null, primary)"
            >
              <component :is="primary ? FileSpreadsheet : Files" />
              <b>{{ primary ? '基础表' : '待核表' }}</b>
              <span>{{ primary ? '选择 1 份标准名单' : '可选择多份提交名单' }}</span>
              <span class="link"><Plus /> 选择文件或拖到此处</span>
              <input
                type="file"
                :multiple="!primary"
                accept=".xlsx,.csv"
                :aria-label="primary ? '基础表' : '待核表'"
                @change="pick($event, primary)"
              />
            </label>
          </div>
          </details>
          <p class="muted">支持 XLSX 和 CSV，每个文件最大 16 MB。Excel 公式会读取最近一次保存的结果，未计算的公式按空值处理。</p>
          <label v-if="master.length" class="form"
            >基础工作表<select v-model="masterIndex">
              <option v-for="(s, i) in master" :value="i">
                {{ s.file }} · {{ s.sheet }}（{{ s.rows.length - s.header - 1 }} 行）
              </option>
            </select></label
          >
          <div v-for="s in reports" class="fileRow">
            <label
              ><input type="checkbox" :checked="!ignored.has(s)" @change="toggle(s)" />{{ s.file }} ·
              {{ s.sheet }}</label
            ><small>{{ s.rows.length - s.header - 1 }} 行</small
            ><button
              class="icon end"
              aria-label="移除"
              @click="reports = reports.filter((t) => t !== s)"
            >
              <Trash2 />
            </button>
          </div>
        </template>
        <template v-else>
          <div class="flex wrap">
            <select v-model="current" aria-label="预览工作表" class="grow">
              <option v-for="(s, i) in sheets" :value="i">
                {{ i ? '待核' : '基础' }} · {{ s.file }} / {{ s.sheet }}
              </option>
            </select>
            <label
              >表头行
              <select :value="active.header" @change="headerChange">
                <option v-for="(_, i) in active.rows.slice(0, 100)" :value="i">第 {{ i + 1 }} 行</option>
              </select></label
            >
          </div>
          <p class="muted">编辑紫色列名，让各表的同一字段名称一致。下方展示前 3 行数据。</p>
          <div class="preview">
            <table>
              <thead>
                <tr>
                  <th v-for="(n, i) in active.names">
                    {{ excelColumn(i) }} · {{ active.rows[active.header][i] || '空列'
                    }}<input
                      :value="n"
                      :aria-label="'映射' + excelColumn(i)"
                      @change="rename(i, $event)"
                    />
                  </th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="row in active.rows.slice(active.header + 1, active.header + 4)">
                  <td v-for="(_, i) in active.names">{{ row[i] }}</td>
                </tr>
              </tbody>
            </table>
          </div>
          <label class="form"
            >匹配列<select v-model="key">
              <option v-for="n in names" :value="n">{{ n }}</option>
            </select></label
          >
          <b>核查字段</b>
          <div class="checks">
            <label v-for="n in names.filter((n) => n !== key)"
              ><input type="checkbox" v-model="fields" :value="n" />{{ n }}</label
            >
          </div>
          <p class="muted">始终检查重复、漏报、多报及空编号。取消所有字段可仅核对名单。</p>
          <label class="form"
            >分组统计
            <select v-model="group">
              <option value="">不分组</option>
              <option v-for="field in fields" :value="field">{{ field }}</option>
            </select>
          </label>
          <div class="flex">
            <input
              class="grow"
              placeholder="试试「按学号核对姓名和专业」"
              maxlength="500"
              v-model="prompt"
              @keyup.enter="suggest"
            /><button @click="suggest" :disabled="busy || !prompt.trim()">
              <WandSparkles />生成规则
            </button>
          </div>
          <label v-if="model" class="muted"
            ><input type="checkbox" v-model="ai" />使用 {{ model }}，将发送表头和输入的需求</label
          >
          <p class="muted" v-else>使用本地关键词规则。配置模型后可选 AI 辅助。</p>
          <p v-if="feedback" class="link">{{ feedback }}</p>
          <button v-for="item in missing" class="warning" @click="current = item.i">
            {{ item.text }}
          </button>
        </template>
        <div v-if="error" class="warning" role="alert">{{ error }}</div>
      </main>
      <footer>
        <button
          v-if="stage === 2"
          @click="
            stage = 1;
            error = '';
          "
        >
          <ChevronLeft />上一步
        </button>
        <button
          class="primary end"
          :disabled="busy || (stage === 2 && !!missing.length)"
          @click="stage === 1 ? next() : run()"
        >
          {{ busy ? '处理中…' : stage === 1 ? '下一步' : '开始核查' }}<ArrowRight />
        </button>
      </footer>
    </section>
  </div>
</template>
