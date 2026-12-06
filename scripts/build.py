#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""日报生成器：把采集到的 JSON 渲染成移动端优先的 HTML 日报 + Markdown + PWA 外壳。"""
import argparse
import hashlib
import json
import os
import re
import shutil
from datetime import datetime, timedelta

from pubdate import TZ, norm_pubdate, norm_stamp

SKILL_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def now():
    return datetime.now(TZ)


def write_if_changed(path, text):
    """内容一致就不落盘，避免每次构建都把全部历史页面重写一遍（减少 commit 体积与 Pages 部署耗时）。"""
    if os.path.exists(path):
        try:
            with open(path, encoding="utf-8") as f:
                if f.read() == text:
                    return False
        except Exception:  # noqa: BLE001
            pass
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    return True

CATEGORY_ICON = {
    "macro": "◈", "market": "◎", "company": "▣",
    "finance": "◇", "regulation": "⚖", "global": "⊕",
    "tech": "◆", "other": "▪",
}

SOURCE_COLOR = {
    "stcn": "#c0392b", "cs": "#1f6fb2", "yicai": "#0f8a7d",
    "reuters": "#e07b00", "ft": "#a0284a", "economist": "#b8232f",
}

# ------------------------------------------------------------------ 样式

CSS = """
:root{
  --bg:#0e1116; --bg2:#151a22; --card:#1a2029; --line:#262e3a;
  --fg:#e8ecf1; --fg2:#a4b0c0; --fg3:#6c7a8c;
  --gold:#d4a54a; --gold2:#f0c674; --accent:#4a9eff;
  --up:#e04a4a; --down:#2fa96b;
  --radius:14px;
}
@media (prefers-color-scheme: light){
  :root{ --bg:#f5f6f8; --bg2:#ffffff; --card:#ffffff; --line:#e4e8ee;
    --fg:#141a22; --fg2:#4d5a6b; --fg3:#8a96a6; --gold:#9a7420; --gold2:#b8892c;
    --accent:#1a66c9; }
}
*{box-sizing:border-box;-webkit-tap-highlight-color:transparent}
html,body{margin:0;padding:0}
body{
  background:var(--bg); color:var(--fg);
  font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Hiragino Sans GB","Microsoft YaHei",sans-serif;
  font-size:16px; line-height:1.7; -webkit-font-smoothing:antialiased;
  padding-bottom:calc(56px + env(safe-area-inset-bottom));
}
.wrap{max-width:760px;margin:0 auto;padding:0 16px}

/* header */
header{
  position:relative;padding:calc(26px + env(safe-area-inset-top)) 0 18px;
  border-bottom:1px solid var(--line);
  background:linear-gradient(180deg,rgba(212,165,74,.10),transparent 85%);
}
.brand{display:flex;align-items:baseline;gap:9px}
.brand h1{
  font-size:25px;margin:0;letter-spacing:-.4px;font-weight:700;
  background:linear-gradient(96deg,var(--gold2),var(--gold));
  -webkit-background-clip:text;background-clip:text;color:transparent;
}
.brand .en{font-size:10px;letter-spacing:2.2px;color:var(--fg3);text-transform:uppercase}
.meta{margin-top:9px;font-size:12.5px;color:var(--fg3);
  display:flex;flex-wrap:wrap;gap:8px 14px;align-items:center}
.meta b{color:var(--fg2);font-weight:600}
.live{display:inline-flex;align-items:center;gap:5px;color:var(--down);font-weight:600}
.live i{width:6px;height:6px;border-radius:50%;background:var(--down);
  box-shadow:0 0 0 0 rgba(47,169,107,.6);animation:pulse 2.2s infinite}
@keyframes pulse{0%{box-shadow:0 0 0 0 rgba(47,169,107,.5)}70%{box-shadow:0 0 0 7px rgba(47,169,107,0)}100%{box-shadow:0 0 0 0 rgba(47,169,107,0)}}

/* 今日速览 */
.brief{
  margin:18px 0 4px;padding:16px 18px;border-radius:var(--radius);
  background:var(--bg2);border:1px solid var(--line);
  border-left:3px solid var(--gold);
}
.brief h2{font-size:12px;letter-spacing:1.4px;color:var(--gold);margin:0 0 10px;
  font-weight:700;text-transform:uppercase}
.brief ul{margin:0;padding-left:16px}
.brief li{font-size:14px;color:var(--fg2);margin-bottom:6px;line-height:1.55}
.brief li a{color:var(--fg2)}

/* 搜索 + 筛选 */
.toolbar{position:sticky;top:0;z-index:30;background:var(--bg);
  padding:11px 0 9px;border-bottom:1px solid var(--line);margin-top:16px}
body{scroll-padding-top:60px}
.search{width:100%;padding:10px 13px;border-radius:11px;border:1px solid var(--line);
  background:var(--bg2);color:var(--fg);font-size:14px;outline:none;font-family:inherit}
.search:focus{border-color:var(--gold)}
.search::placeholder{color:var(--fg3)}
.chips{display:flex;gap:7px;overflow-x:auto;margin-top:9px;padding-bottom:2px;
  scrollbar-width:none}
.chips::-webkit-scrollbar{display:none}
.chip{flex:0 0 auto;padding:5px 12px;border-radius:99px;border:1px solid var(--line);
  background:var(--bg2);color:var(--fg2);font-size:12.5px;cursor:pointer;
  white-space:nowrap;transition:.16s;font-family:inherit}
.chip.on{background:var(--gold);border-color:var(--gold);color:#1a1206;font-weight:600}

/* 分类区 */
.cat{margin-top:26px;scroll-margin-top:96px}
.cat-h{display:flex;align-items:center;gap:9px;margin-bottom:11px;
  padding-bottom:8px;border-bottom:1px solid var(--line)}
.cat-h .ic{color:var(--gold);font-size:15px}
.cat-h h3{font-size:15px;margin:0;font-weight:700;letter-spacing:.3px}
.cat-h .n{font-size:11px;color:var(--fg3);background:var(--bg2);
  border:1px solid var(--line);padding:1px 7px;border-radius:99px}

/* 机构观点（人工精选，数据在 data/highlights.json）
   用原生 <details>：默认收起只露标题，点开看要点。不写一行 JS，
   手机上也不会把今日新闻列表挤到两屏以外。 */
.hlsec{margin-top:26px}
.hl{background:var(--card);border:1px solid var(--line);border-left:3px solid var(--gold);
  border-radius:var(--radius);padding:12px 16px;margin-bottom:10px}
.hl summary{list-style:none;cursor:pointer;-webkit-tap-highlight-color:transparent}
.hl summary::-webkit-details-marker{display:none}
.hl-t{display:flex;gap:8px;align-items:center;margin-bottom:7px}
.hl-org{font-size:10.5px;font-weight:700;padding:2px 7px;border-radius:4px;
  background:rgba(212,165,74,.16);color:var(--gold);letter-spacing:.2px}
.hl-date{font-size:11px;color:var(--fg3);margin-left:auto}
.hl-tt{display:block;position:relative;padding-right:20px;
  font-size:14.5px;line-height:1.55;font-weight:650;color:var(--fg)}
.hl-tt::after{content:"▾";position:absolute;right:0;top:1px;color:var(--gold);
  font-size:12px;transition:transform .2s}
.hl[open] .hl-tt::after{transform:rotate(180deg)}
.hl-pts{margin:11px 0 0;padding-left:17px}
.hl-pts li{font-size:13.5px;line-height:1.75;color:var(--fg2);margin-bottom:5px}
.hl-pts li:last-child{margin-bottom:0}
.hl-link{display:inline-block;margin-top:10px;font-size:12.5px;color:var(--gold);
  text-decoration:none;font-weight:600}

/* 卡片 */
.card{background:var(--card);border:1px solid var(--line);border-radius:var(--radius);
  padding:15px 16px;margin-bottom:11px;transition:.18s}
.card:active{transform:scale(.995)}
.card-t{display:flex;gap:7px;align-items:center;margin-bottom:8px;flex-wrap:wrap}
.src{font-size:10.5px;font-weight:700;padding:2px 7px;border-radius:4px;
  color:#fff;letter-spacing:.2px}
.ch{font-size:11px;color:var(--fg3);border:1px solid var(--line);padding:1px 6px;border-radius:4px}
.tm{font-size:11px;color:var(--fg3);margin-left:auto;font-variant-numeric:tabular-nums}
.card h4{margin:0 0 9px;font-size:16.5px;line-height:1.42;font-weight:600;letter-spacing:-.2px}
.card h4 a{color:var(--fg);text-decoration:none}
.body{font-size:14.5px;line-height:1.78;color:var(--fg2);position:relative;
  max-height:5.5em;overflow:hidden;transition:max-height .3s}
.body::after{content:"";position:absolute;left:0;right:0;bottom:0;height:2.4em;
  background:linear-gradient(transparent,var(--card))}
.card.open .body{max-height:none}
.card.open .body::after{display:none}
.body p{margin:0 0 .7em}
/* 列表页只放摘要，不需要裁剪（全文是点开时按需注入的） */
.body.plain{max-height:none;overflow:visible}
.body.plain::after{display:none}
.card.open .body.plain{color:var(--fg)}
.more{margin-top:9px;font-size:12.5px;color:var(--gold);cursor:pointer;
  display:inline-block;font-weight:600;user-select:none}
.more[data-i]{border:1px solid rgba(212,165,74,.42);border-radius:99px;padding:3px 12px}
.more[data-i]:active{background:rgba(212,165,74,.14)}
.pw{display:inline-block;font-size:10.5px;color:var(--fg3);border:1px dashed var(--line);
  padding:1px 6px;border-radius:4px;margin-left:6px}
.sum-only{font-size:14px;color:var(--fg2);font-style:normal}

/* footer */
footer{margin:36px 0 10px;padding-top:18px;border-top:1px solid var(--line);
  font-size:11.5px;color:var(--fg3);line-height:1.85}
footer a{color:var(--fg2)}

/* 底部导航 */
.nav{position:fixed;left:0;right:0;bottom:0;z-index:40;display:flex;
  background:rgba(14,17,22,.92);backdrop-filter:blur(14px);
  border-top:1px solid var(--line);padding-bottom:env(safe-area-inset-bottom)}
@media (prefers-color-scheme: light){.nav{background:rgba(255,255,255,.93)}}
.nav a{flex:1;text-align:center;padding:9px 0 7px;font-size:10.5px;
  color:var(--fg3);text-decoration:none;line-height:1.3}
.nav a b{display:block;font-size:16px;font-weight:400;margin-bottom:1px}
.nav a.on{color:var(--gold)}

.empty{text-align:center;padding:60px 20px;color:var(--fg3);font-size:14px}
@media (min-width:700px){
  body{font-size:16.5px}
  .card{padding:18px 20px}
  .card h4{font-size:18px}
}
"""

