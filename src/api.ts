export interface Sheet {
  file: string;
  sheet: string;
  rows: string[][];
  header: number;
  names: string[];
}
export interface Rule {
  group?: string;
  key: string;
  fields: string[];
  aliases: Record<string, string>;
}
export interface Cell {
  file: string;
  sheet: string;
  cell: string;
  value: string;
  line?: number;
}
export interface Issue {
  name: string;
  key: string;
  field: string;
  kind: string;
  hint: string;
  left: Cell | null;
  right: Cell | null;
  reviewed: boolean;
  note: string;
}
export interface Result {
  mode?: 'profile' | 'reconcile';
  group?: string;
  groups?: { value: string; expected: number; received: number; passed: number }[];
  title: string;
  total: number;
  received: number;
  passed: number;
  key: string;
  fields: string[];
  issues: Issue[];
  merged: { file: string; sheet: string; row: number; values: Record<string, string> }[];
  profile?: {
    tables: {
      file: string;
      sheet: string;
      kind: string;
      rows: number;
      columns: number;
      names: string[];
      missing: number;
      duplicates: number;
      numeric: { name: string; count: number; sum: number; min: number; max: number }[];
    }[];
    total: number;
    missing: number;
    duplicates: number;
  };
}
export interface Item {
  id: string;
  name: string;
  kind: string;
  updated: number;
}

export async function request(path: string, data?: unknown, method?: string) {
  const body = data instanceof FormData ? data : JSON.stringify(data);
  const response = await fetch('/api/' + path, {
    method: method || (body ? 'POST' : 'GET'),
    body,
    headers: body && typeof body === 'string' ? { 'Content-Type': 'application/json' } : {},
  });
  if (!response.ok) {
    const error = await response.json().catch(() => ({}));
    throw Error(typeof error.detail === 'string' ? error.detail : '请求失败，请检查输入和本地服务。');
  }
  return path.startsWith('export/') ? response.blob() : response.json();
}

export function saveBlob(data: Blob, name: string) {
  const link = document.createElement('a');
  link.href = URL.createObjectURL(data);
  link.download = name;
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 30000);
}

export function excelColumn(index: number): string {
  return (
    (index >= 26 ? excelColumn(Math.floor(index / 26) - 1) : '') + String.fromCharCode(65 + (index % 26))
  );
}
