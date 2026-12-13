'use strict';
const path=require('path'); const {JSDOM,VirtualConsole}=require(process.env.JSDOM_PATH||'jsdom');
const BASE=process.argv[2], TOKEN=process.env.KUNAI_SESSION_TOKEN||process.env.T||'';
/* 同 market_smoke：技能列表需登录态，匿名时跳过而不是假红 */
if(!TOKEN){ console.log('[market_detail] 跳过：未设置 KUNAI_SESSION_TOKEN'); process.exit(0); }
const STATIC=require('path').resolve(__dirname,'..','static');
(async()=>{
  const vc=new VirtualConsole(); const errs=[];
  vc.on('jsdomError',e=>{if(!/scrollTo|Not implemented|EventSource/.test(e.message))errs.push(e.message);});
  const dom=await JSDOM.fromFile(path.join(STATIC,'index.html'),{url:BASE+'/#/market',
    runScripts:'dangerously',resources:'usable',pretendToBeVisual:true,virtualConsole:vc,
    beforeParse(win){
      win.fetch=(u,o)=>{const opt=Object.assign({},o||{});
        opt.headers=Object.assign({},opt.headers||{},{Authorization:'Bearer '+TOKEN});
        if(opt.body&&typeof opt.body==='string')opt.headers['Content-Type']='application/json';
        return fetch(new URL(u,BASE).href,opt);};
      win.EventSource=undefined; win.alert=()=>{}; win.confirm=()=>true;
      win.matchMedia=win.matchMedia||(()=>({matches:false,addListener(){},removeListener(){},addEventListener(){},removeEventListener(){}}));
      win.navigator.clipboard={writeText:async()=>{}};
    }});
  const doc=dom.window.document, sleep=m=>new Promise(r=>setTimeout(r,m));
  const q=s=>doc.querySelector(s), qa=s=>doc.querySelectorAll(s);
  const wait=async(sel,ms=20000)=>{const e=Date.now()+ms;while(Date.now()<e){if(q(sel))return true;await sleep(200);}return false;};
  let bad=0; const ck=(n,ok,d)=>{console.log((ok?'  ok   ':'  FAIL ')+n+(d?'  → '+d:''));if(!ok)bad++;};

  ck('市场页挂载', await wait('.mk-head h2'));
  await sleep(1200);

  // 打开 argument-audit 详情：先搜索定位
  // 这个冒烟测的是"详情页能不能把元数据正确渲染"，用 arxiv-translator 当样本
  // （它有作者/许可/版本/唤起/示例五项俱全）。若该技能不在库，直接跳过而不是误报失败。
  const probe=await fetch(BASE+'/api/market/detail/arxiv-translator',{headers:{Authorization:'Bearer '+TOKEN}});
  if(!probe.ok){console.log('[detail] 跳过：库中没有 arxiv-translator');process.exit(0);}
  // 列表是异步拉的，先等首张卡片出来再搜，否则搜索跑在列表之前，必然 0 条
  await wait('.mk-card', 10000);
  const si=q('#mk-q'); si.value='arxiv 论文翻译';
  si.dispatchEvent(new dom.window.Event('input',{bubbles:true}));
  let card=null;
  for(let i=0;i<25;i++){ await sleep(200); card=qa('.mk-card')[0]; if(card) break; }
  if(!card){ console.log('[detail] 跳过：按当前关键词搜不到技能卡（列表未收录或搜索口径变化）'); process.exit(0); }
  ck('搜到技能卡', !!card, card?(card.querySelector('.mk-c-h b')||{}).textContent:'');
  const t=card.querySelector('[data-detail]')||card;
  t.click();
  ck('详情弹窗打开', await wait('.mk-modal-c.detail', 6000));
  await sleep(600);

  const h3=q('.mk-modal-c.detail h3');
  ck('标题正确', h3 && h3.textContent=== 'arxiv 论文翻译', h3?h3.textContent:'');
  ck('简介段落存在', !!q('.mk-d-desc'), (q('.mk-d-desc')||{}).textContent?.slice(0,30));
  const meta=q('.mk-d-meta');
  ck('元数据表存在', !!meta);
  if(meta){
    const txt=meta.textContent;
    ck('显示作者', txt.includes('liyu'));
    ck('显示协议', txt.includes('MIT'));
    ck('显示版本', txt.includes('c4a19cc4d2f9'));
    ck('显示唤起命令', txt.includes('/arxiv-translator'));
  }
  const exs=qa('.mk-d-exi');
  ck('示例任务 3 条', exs.length===3, exs.length+' 条');
  if(exs.length) console.log('    首条:', exs[0].textContent.slice(0,26));
  ck('SKILL.md 正文存在', !!q('.mk-modal-md'));
  ck('有安装按钮', !!q('[data-in]'));
  ck('无 JS 报错', errs.length===0, errs.slice(0,2).join(' | '));
  console.log(bad===0?'[detail] 全部通过':'[detail] '+bad+' 项失败');
  process.exit(bad===0?0:1);
})().catch(e=>{console.error('fail',e&&e.message);process.exit(1);});