JS = r"""
(function(){
  var q=document.getElementById('q'), chips=[].slice.call(document.querySelectorAll('.chip'));
  var cards=[].slice.call(document.querySelectorAll('.card')), cats=[].slice.call(document.querySelectorAll('.cat'));
  var state={text:'', cat:'all'};

  function apply(){
    cards.forEach(function(c){
      var t=c.dataset.text, cat=c.dataset.cat;
      var okT=!state.text||t.indexOf(state.text)>-1;
      var okC=state.cat==='all'||cat===state.cat;
      c.style.display=(okT&&okC)?'':'none';
    });
    cats.forEach(function(s){
      var vis=s.querySelectorAll('.card:not([style*="display: none"])').length;
      s.style.display=vis?'':'none';
    });
  }
  if(q) q.addEventListener('input',function(){ state.text=q.value.trim().toLowerCase(); apply(); });
  chips.forEach(function(ch){
    ch.addEventListener('click',function(){
      chips.forEach(function(x){x.classList.remove('on')});
      ch.classList.add('on'); state.cat=ch.dataset.cat; apply();
      if(state.cat!=='all'){
        var el=document.getElementById('cat-'+state.cat);
        if(el) window.scrollTo({top:el.offsetTop-92,behavior:'smooth'});
      }
    });
  });
  // ---- 正文按需加载 ----
  // 每篇文章的全文是独立小文件（约 3KB），不再拉当天 229KB 的整包。
  // 手机上取整包很容易因为网络抖动整次失败，小文件 + 重试才稳。
  var DAY='__DAY__', BASE='__BASE__', _cache={};
  function getJSON(url,tries){
    tries=tries||0;
    return fetch(url)
      .then(function(r){
        if(!r.ok) throw new Error('HTTP '+r.status);
        return r.json();
      })
      .catch(function(err){
        if(tries>=2) throw err;
        return new Promise(function(res){ setTimeout(res, 500*(tries+1)); })
          .then(function(){ return getJSON(url,tries+1); });
      });
  }
  function loadFull(i){
    if(_cache[i]) return Promise.resolve(_cache[i]);
    return getJSON(BASE+'full/'+DAY+'/'+i+'.json')
      .then(function(j){
        if(!j||typeof j.c!=='string'||!j.c) throw new Error('empty');
        _cache[i]=j.c; return j.c;
      });
  }
  function fill(body,text){
    body.innerHTML='';
    String(text||'').split(/\n+/).forEach(function(t){
      t=t.trim(); if(!t) return;
      var el=document.createElement('p'); el.textContent=t; body.appendChild(el);
    });
  }
  document.addEventListener('click',function(e){
    var m=e.target.closest('.more[data-i]'); if(!m) return;
    var card=m.closest('.card'), body=card.querySelector('.body'), i=+m.dataset.i;
    // 收起：把正文换回摘要。
    // 注意不能只靠 CSS —— 列表页的 .body.plain 为了不被裁剪设了 max-height:none，
    // 去掉 .open 不会收起来，必须把内容换回去，否则点了完全没反应。
    if(card.classList.contains('open')){
      card.classList.remove('open');
      m.textContent='展开全文';
      if(card._sum!=null) body.innerHTML=card._sum;
      return;
    }
    // 已经取过全文：直接从内存换回来，不再走网络
    if(card._full!=null){
      body.innerHTML=card._full;
      card.classList.add('open');
      m.textContent='收起全文';
      return;
    }
    m.style.borderColor=''; m.style.color=''; m.textContent='加载中…';
    loadFull(i).then(function(text){
      card._sum=body.innerHTML;     // 先把摘要存下来，收起时还原
      fill(body,text);
      card._full=body.innerHTML;    // 全文也存一份，二次展开不再请求
      card.classList.add('open');
      m.textContent='收起全文';
      var t=card.querySelector('h4');
      card.dataset.text=((t?t.textContent:'')+' '+text).toLowerCase();
    }).catch(function(err){
      m.style.borderColor='rgba(224,74,74,.6)';
      m.style.color='#e04a4a';
      m.textContent='正文没取到，点此重试';
      // 兜底：至少让用户能跳到原文，别彻底堵死
      var link=card.querySelector('h4 a');
      if(link&&!card.querySelector('.fallback')){
        var fb=document.createElement('a');
        fb.className='fallback';
        fb.href=link.href; fb.target='_blank'; fb.rel='noopener';
        fb.textContent='→ 直接看原文';
        fb.style.cssText='display:inline-block;margin-left:10px;font-size:12.5px;color:var(--fg3)';
        m.parentNode.insertBefore(fb, m.nextSibling);
      }
      if(!navigator.onLine) m.textContent='没有网络，点此重试';
      card.dataset.err=(err&&err.message)||'';
    });
  });
})();
"""


