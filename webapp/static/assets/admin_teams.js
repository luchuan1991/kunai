/* 管理后台「课题组」：席位、成员、扩容。
 * 权限：仅管理员可见本页；接口 /api/teams（管理员）与 /api/teams/{id}/members。
 * 会员权益随组长走：组长持卡，组内成员共享平台 AI 月度额度（见 app/teams.py）。
 */
'use strict';

const AdminTeams = (() => {
  const state = { teams: [], msg: null, busy: false, adding: false };
  const host = () => document.getElementById('adm-teams');
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c =>
    ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

  async function load() {
    const el = host();
    if (!el) return;
    if (!state.teams.length) el.innerHTML = '<div class="adm-empty">读取课题组…</div>';
    try {
      const d = await admApi('/api/teams');
      state.teams = d.teams || [];
      paint();
    } catch (e) {
      el.innerHTML = '<div class="card"><div class="adm-empty err">课题组读取失败：' + esc(e.message) + '</div></div>';
    }
  }

  function memberRow(t, m) {
    const role = m.role === 'owner' ? '<span class="chip ok">组长</span>' : '<span class="chip wait">成员</span>';
    const rm = m.role === 'owner' ? '' :
      '<button type="button" class="btn sm ghost" data-act="remove" data-id="' + t.id +
      '" data-uid="' + m.id + '">移出</button>';
    return '<span class="apl-member">' + role + ' <b>' + esc(m.name || ('#' + m.id)) + '</b>' +
      (m.email ? ' <small>' + esc(m.email) + '</small>' : '') + ' <code>#' + m.id + '</code>' + rm + '</span>';
  }

  function teamCard(t) {
    const full = t.used >= t.seats;
    return '<li class="apl-row on" data-team="' + t.id + '">' +
      '<div class="apl-name"><b>' + esc(t.name) + ' <small>#' + t.id + '</small></b>' +
      '<small>组长：' + esc(t.owner?.name || ('#' + t.owner_id)) + '（#' + t.owner_id + '）' +
      ' · 席位 ' + t.used + '/' + t.seats + (full ? '（已满）' : '') +
      ' · 成员共享组长的会员卡平台 AI 额度</small>' +
      '<div class="apl-members">' + (t.members || []).map(m => memberRow(t, m)).join('') + '</div>' +
      '<div class="apl-addmem"><input type="text" placeholder="用户 ID 或邮箱/手机号" data-account="' + t.id +
      '" spellcheck="false"> <button type="button" class="btn sm" data-act="addmem" data-id="' + t.id +
      '"' + (full ? ' disabled' : '') + '>添加成员</button></div>' +
      '<div class="apl-team-acts">' +
      '<label>席位 <input type="number" min="' + Math.max(1, t.used) + '" max="1000" value="' + t.seats +
      '" data-seats="' + t.id + '" style="width:72px"> <button type="button" class="btn sm ghost" data-act="seats" data-id="' +
      t.id + '">保存席位</button></label>' +
      '<button type="button" class="btn sm ghost" data-act="rename" data-id="' + t.id + '">改名称</button>' +
      '<button type="button" class="btn sm danger" data-act="delete" data-id="' + t.id + '">删除课题组</button>' +
      '</div></div></li>';
  }

  function paint() {
    const el = host();
    if (!el) return;
    const msg = state.msg ? '<div class="adm-note ' + (state.msg[1] ? 'err' : 'ok') + '">' +
      esc(state.msg[0]) + '</div>' : '';
    const form = state.adding ? '<form class="apl-form apf-form" id="adm-team-form" autocomplete="off">' +
      '<label>课题组名称<input name="name" required maxlength="80" placeholder="例：XX 课题组"></label>' +
      '<label>组长（用户 ID、邮箱或手机号）<input name="owner_account" required placeholder="如 #1、1、导师邮箱或手机号"></label>' +
      '<label>席位数<input name="seats" type="number" min="1" max="1000" value="5" required></label>' +
      '<footer><span class="adm-note">用户 ID 在「用户与资源」列表里昵称下方显示为 #编号；也可直接填邮箱或手机号自动查找。</span>' +
      '<button type="button" class="btn sm ghost" data-act="cancel">取消</button>' +
      '<button class="btn sm primary">创建</button></footer></form>' : '';
    el.innerHTML = '<div class="card">' +
      '<div class="adm-toolbar"><h2>课题组与席位</h2>' +
      '<span class="adm-note">组长持会员卡时，组内成员共享平台 AI 额度；充值积分仍按个人账户走。</span>' +
      '<button type="button" class="btn primary" data-act="new">' + (state.adding ? '收起' : '＋ 新建课题组') +
      '</button></div>' + msg + form +
      (state.teams.length
        ? '<ul class="apl-list">' + state.teams.map(teamCard).join('') + '</ul>'
        : '<div class="adm-empty">还没有课题组。点「新建课题组」，填组长用户 ID 和席位数即可。</div>') +
      '</div>';
  }

  async function resolveUser(account) {
    const a = String(account || '').trim().replace(/^#/, '');
    if (!a) throw new Error('请填写用户 ID 或邮箱/手机号');
    if (/^\d+$/.test(a)) return Number(a);
    const d = await admApi('/api/admin/console/users/lookup', {
      method: 'POST', body: JSON.stringify({ account: a }),
    });
    if (!d.user_id) throw new Error('没有找到这个用户');
    return Number(d.user_id);
  }

  async function run(fn, done) {
    if (state.busy) return;
    state.busy = true;
    try {
      const r = await fn();
      state.msg = [done(r), false];
      state.teams = (await admApi('/api/teams')).teams || [];
    } catch (e) {
      state.msg = [e.message, true];
    } finally {
      state.busy = false;
      paint();
    }
  }

  function bind() {
    const el = host();
    if (!el || el.dataset.bound) return;
    el.dataset.bound = '1';
    el.addEventListener('click', (e) => {
      const btn = e.target.closest('[data-act]');
      if (!btn) return;
      const act = btn.dataset.act;
      const id = Number(btn.dataset.id || 0);
      const t = state.teams.find(x => x.id === id);
      if (act === 'new' || act === 'cancel') { state.adding = !state.adding; state.msg = null; return paint(); }
      if (act === 'delete') {
        if (!t || !confirm('删除课题组「' + t.name + '」吗？成员会被移出，但账号和积分不受影响。')) return;
        return run(() => admApi('/api/teams/' + id, { method: 'DELETE' }), () => '已删除课题组 ' + t.name);
      }
      if (act === 'rename') {
        if (!t) return;
        const name = prompt('新的课题组名称', t.name);
        if (name == null || !name.trim()) return;
        return run(() => admApi('/api/teams/' + id, {
          method: 'PATCH', body: JSON.stringify({ name: name.trim() }),
        }), () => '已改名');
      }
      if (act === 'seats') {
        if (!t) return;
        const input = el.querySelector('[data-seats="' + id + '"]');
        const seats = Number(input?.value || t.seats);
        return run(() => admApi('/api/teams/' + id, {
          method: 'PATCH', body: JSON.stringify({ seats }),
        }), () => '席位数已更新为 ' + seats);
      }
      if (act === 'addmem') {
        if (!t) return;
        const input = el.querySelector('[data-account="' + id + '"]');
        const account = input?.value || '';
        return run(async () => {
          const uid = await resolveUser(account);
          return await admApi('/api/teams/' + id + '/members', {
            method: 'POST', body: JSON.stringify({ user_id: uid }),
          });
        }, () => '已添加成员');
      }
      if (act === 'remove') {
        const uid = Number(btn.dataset.uid || 0);
        if (!t || !uid) return;
        return run(() => admApi('/api/teams/' + id + '/members/' + uid, { method: 'DELETE' }),
          () => '已移出成员');
      }
    });
    el.addEventListener('submit', (e) => {
      const f = e.target.closest('#adm-team-form');
      if (!f) return;
      e.preventDefault();
      const account = f.elements.owner_account.value.trim();
      const seats = Number(f.elements.seats.value || 1);
      const name = f.elements.name.value.trim();
      run(async () => {
        const owner_id = await resolveUser(account);
        const r = await admApi('/api/teams', {
          method: 'POST', body: JSON.stringify({ name, owner_id, seats }),
        });
        state.adding = false;
        return r;
      }, () => '已创建课题组');
    });
  }

  return { load: () => { bind(); return load(); } };
})();
window.AdminTeams = AdminTeams;
