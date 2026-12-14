(()=>{
  'use strict';
  const byId = id => document.getElementById(id);
  const url = new URL('/api/health', location.origin).href;
  const snippets = {
    curl: `curl -sS ${url}`,
    python: `import json\nfrom urllib.request import urlopen\n\nwith urlopen("${url}", timeout=10) as response:\n    print(json.load(response)["status"])`,
    js: `fetch("${url}")\n  .then(response => response.json())\n  .then(data => console.log(data.status));`,
  };
  const example = byId('example');
  const copy = byId('copy');
  const languages = document.querySelectorAll('[data-lang]');
  example.textContent = snippets.curl;
  languages.forEach(button => {
    button.onclick = () => {
      languages.forEach(other => other.setAttribute('aria-pressed', String(button === other)));
      example.textContent = snippets[button.dataset.lang];
      copy.textContent = '复制代码';
    };
  });
  copy.onclick = async () => {
    try {
      await navigator.clipboard.writeText(example.textContent);
      copy.textContent = '已复制';
    } catch {
      window.getSelection().selectAllChildren(example);
      copy.textContent = '请手动复制';
    }
  };

  const test = byId('test');
  const result = byId('result');
  test.onclick = async () => {
    test.disabled = true;
    result.className = '';
    result.textContent = '正在检查服务…';
    try {
      const response = await fetch(url, { cache: 'no-store', signal: AbortSignal.timeout(10000) });
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      const data = await response.json();
      if (data.status !== 'ok') throw new Error('服务未就绪');
      result.className = 'success';
      result.textContent = `连接成功 · HTTP ${response.status} · status = ok`;
    } catch (error) {
      result.className = 'error';
      result.textContent = `连接失败，请检查服务状态（${error.message}）`;
    } finally {
      test.disabled = false;
    }
  };

  const search = byId('search');
  const method = byId('method');
  const group = byId('group');
  const list = byId('endpoints');
  const count = byId('count');
  const more = byId('more');
  const reset = byId('reset');
  const filters = document.querySelector('.filters');
  const operations = [];
  const names = {
    '/api/health': '服务状态',
    '/api/account/me': '当前账号',
    '/api/agent/tasks': '科研任务',
    '/api/agent/tasks/{task_id}': '任务详情',
    '/api/agent/artifacts/{aid}': '下载产物',
    '/api/tools/catalog': '工具目录',
    '/api/caps/catalog': '分析能力目录',
  };
  let matches = [];
  let schemas;

  function element(tag, text, style) {
    const node = document.createElement(tag);
    node.textContent = text;
    if (style) node.className = style;
    return node;
  }

  function schemaText(schema) {
    const name = schema.$ref?.split('/').pop();
    return JSON.stringify(schemas[name] || schema, null, 2);
  }

  function detailsFor({ op, params }) {
    const box = document.createElement('div');
    box.append(element('p', op.description?.split('\n')[0] || op.summary));
    if (params.length) {
      box.append(element('h3', '请求参数'));
      for (const field of params) {
        const type = field.schema?.type || field.schema?.$ref?.split('/').pop() || '';
        box.append(element('p', `${field.name} · ${field.in} · ${field.required ? '必填' : '选填'} ${type}`));
      }
    }
    for (const [format, content] of Object.entries(op.requestBody?.content || {})) {
      box.append(element('h3', `请求体 · ${format}`), element('pre', schemaText(content.schema || {})));
    }
    box.append(element('h3', '响应'));
    for (const [status, response] of Object.entries(op.responses || {})) {
      box.append(element('p', `${status} · ${response.description || ''}`));
      const schema = response.content?.['application/json']?.schema;
      if (schema && Object.keys(schema).length) {
        const fields = document.createElement('details');
        fields.append(element('summary', '响应结构'), element('pre', schemaText(schema)));
        box.append(fields);
      }
    }
    return box;
  }

  function appendPage() {
    const start = list.childElementCount;
    for (const item of matches.slice(start, start + 12)) {
      const row = element('details', '', 'operation');
      const summary = document.createElement('summary');
      summary.append(element('span', item.method, `verb ${item.method}`),
        element('code', item.path), element('small', item.title));
      row.append(summary);
      row.ontoggle = () => {
        if (row.open && row.childElementCount === 1) row.append(detailsFor(item));
      };
      list.append(row);
    }
    more.hidden = list.childElementCount >= matches.length;
  }

  function filter() {
    const words = search.value.toLowerCase().trim().split(/\s+/);
    matches = operations.filter(item => (!method.value || item.method === method.value)
      && (!group.value || item.tags.includes(group.value))
      && words.every(word => item.keywords.includes(word)));
    reset.hidden = !(search.value || method.value || group.value);
    count.textContent = matches.length ? `共 ${matches.length} 个接口` : '没有匹配的接口，请调整关键词或筛选条件。';
    list.replaceChildren();
    appendPage();
  }

  async function load() {
    count.textContent = '正在读取当前服务的接口定义…';
    try {
      const response = await fetch('/openapi.json', { signal: AbortSignal.timeout(20000) });
      if (!response.ok) throw new Error();
      const spec = await response.json();
      schemas = spec.components?.schemas || {};
      for (const [path, pathItem] of Object.entries(spec.paths)) {
        for (const [verb, op] of Object.entries(pathItem)) {
          if (!op.responses) continue;
          const title = names[path] || op.summary || op.operationId;
          const tags = op.tags?.length ? op.tags : ['其他'];
          const params = [...(pathItem.parameters || []), ...(op.parameters || [])];
          const keywords = [verb, path, title, op.summary, op.description, ...tags].join(' ').toLowerCase();
          operations.push({ path, op, title, tags, params, keywords, method: verb.toUpperCase() });
        }
      }
      if (spec.info?.version) {
        byId('version').textContent = `v${spec.info.version}`;
        byId('version').hidden = false;
      }
      for (const tag of [...new Set(operations.flatMap(item => item.tags))].sort()) group.add(new Option(tag));
      for (const verb of [...new Set(operations.map(item => item.method))].sort()) method.add(new Option(verb));
      operations.sort((a,b) => Number(!!names[b.path]) - Number(!!names[a.path]));
      filters.hidden = false;
      filter();
    } catch {
      const retry = element('button', '重新加载');
      retry.onclick = load;
      count.textContent = '暂时无法读取接口定义。';
      count.append(retry);
    }
  }
  filters.onsubmit = event => event.preventDefault();
  filters.oninput = filter;
  reset.onclick = () => {
    filters.reset();
    filter();
    search.focus();
  };
  more.onclick = appendPage;
  load();
})();