def esc(s):
    return (s or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def para_html(text):
    parts = [p.strip() for p in re.split(r"\n+", text or "") if p.strip()]
    if not parts:
        return ""
    return "".join(f"<p>{esc(p)}</p>" for p in parts)


def time_short(published):
    if not published:
        return ""
    m = re.search(r"(\d{4})-(\d{2})-(\d{2})[ T](\d{2}:\d{2})", published)
    if m:
        return f"{m.group(2)}/{m.group(3)} {m.group(4)}"
    m = re.search(r"(\d{4})-(\d{2})-(\d{2})", published)
    return m.group(0)[5:] if m else published[:16]




def magazine_banner(data_dir, base=""):
    path = os.path.join(data_dir, "magazine.json")
    if not os.path.exists(path):
        return ""
    try:
        with open(path, encoding="utf-8") as f:
            m = json.load(f)
    except Exception:
        return ""
    if not m.get("articles"):
        return ""
    first = m["articles"][0]["title"]
    return f'''<a href="{base}magazine.html" style="display:flex;gap:12px;align-items:center;margin-top:12px;padding:13px 16px;border-radius:var(--radius);background:linear-gradient(120deg,rgba(138,28,28,.22),rgba(212,165,74,.10));border:1px solid var(--line);text-decoration:none">
  <span style="font-size:20px">▦</span>
  <span style="flex:1;font-size:13px;color:var(--fg2);line-height:1.5">《财经》杂志 <b style="color:var(--gold2)">{esc(m.get("issue",""))}</b> 已更新 · {m["total"]} 篇<br><span style="color:var(--fg3);font-size:12px">本期主打：{esc(first[:32])}</span></span>
  <span style="color:var(--gold);font-size:12px">进入 →</span>
</a>'''

def snippet(text, limit=104):
    """截一段开头做摘要，尽量在句末断开，不留半句话。"""
    t = re.sub(r"\s+", " ", (text or "")).strip()
    if len(t) <= limit:
        return t
    cut = t[:limit]
    for sep in ("。", "！", "？", ". ", "；", "，", " "):
        i = cut.rfind(sep)
        if i >= limit * 0.55:
            return cut[:i + len(sep)].rstrip()
    return cut.rstrip() + "…"


def render_card(a, idx):
    """列表只放标题 + 摘要，全文由 JS 点开时再取 data/{date}.json。

    这一改动把首页从 296KB 压到 ~60KB，首屏不必等 72 篇全文下载完。
    """
    color = SOURCE_COLOR.get(a["source_id"], "#666")
    is_full = bool(a.get("fulltext")) and (a.get("chars") or 0) > 300
    badge = '<span class="pw">付费墙</span>' if a.get("paywalled") else ""
    link = (f'<a href="{esc(a["url"])}" target="_blank" rel="noopener">{esc(a["title"])}</a>'
            if a.get("url") else esc(a["title"]))
    if is_full:
        more = f'<span class="more" data-i="{idx}">展开全文</span>'
        text = snippet(a.get("content", ""))
    else:
        more = (f'<a class="more" href="{esc(a["url"])}" target="_blank" rel="noopener">阅读原文 →</a>'
                if a.get("url") else "")
        text = a.get("content", "")
    search_key = esc((a["title"] + " " + (a.get("content") or "")[:160]).lower())
    return f"""<article class="card" data-cat="{a['category']}" data-i="{idx}" data-text="{search_key}">
  <div class="card-t">
    <span class="src" style="background:{color}">{esc(a['source'])}</span>
    <span class="ch">{esc(a.get('channel',''))}</span>{badge}
    <span class="tm">{time_short(a.get('published',''))}</span>
  </div>
  <h4>{link}</h4>
  <div class="body plain">{para_html(text)}</div>
  {more}
</article>"""


def load_highlights(data_dir):
    """人工精选的机构观点。

    这是整个站点里唯一需要手写的数据文件：自动采集只能拿到媒体稿，
    但研报要点、策略观点这类内容得人来挑。放在 data/highlights.json，
    prune() 只清理 YYYY-MM-DD.json，不会碰它。
    """
    path = os.path.join(data_dir, "highlights.json")
    if not os.path.exists(path):
        return []
    try:
        with open(path, encoding="utf-8") as f:
            items = json.load(f)
    except Exception as exc:  # noqa: BLE001
        print(f"· highlights.json 解析失败，本期跳过机构观点：{exc}")
        return []
    if not isinstance(items, list):
        return []
    clean = [it for it in items
             if isinstance(it, dict) and it.get("title") and it.get("points")]
    clean.sort(key=lambda x: x.get("date", ""), reverse=True)
    return clean


def render_highlights(items, keep=6):
    """渲染置顶的机构观点板块。没有内容就整块不出现，不留空壳。"""
    if not items:
        return ""
    cards = []
    for it in items[:keep]:
        pts = "".join(f"<li>{esc(p)}</li>" for p in (it.get("points") or [])[:5])
        link = (f'<a class="hl-link" href="{esc(it["url"])}" target="_blank" '
                f'rel="noopener">看原文 →</a>' if it.get("url") else "")
        cards.append(f"""<details class="hl">
  <summary>
    <span class="hl-t"><span class="hl-org">{esc(it.get('org', ''))}</span>
      <span class="hl-date">{esc(it.get('date', ''))}</span></span>
    <span class="hl-tt">{esc(it['title'])}</span>
  </summary>
  <ul class="hl-pts">{pts}</ul>
  {link}
</details>""")
    return f"""<section class="hlsec">
  <div class="cat-h"><span class="ic">◎</span>
    <h3>机构观点</h3><span class="n">{len(items[:keep])}</span></div>
  {''.join(cards)}
</section>"""


def build_page(payload, all_dates, active="today", base="", banner="", build_id="", health=None,
               highlights=None):
    health = health or {}
    stale = bool(health.get("stale"))
    stale_html = ""
    if stale and active == "today":
        stale_html = (
            '<div style="margin:16px 0 0;padding:12px 16px;border-radius:12px;'
            'background:rgba(224,74,74,.12);border:1px solid rgba(224,74,74,.45);'
            'color:#e04a4a;font-size:13.5px;line-height:1.6">'
            f'⚠ 本期可能不是最新：最新文章 {esc(health.get("latest_published") or "无")}，'
            f'今日新文 {health.get("fresh_today", 0)} 条。采集任务可能失败或延迟。</div>'
        )
    # 机构观点只挂在首页：往期页是定稿归档，不该跟着首页一起变
    hl_html = render_highlights(highlights or [])

    arts = payload["articles"]
    cats = []
    for a in arts:
        if a["category"] not in [c[0] for c in cats]:
            cats.append((a["category"], a["category_label"]))

    # 今日速览：每分类头 1 条，最多 6 条
    brief_items, used = [], set()
    for key, label in cats:
        for a in arts:
            if a["category"] == key and key not in used and (a.get("chars") or 0) > 60:
                used.add(key)
                brief_items.append((label, a))
                break
    brief_html = "".join(
        f'<li><b style="color:var(--fg)">{esc(l)}</b> · {esc(a["title"])}</li>'
        for l, a in brief_items[:7]
    )

    chips = '<button class="chip on" data-cat="all">全部</button>' + "".join(
        f'<button class="chip" data-cat="{k}">{esc(v)}</button>' for k, v in cats
    )

    idx_of = {id(a): i for i, a in enumerate(arts)}
    sections = []
    for key, label in cats:
        group = [a for a in arts if a["category"] == key]
        sections.append(f"""<section class="cat" id="cat-{key}">
  <div class="cat-h"><span class="ic">{CATEGORY_ICON.get(key,'▪')}</span>
    <h3>{esc(label)}</h3><span class="n">{len(group)}</span></div>
  {''.join(render_card(a, idx_of[id(a)]) for a in group)}
</section>""")

    stats = payload.get("per_source_names") or payload.get("per_source", {})
    src_stat = " · ".join(f"{k} {v}" for k, v in stats.items())
    total_chars = sum(a.get("chars", 0) for a in arts)
    date_cn = payload["date"]
    gen = payload.get("generated_at", "")[:16]

    nav = f"""<nav class="nav">
  <a href="{base}index.html" class="{'on' if active=='today' else ''}"><b>▤</b>今日</a>
  <a href="#cat-macro"><b>◈</b>分类</a>
  <a href="#q" onclick="document.getElementById('q').focus()"><b>⌕</b>搜索</a>
  <a href="{base}magazine.html"><b>▦</b>杂志</a>
  <a href="{base}archive.html"><b>☰</b>往期</a>
</nav>"""

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover,maximum-scale=5">
<title>财经日报 {date_cn}</title>
<meta name="theme-color" content="#0e1116">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-status-bar-style" content="black-translucent">
<meta http-equiv="Cache-Control" content="no-cache, no-store, must-revalidate">
<meta http-equiv="Pragma" content="no-cache">
<meta name="build-id" content="{build_id}">
<link rel="manifest" href="{base}manifest.webmanifest">
<link rel="apple-touch-icon" href="{base}icons/icon-192.png">
<style>{CSS}</style>
</head>
<body>
<div class="wrap">
<header>
  <div class="brand"><h1>财经日报</h1><span class="en">Daily Briefing</span></div>
  <div class="meta">
    <span><b>{date_cn}</b></span>
    <span class="live"><i></i>已更新 {gen[11:]}</span>
    <span><b>{len(arts)}</b> 篇</span>
    <span><b>{total_chars//1000}k</b> 字</span>
    <button id="fd-reload" title="强制拉取最新" style="margin-left:auto;border:1px solid var(--line);background:transparent;color:var(--fg2);border-radius:999px;padding:3px 10px;font-size:12px;line-height:1.6;cursor:pointer;-webkit-appearance:none">⟳ 刷新</button>
  </div>
</header>
{stale_html}

<div class="brief">
  <h2>Today's Focus · 今日速览</h2>
  <ul>{brief_html}</ul>
</div>
{banner}
{hl_html}
<div class="toolbar">
  <input id="q" class="search" type="search" placeholder="搜索标题或正文关键词…" autocomplete="off">
  <div class="chips">{chips}</div>
</div>

{''.join(sections)}

<footer>
  数据来源：{esc(src_stat)}<br>
  国内三家（证券时报 / 中国证券报 / 第一财经）为正文全文；Reuters、FT、经济学人经 RSS 代理获取标题与摘要，原文需订阅或访问原站。<br>
  生成于 {esc(payload.get('generated_at',''))} · 内容版权归原媒体所有。
</footer>
</div>
{nav}
<script>{JS.replace('__DAY__', payload["date"]).replace('__BASE__', base)}</script>
<script>{UPDATE_JS.replace('__BUILD_ID__', build_id).replace('__BASE__', base)}</script>
</body>
</html>"""


def build_archive(payloads, out_dir):
    rows = []
    for p in sorted(payloads, key=lambda x: x["date"], reverse=True):
        rows.append(f"""<a class="card" href="daily/{p['date']}.html" style="display:block;text-decoration:none">
  <div class="card-t"><span class="src" style="background:var(--gold)">{p['date']}</span>
    <span class="tm">{p['total']} 篇</span></div>
  <h4 style="margin:0">{esc(p['articles'][0]['title'] if p['articles'] else '（无内容）')}</h4>
</a>""")
    nav = """<nav class="nav">
  <a href="index.html"><b>▤</b>今日</a><a href="#"><b>◈</b>分类</a>
  <a href="index.html#q"><b>⌕</b>搜索</a><a href="magazine.html"><b>▦</b>杂志</a><a href="archive.html" class="on"><b>☰</b>往期</a></nav>"""
    return f"""<!DOCTYPE html><html lang="zh-CN"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>往期归档</title><meta name="theme-color" content="#0e1116">
<link rel="manifest" href="manifest.webmanifest"><style>{CSS}</style></head><body>
<div class="wrap"><header><div class="brand"><h1>往期归档</h1><span class="en">Archive</span></div>
<div class="meta"><span>共 <b>{len(payloads)}</b> 期</span></div></header>
<div style="margin-top:20px">{''.join(rows)}</div>
<footer>点击任意一期查看当日完整日报。</footer></div>{nav}</body></html>"""


MANIFEST = {
    "name": "财经日报 Daily Briefing",
    "short_name": "财经日报",
    "description": "证券时报 · 中国证券报 · 第一财经 · Reuters · FT · 经济学人 每日资讯汇总",
    "start_url": "./index.html",
    "scope": "./",
    "display": "standalone",
    "orientation": "portrait",
    "background_color": "#0e1116",
    "theme_color": "#0e1116",
    "lang": "zh-CN",
    "icons": [
        {"src": "icons/icon-192.png", "sizes": "192x192", "type": "image/png", "purpose": "any"},
        {"src": "icons/icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "any"},
        {"src": "icons/icon-maskable-512.png", "sizes": "512x512", "type": "image/png", "purpose": "maskable"},
    ],
}

SW = r"""
// 每次构建 BUILD 都变，浏览器据此发现 SW 更新。
const BUILD = '__BUILD_ID__';
const CACHE = 'fd-static-' + BUILD;
const ASSETS = ['./manifest.webmanifest', './icons/icon-192.png', './icons/icon-512.png'];

self.addEventListener('install', e => {
  e.waitUntil(
    caches.open(CACHE).then(c => c.addAll(ASSETS)).catch(() => {}).then(() => self.skipWaiting())
  );
});

self.addEventListener('activate', e => {
  e.waitUntil(
    caches.keys()
      .then(ks => Promise.all(ks.map(k => (k === CACHE ? null : caches.delete(k)))))
      .then(() => self.clients.claim())
  );
});

// 关键取舍：文档（HTML/JSON）一律直连网络，命中缓存就算输。
// 上一版是“网络 3.5 秒超时就回退缓存”，手机网络一慢就把昨天的页面端出来，
// 正是“明明更新了却看到旧内容”的元凶。现在断网时给一张离线页，绝不假装成功。
const OFFLINE = '<!doctype html><meta charset="utf-8">'
  + '<meta name="viewport" content="width=device-width,initial-scale=1">'
  + '<title>离线</title>'
  + '<body style="margin:0;font:16px/1.7 -apple-system,BlinkMacSystemFont,sans-serif;'
  + 'background:#0e1116;color:#e6e8eb;padding:64px 24px;text-align:center">'
  + '<p style="font-size:19px;font-weight:600;margin:0 0 10px">网络没通</p>'
  + '<p style="color:#8b93a1;font-size:14px;margin:0">拿不到最新一期，也不会给你看旧内容。<br>'
  + '检查网络后点下面重试。</p>'
  + '<p style="margin-top:32px"><a href="./index.html" style="display:inline-block;'
  + 'padding:13px 30px;border-radius:999px;background:#d4a54a;color:#0e1116;'
  + 'text-decoration:none;font-weight:600">重试</a></p>';

self.addEventListener('fetch', e => {
  const req = e.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);
  if (url.origin !== location.origin) return;

  // 文档只认网络，失败给离线页，绝不假装成功（这是“看到旧内容”的病根）
  const isDoc = req.mode === 'navigate' || /\.(html|webmanifest)$/.test(url.pathname);
  if (isDoc) {
    e.respondWith(
      fetch(req, { cache: 'no-store' }).catch(
        () => new Response(OFFLINE, { status: 200, headers: { 'Content-Type': 'text/html; charset=utf-8' } })
      )
    );
    return;
  }

  // 图标不会变旧，缓存优先
  if (/\/icons\//.test(url.pathname)) {
    e.respondWith(
      caches.match(req).then(hit => hit || fetch(req).then(res => {
        if (res && res.ok) {
          const copy = res.clone();
          caches.open(CACHE).then(c => c.put(req, copy)).catch(() => {});
        }
        return res;
      }).catch(() => Response.error()))
    );
    return;
  }

  // 其余（正文 JSON 等）：网络优先，失败退回缓存，再失败给真正的错误。
  // 以前 .json 被当成文档处理，断网时返回的是 HTML，前端 JSON.parse 直接炸，
  // 表现为“点了没反应/加载失败”，而且完全没有重试余地。
  e.respondWith(
    fetch(req).then(res => {
      if (res && res.ok) {
        const copy = res.clone();
        caches.open(CACHE).then(c => c.put(req, copy)).catch(() => {});
      }
      return res;
    }).catch(() => caches.match(req).then(hit => hit || new Response('{}', {
      status: 504,
      headers: { 'Content-Type': 'application/json; charset=utf-8' }
    })))
  );
});
"""


# 页面内的“版本哨兵”：即使 HTML 被浏览器/运营商缓存住，
# 这段脚本也会带时间戳去拉 health.json，发现 build_id 变了就提示刷新。
UPDATE_JS = r"""
(function(){
  var BID = "__BUILD_ID__", BASE = "__BASE__";
  var params = new URLSearchParams(location.search);
  // 已经带着版本参数来过一次，就不再自动跳，避免网络抖动时反复刷新
  var tried = params.get('v');

  var bar = document.createElement('div');
  bar.style.cssText = 'position:fixed;left:50%;transform:translateX(-50%);'
    + 'bottom:calc(72px + env(safe-area-inset-bottom));z-index:99;display:none;'
    + 'align-items:center;gap:10px;padding:10px 8px 10px 18px;border-radius:999px;'
    + 'background:#d4a54a;color:#0e1116;font-size:14px;font-weight:700;'
    + 'box-shadow:0 8px 28px rgba(0,0,0,.4);white-space:nowrap';
  bar.innerHTML = '<span>有新内容</span>'
    + '<button style="border:0;border-radius:999px;padding:6px 14px;font-size:13px;'
    + 'font-weight:700;background:#0e1116;color:#f0c674">刷新</button>';
  document.body.appendChild(bar);

  function hardReload(){
    if (window.caches && caches.keys) {
      caches.keys().then(function(ks){ ks.forEach(function(k){ caches.delete(k); }); });
    }
    var u = new URL(location.href);
    u.searchParams.set('v', Date.now());
    location.replace(u.toString());
  }
  bar.querySelector('button').addEventListener('click', hardReload);

  var btn = document.getElementById('fd-reload');
  if (btn) btn.addEventListener('click', hardReload);

  // 页面上的日期和服务端给的日期对不上，就明说，别让人以为是最新的
  function staleCheck(j){
    try{
      if (document.getElementById('fd-stale')) return;
      var tz = 'Asia/Shanghai';
      var today = new Date().toLocaleDateString('sv-SE', { timeZone: tz });
      var hh = parseInt(new Date().toLocaleTimeString('en-GB', { timeZone: tz, hour12: false }), 10);
      if (!j.date || j.date >= today || hh < 9) return;
      var d = document.createElement('div');
      d.id = 'fd-stale';
      d.style.cssText = 'margin:14px 0 0;padding:11px 14px;border-radius:12px;'
        + 'background:rgba(224,74,74,.12);border:1px solid rgba(224,74,74,.45);'
        + 'color:#e04a4a;font-size:13px;line-height:1.6';
      d.textContent = '这份是 ' + j.date + ' 的数据，今天（' + today + '）的还没生成。采集任务可能已经停了。';
      var hd = document.querySelector('header');
      if (hd && hd.parentNode) hd.parentNode.insertBefore(d, hd.nextSibling);
    }catch(e){}
  }

  var busy = false;
  function check(){
    if (busy) return;
    busy = true;
    fetch(BASE + 'health.json?ts=' + Date.now(), { cache: 'no-store' })
      .then(function(r){ return r.json(); })
      .then(function(j){
        if (!j) return;
        staleCheck(j);
        if (!j.build_id || j.build_id === BID) return;
        // 页面比服务端旧：先自动带版本参数重载一次，多数情况直接就拿到新版了
        if (!tried) {
          var u = new URL(location.href);
          u.searchParams.set('v', j.build_id);
          location.replace(u.toString());
          return;
        }
        bar.style.display = 'flex';
      })
      .catch(function(){})
      .then(function(){ busy = false; });
  }
  document.addEventListener('visibilitychange', function(){
    if (!document.hidden) check();
  });
  window.addEventListener('pageshow', function(ev){
    if (ev.persisted) check();
  });
  setInterval(check, 120000);
  check();

  if ('serviceWorker' in navigator) {
    navigator.serviceWorker.register(BASE + 'sw.js').then(function(reg){
      reg.update().catch(function(){});
    }).catch(function(){});
  }
})();
"""



def snake(a):
    return f"{a['source']} · {a['channel']}"


# 历史保留天数。docs/daily/*.html 每期约 280KB，不设上限一年能撑到 250MB，
# GitHub Pages 有 1GB 硬限制，所以保留窗口内的一律清掉。
KEEP_DAYS = int(os.environ.get("FINANCE_DAILY_KEEP_DAYS", "90"))


def prune(data_dir, out_dir):
    """清理冗余产物。都是“能重新生成”或“没有任何代码读取”的东西：

    · data/archive.jsonl —— 每次运行全量 append，一天两份，且 build 从不读它
    · md/                —— 曾经生成的 Markdown 副本，页面里没有任何入口
    · 超过 KEEP_DAYS 的 daily/*.html 与 data/*.json
    """
    removed = []

    legacy = os.path.join(data_dir, "archive.jsonl")
    if os.path.exists(legacy):
        os.remove(legacy)
        removed.append("data/archive.jsonl")

    md_dir = os.path.join(out_dir, "md")
    if os.path.isdir(md_dir):
        shutil.rmtree(md_dir, ignore_errors=True)
        removed.append("md/")

    cutoff = (now() - timedelta(days=KEEP_DAYS)).strftime("%Y-%m-%d")
    for sub, suffix in (("data", ".json"), ("daily", ".html")):
        folder = os.path.join(out_dir, sub)
        if not os.path.isdir(folder):
            continue
        for name in os.listdir(folder):
            m = re.match(r"^(\d{4}-\d{2}-\d{2})" + re.escape(suffix) + r"$", name)
            if m and m.group(1) < cutoff:
                try:
                    os.remove(os.path.join(folder, name))
                    removed.append(f"{sub}/{name}")
                except OSError:
                    pass

    full_root = os.path.join(out_dir, "full")
    if os.path.isdir(full_root):
        for name in os.listdir(full_root):
            if re.match(r"^\d{4}-\d{2}-\d{2}$", name) and name < cutoff:
                shutil.rmtree(os.path.join(full_root, name), ignore_errors=True)
                removed.append(f"full/{name}/")

    if removed:
        print(f"· 清理冗余 {len(removed)} 项：{', '.join(removed[:6])}"
              + (" …" if len(removed) > 6 else ""))
    return removed


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="/workspace/finance-daily/data")
    ap.add_argument("--out", default="/workspace/finance-daily")
    args = ap.parse_args()

    os.makedirs(os.path.join(args.out, "daily"), exist_ok=True)
    os.makedirs(os.path.join(args.out, "icons"), exist_ok=True)

    prune(args.data, args.out)

    payloads = []
    for fn in sorted(os.listdir(args.data)):
        if re.match(r"^\d{4}-\d{2}-\d{2}\.json$", fn):
            with open(os.path.join(args.data, fn), encoding="utf-8") as f:
                payloads.append(json.load(f))
    if not payloads:
        raise SystemExit("没有找到任何采集数据，请先运行 fetch.py")

    # 兜底：历史 JSON 里可能残留未归一化的 RFC822 日期（carry_over 会原样继承），
    # 渲染前统一转成 YYYY-MM-DD HH:MM，否则排序和“是否陈旧”的判断都会错。
    for _p in payloads:
        _p["generated_at"] = norm_stamp(_p.get("generated_at"))
        for _a in _p.get("articles") or []:
            _a["published"] = norm_pubdate(_a.get("published"))

    latest = max(payloads, key=lambda p: p["date"])

    # ---- 健康度：判断这一期到底是不是“今天的新内容” ----
    today = now().strftime("%Y-%m-%d")
    latest_pub = max((a.get("published") or "" for a in latest.get("articles") or []),
                     default="")
    fresh_today = sum(1 for a in latest.get("articles") or []
                      if (a.get("published") or "").startswith(today))
    hour = now().hour
    # 北京 09:00 之后，最新文章还不是今天的，或今日新文少于 5 条 → 判定数据陈旧
    stale = bool(latest["date"] != today
                 or (hour >= 9 and not latest_pub.startswith(today))
                 or (hour >= 9 and fresh_today < 5))

    build_id = hashlib.sha1(
        (latest.get("generated_at", "") + str(latest["total"]) + latest_pub).encode()
    ).hexdigest()[:12]

    health = {
        "build_id": build_id,
        "date": latest["date"],
        "generated_at": latest.get("generated_at", ""),
        "latest_published": latest_pub,
        "fresh_today": fresh_today,
        "total": latest["total"],
        "stale": stale,
        "per_source": latest.get("per_source", {}),
        "checked_at": now().strftime("%Y-%m-%d %H:%M:%S %z"),
    }

    dates = [x["date"] for x in payloads]
    changed = 0

    # ---- 每篇全文独立成一个小文件（约 3KB）----
    # 点“展开全文”只拉这一篇，不再拉当天 229KB 的整包。
    # 手机上大包一次抖动就整次失败，小包重试的成本几乎为零。
    full_root = os.path.join(args.out, "full")
    for p in payloads:
        day_dir = os.path.join(full_root, p["date"])
        if p["date"] != latest["date"] and os.path.isdir(day_dir):
            continue      # 往期内容定稿后不再变动，生成过一次就不再碰
        os.makedirs(day_dir, exist_ok=True)
        for i, a in enumerate(p["articles"]):
            write_if_changed(os.path.join(day_dir, f"{i}.json"),
                             json.dumps({"c": a.get("content") or ""}, ensure_ascii=False))

    # 每日独立页（内容没变就不重写，避免每次构建把全部历史页刷一遍）
    for p in payloads:
        html = build_page(p, dates, base="../", banner=magazine_banner(args.data, "../"),
                          build_id=build_id, health=health)
        changed += write_if_changed(os.path.join(args.out, "daily", f"{p['date']}.html"), html)

    # 首页 = 最新一期（相对路径修正：daily 页里的资源路径是 ../）
    index_html = build_page(latest, dates, banner=magazine_banner(args.data),
                            build_id=build_id, health=health,
                            highlights=load_highlights(args.data))
    changed += write_if_changed(os.path.join(args.out, "index.html"), index_html)
    changed += write_if_changed(os.path.join(args.out, "archive.html"),
                                build_archive(payloads, args.out))

    changed += write_if_changed(os.path.join(args.out, "manifest.webmanifest"),
                                json.dumps(MANIFEST, ensure_ascii=False, indent=1))
    changed += write_if_changed(os.path.join(args.out, "sw.js"),
                                SW.replace("__BUILD_ID__", build_id))
    changed += write_if_changed(os.path.join(args.out, "health.json"),
                                json.dumps(health, ensure_ascii=False, indent=1))

    print(f"✓ 生成 {len(payloads)} 期日报 → {args.out}（{changed} 个文件有变化）")
    print(f"✓ 最新：{latest['date']}，{latest['total']} 篇，最新文章 {latest_pub or '无'}")
    print(f"✓ build_id={build_id} stale={stale}")
    if stale:
        print("⚠ 数据陈旧：最新文章不是今天的，页面已显示提示条", flush=True)


if __name__ == "__main__":
    main()
