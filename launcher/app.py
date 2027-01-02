"""Friendly WebView launcher for non-technical users."""

import base64
import json
import os
import socket
import subprocess
import sys
import threading
import time
import traceback
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import webview

from touken.diagnostics import create_diagnostic_bundle
from touken.emulator_discovery import auto_configure_emulator, configure_mumu_from_folder
from touken.data_relocation import (
    cleanup_previous_data,
    pending_relocation_cleanup,
    relocate_user_data,
    suggested_data_root,
)
from touken.runtime_paths import DATA_ROOT, LOG_DIR, UPDATES_DIR, ensure_runtime_data
from touken import resource_pack
from . import resource_update
from .health import has_blocker, run_checks
from .update_apply import consume_result, prepare_apply
from .updater import UpdateError, download_installer, select_update
from .version import CURRENT_VERSION


HTML = r"""
<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<style>
*{box-sizing:border-box}
body{--ink:#203551;--paper:#faf4de;margin:0;color:var(--ink);background:#ebe4cf;font:18px pix, sans-serif;display:grid;grid-template-rows:auto 1fr auto;min-height:100svh}
button{cursor:pointer;background:none;border:0;color:inherit;font:inherit;padding:0}
button:focus-visible{outline:3px dashed #b6532e;outline-offset:6px}
header,footer,.row,.logo,.lamp,nav,.cap,.tag,aside{display:flex;align-items:center}
header,footer{padding:0 4%;justify-content:space-between}
header{height:84px;border-bottom:3px solid var(--ink);box-shadow:inset 0 -3px #fff9e7}
.logo{gap:15px}
.logo svg{width:200px;filter:drop-shadow(0 3px #fff8dd)}
small{font:16px pix;color:#626876}
.lamp{gap:10px}
.lamp:before{content:'';width:10px;height:10px;background:#73b680;box-shadow:0 0 0 2px var(--ink),inset 2px 2px #bbe29b}
main{background:radial-gradient(#dcd5bd 0.8px,transparent 1.1px) 0 0/8px 8px,var(--paper);display:flex;flex-direction:column;align-items:center;justify-content:center;padding:28px 0 24px;gap:26px}
h1{font:24px pix;margin:0;letter-spacing:3px;display:flex;align-items:center;gap:18px}
h1:before,h1:after{content:'';width:80px;height:6px;border-block:2px solid #baad91}
.row{justify-content:center;gap:clamp(36px,7vw,94px);margin:52px 0 15px;width:100%}
.game{position:relative;--shell:#ffca6c;--edge:#b87537;--light:#fff0ac;--label:#90372e;width:min(35vw,340px);transition:transform .18s}
.game.jp{--shell:#9cb6df;--edge:#5973a1;--light:#d1e7ff;--label:#283e73}
.game.on{transform:translateY(-12px)}
.pet{position:absolute;bottom:calc(100% - 20px);width:72px;right:12%;filter:drop-shadow(0 -2px var(--ink)) drop-shadow(2px 0 var(--ink)) drop-shadow(-2px 0 var(--ink));transition:transform .22s;transform:translateY(62px)}
.on .pet{transform:none}
.shell{display:block;position:relative;border:3px solid var(--ink);border-radius:10px 10px 5px 5px;background:var(--shell);box-shadow:inset 4px 4px var(--light),inset -5px -6px var(--edge),0 7px var(--ink),0 14px #20355122;padding:0 7% 0}
.cap{height:47px;justify-content:center;gap:5%;margin:0 -6%}
.cap:before,.cap:after{content:'';height:21px;flex:1;background:repeating-linear-gradient(transparent 0 2px,var(--edge) 2px 4px,var(--light) 4px 6px,transparent 6px 8px)}
.cap b{font:18px pix, sans-serif;letter-spacing:2px;color:var(--ink);text-shadow:1px 1px var(--light);opacity:.78}
.sticker{display:block;overflow:hidden;border:3px solid var(--ink);box-shadow:0 3px var(--light),0 -3px var(--edge);border-radius:6px;background:var(--label)}
.art{display:block;width:100%;aspect-ratio:2;object-fit:cover;image-rendering:pixelated}
.tag{height:64px;color:#fff6d9;justify-content:space-between;padding:0 6%;border-top:3px solid var(--ink);font-size:clamp(21px,2.7vw,30px);letter-spacing:1px}
.tag i{border:2px solid currentColor;font:20px pix;padding:1px 7px}
.base{height:54px;display:flex;align-items:center;justify-content:space-between}
.base:before,.base:after{content:'';border:2px solid var(--ink);width:9px;height:9px;border-radius:50%;box-shadow:0 2px var(--light);background:linear-gradient(135deg,#f0e8c9 40%,var(--ink) 41% 58%,#bebba8 59%)}
.base i{align-self:end;width:62%;height:26px;background:repeating-linear-gradient(90deg,#e3a740 0 8px,#ffe797 8px 10px,#263242 10px 14px);border:5px solid var(--ink);border-bottom:0;box-shadow:0 -3px var(--edge)}
.on .shell:before,.on .shell:after{content:'';position:absolute;top:42%;width:20px;height:34px;background:var(--ink);clip-path:polygon(0 0,25% 0,25% 15%,50% 15%,50% 30%,75% 30%,75% 42%,100% 42%,100% 58%,75% 58%,75% 70%,50% 70%,50% 85%,25% 85%,25% 100%,0 100%)}
.on .shell:before{left:-33px}
.on .shell:after{right:-33px;transform:scaleX(-1)}
aside{gap:12px;font-size:17px;margin-top:5px}
kbd{font:16px pix;color:var(--paper);background:var(--ink);padding:4px 8px;box-shadow:0 3px #8d98a1;border-radius:4px}
kbd+ kbd{margin-left:-7px}
footer{height:76px;border-top:3px solid;box-shadow:inset 0 3px #fff9e7}
nav{gap:27px}
nav button{display:flex;gap:9px;align-items:center}
nav svg{width:20px}
nav button:hover,.lamp:hover{text-decoration:underline}
.stripes{width:85px;height:21px;transform:skew(-22deg);background:repeating-linear-gradient(90deg,#283955 0 5px,#fffae8 5px 7px,transparent 7px 13px)}
dialog{background:#fff6df;color:inherit;border:3px solid;box-shadow:5px 5px var(--ink);max-width:90%;width:380px;padding:24px}
dialog::backdrop{background:#13253f66}
@media(min-width:741px) and (max-height:715px){header{height:65px}
footer{height:58px}
main{padding:12px 0;gap:20px}
.game{width:min(35vw,310px)}
}
@media(max-width:740px){.row{flex-direction:column;gap:70px}
.game{width:min(78vw,310px)}
.tag{font-size:24px}
.stripes,.logo small,.hint{display:none}
.logo svg{width:145px}
nav{width:100%;justify-content:space-around;gap:4px;font-size:16px}
nav button{gap:4px}
.lamp{font-size:16px}
header{height:68px}
}
@media(prefers-reduced-motion:reduce){*{transition:none!important}
}

.launcher-icon{width:20px;height:20px;fill:none;stroke:currentColor;stroke-width:1.6;stroke-linejoin:round}
.tool-symbol,.mark{display:inline-flex}
[hidden]{display:none!important}

button:disabled{cursor:not-allowed;opacity:.63}
.lamp:not(.ready):before{background:#f7be52}
.lamp.blocked:before,.error{color:#a23124;background:#ffdfce}
.lamp.blocked:before{background:#d45035}
.warn,.notice{color:#984e16}
.ok{color:#316454}
dialog{width:520px;max-height:88vh;padding:0}
dialog h2{font:22px pix,sans-serif;color:var(--paper);background:var(--ink);margin:0;padding:12px 18px}
dialog h2 button{float:right;padding:0 4px}
#resources{padding:18px;line-height:1.55}
#resources p{font:15px/1.6 sans-serif;margin:8px 0}
#resourceInfo{padding:12px;background:#eee6cd;border-left:4px solid #31705e;white-space:pre-line}
#resources .tools{padding:14px 0 3px}
#resources .tools:has(#resourceApply:not([hidden])) #resourceCheck{background:var(--paper)}
@media(max-width:500px){nav{display:grid;grid-template-columns:1fr 1fr;gap:10px}footer{height:90px}nav button{justify-content:center}}
.tools,.check-list,#details{padding:14px 18px}
.tools{display:flex;gap:10px;flex-wrap:wrap}
.tools button{display:flex;align-items:center;gap:6px;padding:8px 12px;background:#ffdf98;color:var(--ink);border:2px solid;box-shadow:0 3px}
.tools button:hover{background:#ffcb66}
.check-row{display:flex;gap:10px;padding:8px;border-bottom:1px dashed #baad91}
.check-row small{display:block;overflow-wrap:anywhere;font:14px/1.5 sans-serif}
#runbar{max-width:92%;text-align:center}
#status{display:flex;align-items:center;justify-content:center;gap:8px;flex-wrap:wrap;overflow-wrap:anywhere}
#stateCopy{font:15px/1.5 sans-serif}
.blocked{color:#a23124}
.busy .bar{background:#d5cdb7;height:6px;margin-top:8px}
#barFill{background:#31705e;height:100%;width:0}
.launch-progress{display:none}
.launch-progress.show{display:flex;justify-content:center;gap:20px;margin-top:6px;color:#666}
.active,.done{color:#216049;font-weight:bold}
@media(max-width:740px){#runbar{order:-1}
.row{margin-bottom:0}
}
</style></head><body>
<header><div class="logo"><svg aria-label="Takopus" role="img" viewBox="0 0 51 9" fill="currentColor" shape-rendering="crispEdges"></svg><small>v__VERSION__</small></div>
  <button class="lamp" onclick="openDrawer('health')"><span id="lampTitle">正在检查</span> ▾</button>
</header>
<main>
  <h1>选择本丸</h1>
  <div class="row">
    <button class="game cn" id="start" disabled onclick="startApp('automation')" aria-label="打开国服本丸">
      <img alt="" class="pet" src="__PET_URI__">
      <span class="shell">
        <span class="cap"><b>TAKOPUS</b></span>
        <span class="sticker">
          <img class="art" alt="" src="__CN_URI__">
          <span class="tag">国服本丸<i>CN</i></span>
        </span>
        <span class="base"><i></i></span>
      </span>
    </button>
    <button class="game jp" id="startJp" disabled onclick="startApp('jp')" aria-label="打开日服本丸">
      <img alt="" class="pet" src="__PET_URI__">
      <span class="shell">
        <span class="cap"><b>TAKOPUS</b></span>
        <span class="sticker">
          <img class="art" alt="" src="__JP_URI__">
          <span class="tag">日服本丸<i>JP</i></span>
        </span>
        <span class="base"><i></i></span>
      </span>
    </button>
  </div>
  <aside class="hint" hidden><kbd>◀</kbd><kbd>▶</kbd>切换　<kbd>Enter</kbd><span id="hint"></span></aside>
  <div id="runbar" aria-live="polite">
    <div id="status"><span id="stateMark"></span><b id="stateTitle">正在检查</b><span id="stateCopy"></span></div>
    <div class="bar"><div id="barFill"></div></div>
    <div id="launchProgress" class="launch-progress"><span>整理环境</span><span>启动面板</span><span>打开本丸</span></div>
  </div>
</main>
<footer>
  <nav>
    <button data-icon="update" onclick="runTool(update)">检查更新</button>
    <button data-icon="refresh" onclick="openDrawer('resources')">资源更新</button>
    <button data-icon="folder" onclick="openData()">数据目录</button>
    <button data-icon="repair" onclick="openDrawer('tools')">工具箱</button>
  </nav>
  <div class="stripes"></div>
</footer>
<dialog id="drawer" aria-labelledby="drawerTitle">
  <h2><button aria-label="关闭" onclick="drawer.close()">×</button><span id="drawerTitle"></span></h2>
  <section id="health">
    <div id="checks"></div>
    <div id="details"><span id="checksCount"></span></div>
    <div class="tools">
      <button data-icon="refresh" onclick="refresh()">重新检查</button>
      <button data-icon="repair" onclick="runTool(repair)">修复环境</button>
      <button data-icon="monitor" onclick="chooseEmulator(this)">选择模拟器</button>
    </div>
  </section>
  <section id="resources" hidden>
    <b>活动资料 · 刀帐 · 显示头像</b>
    <p>进本丸前更新，保留自选头像和本地设置。</p>
    <div id="resourceInfo" role="status" aria-live="polite"></div>
    <div class="tools">
      <button id="resourceCheck" data-icon="refresh" onclick="resourceAction(false)">检查资源</button>
      <button id="resourceApply" data-icon="update" hidden onclick="resourceAction(true)">下载并启用</button>
    </div>
  </section>
  <section id="tools">
    <div class="tools">
      <button data-icon="refresh" onclick="refresh()">重新检查</button>
      <button data-icon="repair" onclick="runTool(repair)">修复环境</button>
      <button data-icon="move" id="migrateDataButton" onclick="runTool(()=>migrateData(this),this)">迁移数据</button>
      <button data-icon="sweep" id="cleanupDataButton" style="display:none" onclick="cleanupOldData(this)">清理旧副本</button>
      <button data-icon="monitor" onclick="chooseEmulator(this)">选择模拟器</button>
      <button data-icon="report" id="feedbackButton" onclick="exportFeedback(this)">反馈错误</button>
      <button data-icon="external" id="issueButton" style="display:none" onclick="openIssue()">去 Issue</button>
    </div>
  </section>
</dialog>
<script>
const $=s=>document.querySelector(s)
const glyphs=['11111/00100/00100/00100/00100/00100/00100','00000/00000/01110/00001/01111/10001/01111','10000/10000/10001/10010/11100/10010/10001','00000/00000/01110/10001/10001/10001/01110','00000/00000/11110/10001/10001/10001/11110/10000/10000','00000/00000/10001/10001/10001/10001/01111','00000/00000/01111/10000/01110/00001/11110']
$('.logo svg').innerHTML=glyphs.map((g,i)=>g.split('/').map((r,y)=>[...r].map((v,x)=>+v?'<rect x="'+(x+i*6)+'" y="'+y+'" width="1" height="1"/>':'').join('')).join('')).join('')+'<path fill="#c35838" d="M44 2h2V0h2v2h2v2h-2v2h-2V4h-2z"/>'

const games = [...document.querySelectorAll('.game')];
const drawer = $('#drawer');
let selected = 0;
function pick(index){
  selected = index;
  games.forEach((game,i)=>game.classList.toggle('on',i===index));
  $('#hint').textContent = games[index].getAttribute('aria-label');
}
games.forEach((game,i)=>{
  game.onpointerenter = game.onfocus = ()=>pick(i);
});
pick(0);
function openDrawer(section){
  $('#health').hidden = section!=='health';
  $('#tools').hidden = section!=='tools';
  $('#resources').hidden = section!=='resources';
  $('#drawerTitle').textContent = {health:'环境检查',tools:'工具箱',resources:'资源更新'}[section];
  if(section==='resources' && !$('#resourceInfo').textContent) resourceAction(null);
  if(!drawer.open) drawer.showModal();
}
document.addEventListener('keydown',event=>{
  if(drawer.open || games[selected].disabled || event.altKey || event.ctrlKey || event.metaKey) return;
  if(event.key==='ArrowLeft' || event.key==='ArrowRight'){
    event.preventDefault();
    games[1-selected].focus();
  }else if(event.key==='Enter' && (document.activeElement===document.body || games.includes(document.activeElement))){
    event.preventDefault();
    if(!event.repeat) games[selected].click();
  }
});
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
// Small, code-native icons share the panel's rounded 16px line style.
const iconPaths={
 refresh:'M13.5 6A5.5 5.5 0 1 0 13 11M13.5 2v4H9.5',
 repair:'M9.5 2a4 4 0 0 0-4.7 4.7L1.5 10a2.1 2.1 0 0 0 3 3l3.3-3.3A4 4 0 0 0 12.5 5L10 7 8 5z',
 folder:'M1.5 12.5v-9h4l2 2h7v7a1 1 0 0 1-1 1h-11a1 1 0 0 1-1-1ZM1.5 6.5h13',
 move:'M6 13.5H2.5a1 1 0 0 1-1-1v-9h4l2 2h6v2M7 11h7m-3-3 3 3-3 3',
 sweep:'m10.5 1.5-4 6M4 7l5 3-3 4H1.5L2 10zM4 10l-1 3.5M10 13.5h4M12 10.5h2',
 monitor:'M1.5 2.5h13v9h-13zM8 11.5v3M5 14.5h6M4 5.5h3M4 8h5',
 report:'M9.5 1.5h-7v13h11v-9zM9.5 1.5v4h4M8 7.5v3M8 12.5h.01',
 external:'M9 2h5v5M14 2 7 9M6 3H2v11h11v-4',
 update:'M8 11V2m-3 3 3-3 3 3M2 10v4h12v-4',
 check:'m3 8 3.5 3.5L13 4.5',
 close:'m4 4 8 8M12 4l-8 8',
 warn:'M8 3v6M8 12h.01',
 info:'M8 7v5M8 4h.01',
 wait:'M3 8h.01M8 8h.01M13 8h.01',
};
function icon(name){return `<svg class="launcher-icon" viewBox="0 0 16 16" aria-hidden="true" focusable="false"><path d="${iconPaths[name]||iconPaths.info}"/></svg>`}
function setToolLabel(button,label){button.innerHTML=`<span class="tool-symbol" aria-hidden="true">${icon(button.dataset.icon)}</span><span>${esc(label)}</span>`}
document.querySelectorAll('button[data-icon]').forEach(button=>setToolLabel(button,button.textContent));
const stateIcon={error:'close',warn:'warn',info:'info',ok:'check'};
const stateMarkIcon={'×':'close','!':'warn','i':'info','✓':'check','…':'wait'};
document.querySelector('#stateMark').innerHTML=icon('wait');
const issueUrl='https://github.com/qymd-NOT-official/Takopus/issues/new';let feedbackFailures=0;let feedbackResetTimer=0;const feedbackLines={1:'导出失败？问问上天',2:'还失败？去issue骂作者',4:'干嘛不去？',5:'你是不是想骂连错误处理系统都做不好？',6:'噫吁嚱，惶恐滩头说惶恐，零丁洋里叹零丁。',7:'面包店里卖面包，蛋糕店里卖蛋糕。',8:'你还点',9:'？',10:'我没有日志，你也不去issue，你到底想让我怎样'};

function setState(kind,title,copy,mark){
  const busy = kind==='';
  if(busy && drawer.open) drawer.close();
  $('.lamp').className = 'lamp '+kind;
  $('#lampTitle').textContent = kind==='ready'?(warningCount ? `可启动 · ${warningCount} 项提醒` : '准备就绪'):title;
  $('.lamp').classList.toggle('notice',kind==='ready' && warningCount>0);
  $('#status').className = 'status '+kind;
  $('#stateTitle').textContent = title;
  $('#stateCopy').textContent = copy;
  $('#stateMark').innerHTML = icon(stateMarkIcon[mark]||'info');
  $('#runbar').classList.toggle('busy',busy);
  $('#runbar').hidden = kind==='ready' && mark==='✓';
  $('.hint').hidden = !$('#runbar').hidden;
  $('#launchProgress').classList.remove('show');
  games.forEach(game=>game.disabled = busy || !canLaunch);
  document.querySelectorAll('nav button,.lamp').forEach(button=>button.disabled=busy);
  if(busy) setProgress(0);
}
let canLaunch = false;
let warningCount = 0;
function setProgress(ratio){document.querySelector('#barFill').style.width=(Math.max(0,Math.min(1,ratio))*100).toFixed(1)+'%'}
function renderChecks(items){
 const issues=items.filter(x=>x.state==='error'||x.state==='warn');
 document.querySelector('#checks').innerHTML=`<div class="check-list">${items.map(x=>`<div class="check-row ${x.state}"><span class="mark">${icon(stateIcon[x.state]||'info')}</span><div title="${esc(x.label)}：${esc(x.detail)}"><b>${esc(x.label)}</b><small>${esc(x.detail)}</small></div></div>`).join('')}</div>`;
 document.querySelector('#checksCount').textContent=`${items.length} 项 · ${issues.length?issues.length+' 项提醒':'全部通过'}`;
 return issues;
}

async function refresh(){
 canLaunch=false;
 setState('','正在整理启动环境','正在确认程序、面板与模拟器。','…');
 $('#checks').textContent='正在检查…';
 $('#checksCount').textContent='';
 try{
 const data=await pywebview.api.check();if(data.update_result){alert(data.update_result.ok?data.update_result.message:(data.update_result.message+(data.update_result.rolled_back?'\n旧版程序已经恢复。':'')))}const cleanup=document.querySelector('#cleanupDataButton');cleanup.style.display=data.data_cleanup?'flex':'none';cleanup.dataset.token=data.data_cleanup?.token||'';cleanup.dataset.source=data.data_cleanup?.source||'';
 warningCount=renderChecks(data.items).filter(x=>x.state==='warn').length;

 canLaunch=!data.blocked;
 if(data.blocked){
   setState('blocked','还差一步','请打开右上角的环境检查，处理红色项目后重新检查。','×');
   openDrawer('health');
 }else{
   setState('ready','准备就绪','国服和日服可以同时打开。','✓');
 }
 }catch(error){
   setState('blocked','检查失败',String(error),'×');
 }
}
function setLaunchStep(index){const steps=[...document.querySelectorAll('#launchProgress span')];document.querySelector('#launchProgress').classList.add('show');steps.forEach((step,i)=>step.className=i<index?'done':i===index?'active':'')}
async function startApp(mode){
 if(!canLaunch || games[selected].disabled) return;
 setState('','正在打开本丸','','…');setLaunchStep(0);
 const timer=setTimeout(()=>setLaunchStep(1),500);
 const opening=setTimeout(()=>setLaunchStep(2),2000);
 try{
  const result=await pywebview.api.start(mode);
  if(!result.ok){setState('blocked','启动没有完成',result.message,'×');return}
  setState('ready',result.message,'国服和日服可以同时打开。','✓');
 }catch(error){setState('blocked','启动没有完成',String(error),'×')}
 finally{clearTimeout(timer);clearTimeout(opening)}
}
async function runTool(action,button){
  try{await action()}
  catch(error){
    if(button){
      button.disabled=false;
      setToolLabel(button,'迁移数据');
    }
    setState('blocked','操作未完成',String(error),'×');
  }
}
async function repair(){setState('','正在修复环境','麻麻露正在补齐可以自动恢复的项目。','…');const r=await pywebview.api.repair();alert(r.message);await refresh()}
async function resourceAction(apply){
 const check=$('#resourceCheck'), install=$('#resourceApply'), info=$('#resourceInfo');
 if(check.disabled) return;
 check.disabled=true;
 install.hidden=true;
 info.textContent=apply===null?'正在读取本地版本…':apply?'正在下载并校验资源…':'正在检查官方资源…';
 try{
   const r=await (apply===null?pywebview.api.resource_status():apply?pywebview.api.apply_resources():pywebview.api.check_resources());
   info.textContent=r.message;
   install.hidden=!r.available;
 }catch{info.textContent='操作未完成，请重新检查资源。'}
 finally{check.disabled=false}
}
function downloadSize(bytes,total){
 return total<1048576 ? Math.ceil(bytes/1024)+' KB' : (bytes/1048576).toFixed(1)+' MB';
}
async function update(full=false){
 setState('','正在检查更新','正在向 Takopus 的 GitHub 发布页确认最新版。','…');const r=await pywebview.api.check_update(full);
 if(r.update_available&&r.download_ready){
  if(confirm(r.message+'\n\n要现在安全下载到更新暂存区吗？')){
   setState('','正在下载更新','安装包下载后还会校验大小和 SHA-256。','…');setProgress(0);
   const started=await pywebview.api.download_update();
   if(!started.ok){alert(started.message);await refresh();return}
   let d;
   for(;;){
    await new Promise(resolve=>setTimeout(resolve,500));
    d=await pywebview.api.download_progress();
    if(d.total>0){setProgress(d.downloaded/d.total);document.querySelector('#stateCopy').textContent=`已下载 ${downloadSize(d.downloaded,d.total)} / ${downloadSize(d.total,d.total)}，下载后还会校验大小和 SHA-256。`}
    if(!d.active)break;
   }
   d=d.result||{ok:false,message:'下载没有完成，请重试。'};
   alert(d.message);
   if(d.ok&&confirm('更新文件已经校验完成。\n\n要关闭 Takopus 并开始更新吗？增量和轻量更新会在检查通过后重新打开，完整更新会打开安装向导。')){const a=await pywebview.api.apply_update();if(!a.ok)alert(a.message)}
   if(!d.ok&&r.light_update&&confirm('更新包下载未完成。要改用完整安装包吗？'))await update(true)
  }
 }else if(r.update_available&&r.url){if(confirm(r.message+'\n\n暂时无法自动下载，要打开发布页面吗？'))await pywebview.api.open_url(r.url)}else{alert(r.message)}
 await refresh();
}
async function exportFeedback(button){if(button.disabled)return;button.disabled=true;setToolLabel(button,'正在整理…');let r;try{r=await pywebview.api.export_diagnostics()}catch(_){r={ok:false}}if(r.ok){alert(r.message);feedbackFailures=0;document.querySelector('#issueButton').style.display='none';button.disabled=false;setToolLabel(button,'反馈错误');return}feedbackFailures+=1;if(feedbackFailures===3){document.querySelector('#issueButton').style.display='flex'}else if(feedbackFailures>=11){setToolLabel(button,'狐之助已下班');clearTimeout(feedbackResetTimer);feedbackResetTimer=setTimeout(()=>{feedbackFailures=0;button.disabled=false;setToolLabel(button,'反馈错误');document.querySelector('#issueButton').style.display='none'},3000);return}else{alert(feedbackLines[feedbackFailures]||'导出失败')}button.disabled=false;setToolLabel(button,'反馈错误')}
async function openIssue(){await pywebview.api.open_url(issueUrl)}
async function openData(){await pywebview.api.open_data()}
async function chooseEmulator(button){button.disabled=true;const r=await pywebview.api.choose_emulator();if(r.message)alert(r.message);button.disabled=false;if(r.ok)await refresh()}
async function migrateData(button){button.disabled=true;let chosen;try{chosen=await pywebview.api.choose_data_location()}catch(_){chosen={ok:false,message:'没能打开目录选择器'}}if(!chosen.ok){button.disabled=false;if(chosen.message)alert(chosen.message);return}if(!confirm(`Takopus 会先完整复制并校验用户数据，再让下次启动改用：\n\n${chosen.target}\n\n原目录暂时保留，确认新目录可用后可在启动器清理。现在开始吗？`)){button.disabled=false;return}setToolLabel(button,'正在迁移…');setState('','正在迁移数据','麻麻露正在搬运家当，搬完会点一遍数。','…');const r=await pywebview.api.migrate_data(chosen.selected);alert(r.message);button.disabled=false;setToolLabel(button,'迁移数据');await refresh();if(r.ok){alert('请关闭并重新打开 Takopus。新目录通过启动检查后，会出现“清理旧副本”按钮。')}}
async function cleanupOldData(button){const source=button.dataset.source;if(!confirm(`新目录已经通过校验。确定永久删除旧数据副本吗？\n\n${source}\n\n此操作无法撤销。`))return;button.disabled=true;const r=await pywebview.api.cleanup_old_data(button.dataset.token);alert(r.message);if(r.ok){button.style.display='none'}else{button.disabled=false}}
window.addEventListener('pywebviewready',()=>{
  refresh();
  // Load the panel font separately to stay below WebView2's inline HTML limit.
  pywebview.api.launcher_font().then(uri=>new FontFace('pix','url('+uri+')').load())
    .then(font=>document.fonts.add(font)).catch(()=>{});
});
</script></body></html>
"""


class PanelWindowApi:
    def __init__(self, launcher):
        self._launcher = launcher

    def return_to_launcher(self):
        return self._launcher.return_to_launcher()


_CN_PANEL_PORT = 8080
_JP_PANEL_PORT = 18083


def _resource_date(revision):
    utc = datetime.strptime(revision, "%Y%m%d%H%M%S").replace(tzinfo=timezone.utc)
    return utc.astimezone().strftime("%Y-%m-%d %H:%M")


class Api:
    def __init__(self):
        self._pending_update = None
        self._download_state = None
        self._download_thread = None
        self._launcher_window = None
        self._panel_windows = {}
        self._panel_ports = {}
        self._panel_lock = threading.Lock()
        self._prefer_full_update = False
        self._resource_offer = None

    def launcher_font(self):
        return _asset_data_uri("fusion-pixel-12px-proportional-zh_hans.ttf.woff2",
                               "panel/static/fonts", "font/woff2")

    def check(self):
        ensure_runtime_data()
        auto_configure_emulator()
        checks = run_checks()
        cleanup = pending_relocation_cleanup()
        update_result = consume_result()
        if update_result and not update_result.get("ok") and update_result.get("kind") == "light":
            self._prefer_full_update = True
        return {
            "blocked": has_blocker(checks),
            "items": [item.__dict__ for item in checks],
            "update_result": update_result,
            "data_root": str(DATA_ROOT),
            "data_cleanup": ({
                "token": cleanup["token"],
                "source": cleanup["source"],
            } if cleanup else None),
        }

    def start(self, mode="automation"):
        if mode == "ledger":
            return {"ok": False, "message": "独立账房入口已暂停，请启动 Takopus 后打开仓库。"}
        if mode not in ("automation", "jp"):
            return {"ok": False, "message": "没有这个本丸入口。"}
        with self._panel_lock:
            return self._open_panel(mode)

    def _open_panel(self, mode):
        try:
            jp_mode = mode == "jp"
            title = "日服本丸" if jp_mode else "国服本丸"
            window = self._panel_windows.get(mode)
            if window in webview.windows:
                window.restore()
                window.show()
                return {"ok": True, "message": f"{title}已打开"}

            preferred = _JP_PANEL_PORT if jp_mode else _CN_PANEL_PORT
            port = self._panel_ports.get(mode, preferred)
            if jp_mode and _panel_mode(port) != mode and _port_alive(port):
                port = _available_port(preferred)

            current_mode = _panel_mode(port)
            if current_mode != mode:
                if _port_alive(port):
                    return {
                        "ok": False,
                        "message": f"本机端口 {port} 已被其他程序占用，无法打开面板",
                    }
                from maamaru_app import _run_server
                error = {"traceback": ""}

                def run_server():
                    try:
                        _run_server(port=port, jp_mode=jp_mode)
                    except BaseException:
                        error["traceback"] = traceback.format_exc()
                        _write_launcher_log(error["traceback"])

                threading.Thread(target=run_server, daemon=True).start()
                deadline = time.time() + 15
                while (time.time() < deadline
                       and _panel_mode(port) != mode
                       and not error["traceback"]):
                    time.sleep(0.2)
            observed_mode = _panel_mode(port)
            if observed_mode != mode:
                if error["traceback"]:
                    detail = error["traceback"].strip().splitlines()[-1]
                    message = f"面板服务没有成功启动：{detail}\n错误记录：{LOG_DIR / 'launcher.log'}"
                elif observed_mode:
                    message = (
                        f"面板启动成了{_mode_label(observed_mode)}，"
                        f"没有进入{_mode_label(mode)}。请关闭启动器后重试"
                    )
                else:
                    message = "面板服务启动等待超时；本次没有产生错误记录，请关闭启动器后重试"
                return {"ok": False, "message": message}

            self._panel_ports[mode] = port
            url = f"http://127.0.0.1:{port}" + ("/?server=jp" if jp_mode else "")
            self._panel_windows[mode] = webview.create_window(
                f"Takopus — {title}", url, js_api=PanelWindowApi(self),
                width=1280, height=860, min_size=(420, 600), resizable=True)
            return {"ok": True, "message": f"{title}已打开"}
        except Exception as exc:
            _write_launcher_log(traceback.format_exc())
            return {"ok": False, "message": str(exc)}

    def return_to_launcher(self):
        try:
            with self._panel_lock:
                if self._launcher_window in webview.windows:
                    self._launcher_window.restore()
                    self._launcher_window.show()
                else:
                    self._create_launcher_window()
            return {"ok": True, "message": "正在返回启动器"}
        except Exception as exc:
            _write_launcher_log(traceback.format_exc())
            return {"ok": False, "message": str(exc)}

    def _create_launcher_window(self):
        self._launcher_window = webview.create_window(
            "Takopus 启动器", html=_launcher_html(), js_api=self,
            width=1080, height=720, min_size=(860, 660), resizable=True)

    def repair(self):
        try:
            repaired = _repair_runtime_files()
            ensure_runtime_data()
            checks = run_checks()
            runtime = next((item for item in checks if item.key == "runtime"), None)
            if runtime and runtime.state == "error" and not getattr(sys, "frozen", False):
                result = subprocess.run(
                    [sys.executable, "-m", "pip", "install", str(_project_root())],
                    capture_output=True,
                    timeout=300,
                    encoding="utf-8",
                    errors="replace",
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
                if result.returncode == 0:
                    repaired.append("重新安装了缺失的 Python 依赖")
                else:
                    detail = (result.stderr or result.stdout or "未知错误").strip().splitlines()[-1]
                    repaired.append(f"Python 依赖安装失败：{detail}")
                checks = run_checks()

            blockers = [item.detail for item in checks if item.state == "error"]
            warnings = [item.detail for item in checks if item.state == "warn"]
            lines = repaired or ["本地配置和数据目录无需修复"]
            if blockers:
                lines.append("仍需处理：" + "；".join(blockers))
                lines.append("若程序文件缺失，请重新下载最新版启动器。")
            elif warnings:
                lines.append("环境已可启动。提示：" + "；".join(warnings))
            else:
                lines.append("环境已恢复并通过全部检查。")
            return {"ok": not blockers, "message": "\n".join(lines)}
        except Exception as exc:
            _write_launcher_log(traceback.format_exc())
            return {"ok": False, "message": f"修复失败：{exc}"}

    def resource_status(self):
        pack = resource_pack.current()
        version = _resource_date(pack.revision) if pack.revision else f"内置 v{CURRENT_VERSION}"
        warning = "部分资料未通过校验，已回退。" if pack.fallback else ""
        return {"message": f"{warning}当前资源 · {version}"}

    def check_resources(self):
        self._resource_offer = None
        try:
            offer = resource_update.check()
        except Exception:
            _write_launcher_log(traceback.format_exc())
            return {"message": "未能从 GitHub 确认资源版本，请稍后重试。"}
        current = self.resource_status()["message"]
        if not offer:
            return {"message": current + "\n暂无适配此版本的新资料。"}
        self._resource_offer = offer
        return {"available": True, "message": (
            f"{current}\n最新资源 · {_resource_date(offer.revision)}\n下载大小 · {offer.size / 1048576:.2f} MB")}

    def apply_resources(self):
        with self._panel_lock:
            offer, self._resource_offer = self._resource_offer, None
            if not offer:
                return {"message": "请先检查资源版本。"}
            if self._panel_ports or any(_port_alive(p) for p in (_CN_PANEL_PORT, _JP_PANEL_PORT)):
                return {"message": "本丸仍在运行。请等任务收工，退出面板和启动器，重新打开启动器后先更新资源。"}
            try:
                resource_update.download(offer)
            except Exception:
                _write_launcher_log(traceback.format_exc())
                return {"message": "下载或校验未完成，已保留原有资料。请稍后重新检查。"}
            return {"message": f"当前资源 · {_resource_date(offer.revision)}\n已更新，现在可以进入本丸了。"}

    def check_update(self, full=False):
        try:
            request = urllib.request.Request(
                "https://api.github.com/repos/qymd-NOT-official/Takopus/releases/latest",
                headers={"User-Agent": "MaamaruLauncher/0.1"})
            with urllib.request.urlopen(request, timeout=8) as response:
                data = json.load(response)
            tag = data.get("tag_name") or "未知版本"
            latest = tag.removeprefix("v")
            comparison = (_version_tuple(latest) > _version_tuple(CURRENT_VERSION)) - (
                _version_tuple(latest) < _version_tuple(CURRENT_VERSION)
            )
            update_available = comparison > 0
            self._pending_update = None
            if comparison > 0:
                message = f"发现新版本 {tag}\n当前版本：v{CURRENT_VERSION}"
                try:
                    from .update_apply import _program_dir
                    from .updater import select_installer
                    self._pending_update = select_installer(data) if (full or self._prefer_full_update) else select_update(data, _program_dir())
                    kind = '轻量更新' if self._pending_update.get('kind') == 'light' else '完整安装包'
                    if self._pending_update.get("base_version"):
                        kind = "增量补丁"
                    size = self._pending_update["size"]
                    display = f"{size / 1024 / 1024:.1f} MB" if size >= 1048576 else f"{(size + 1023) // 1024} KB"
                    message += f"\n{kind} · {display}"
                except UpdateError as exc:
                    message += f"\n自动下载暂不可用：{exc}"
            elif comparison == 0:
                message = f"已经是最新版 v{CURRENT_VERSION}。\nGitHub 最新版本：{tag}"
            else:
                message = f"当前是待发布版本 v{CURRENT_VERSION}。\nGitHub 已发布版本：{tag}"
            return {
                "ok": True,
                "message": message,
                "update_available": update_available,
                "download_ready": self._pending_update is not None,
                "light_update": bool(self._pending_update and self._pending_update.get("kind") == "light"),
                "url": data.get("html_url") or "https://github.com/qymd-NOT-official/Takopus/releases/latest",
            }
        except Exception:
            self._pending_update = None
            return {"ok": False, "message": "暂时连不上 GitHub，稍后再试。", "update_available": False}

    def download_update(self):
        if self._pending_update is None:
            return {"ok": False, "message": "请先重新检查更新。"}
        if self._download_thread is not None and self._download_thread.is_alive():
            return {"ok": True, "message": "下载已经在进行中。"}
        asset = self._pending_update
        self._download_state = {
            "active": True,
            "downloaded": 0,
            "total": int(asset["size"]),
            "result": None,
        }

        def work():
            result = None
            error = None
            for _attempt in range(2):
                try:
                    result = download_installer(asset, progress=self._report_download_progress)
                    break
                except Exception as exc:  # GitHub 直连经常中途抽风，原地重试一次
                    error = exc
            if result is not None:
                action = "已找到此前校验完成的更新文件" if result["reused"] else "更新文件已下载并通过安全校验"
                self._download_state["result"] = {
                    "ok": True,
                    "message": f"{action}。\n位置：{result['path']}",
                }
            else:
                _write_launcher_log(traceback.format_exc())
                self._download_state["result"] = {"ok": False, "message": f"更新下载失败：{error}"}
            self._download_state["active"] = False

        self._download_thread = threading.Thread(target=work, daemon=True)
        self._download_thread.start()
        return {"ok": True, "message": "下载已开始，小狐狸替你盯着进度。"}

    def download_progress(self):
        if self._download_state is None:
            return {"active": False, "downloaded": 0, "total": 0, "result": None}
        return dict(self._download_state)

    def _report_download_progress(self, downloaded, total):
        if self._download_state is not None:
            self._download_state["downloaded"] = downloaded
            self._download_state["total"] = total

    def apply_update(self):
        if self._pending_update is None:
            return {"ok": False, "message": "请先重新检查并下载更新。"}
        installer = UPDATES_DIR / self._pending_update["version"] / self._pending_update["name"]
        try:
            ports = {_CN_PANEL_PORT, *self._panel_ports.values()}
            if _panel_mode(_JP_PANEL_PORT) == "jp":
                ports.add(_JP_PANEL_PORT)
            for port in ports:
                if not _port_alive(port):
                    continue
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/scripts", timeout=2) as response:
                    status = json.load(response)
                if status.get("running") is not False:
                    return {"ok": False, "message": "请先让当前任务收工，再开始更新。"}
            prepare_apply(installer, self._pending_update["digest"].removeprefix("sha256:"),
                          self._pending_update["version"], self._pending_update.get("kind", "installer"))
            def close_windows():
                time.sleep(0.3)  # 让更新调用先返回启动器
                for window in list(webview.windows):
                    window.destroy()

            threading.Thread(target=close_windows, daemon=True).start()
            return {"ok": True, "message": "Takopus 即将退出并开始更新。"}
        except Exception as exc:
            _write_launcher_log(traceback.format_exc())
            return {"ok": False, "message": f"无法开始安装：{exc}"}

    def open_updates(self):
        UPDATES_DIR.mkdir(parents=True, exist_ok=True)
        os.startfile(UPDATES_DIR)
        return {"ok": True}

    def open_url(self, url):
        if isinstance(url, str) and url.startswith("https://github.com/qymd-NOT-official/Takopus/"):
            os.startfile(url)
            return {"ok": True}
        return {"ok": False}

    def open_data(self):
        DATA_ROOT.mkdir(parents=True, exist_ok=True)
        os.startfile(DATA_ROOT)
        return {"ok": True}

    def choose_data_location(self):
        try:
            selected = self._launcher_window.create_file_dialog(webview.FOLDER_DIALOG)
            if not selected:
                return {"ok": False, "message": ""}
            folder = selected[0] if isinstance(selected, (list, tuple)) else selected
            return {
                "ok": True,
                "selected": str(folder),
                "target": str(suggested_data_root(folder)),
            }
        except Exception as exc:
            _write_launcher_log(traceback.format_exc())
            return {"ok": False, "message": f"没能选择新目录：{exc}"}

    def choose_emulator(self):
        try:
            selected = self._launcher_window.create_file_dialog(webview.FOLDER_DIALOG)
            if not selected:
                return {"ok": False, "message": ""}
            folder = selected[0] if isinstance(selected, (list, tuple)) else selected
            found = configure_mumu_from_folder(folder)
            if found is None:
                return {
                    "ok": False,
                    "message": "这个目录里没有同时找到 MuMu 的 ADB 和管理器。\n"
                               "请选择 MuMu 的安装目录，而不是桌面快捷方式所在的目录。",
                }
            return {
                "ok": True,
                "message": f"已设置 MuMu 模拟器：\n{found.manager_path}",
            }
        except Exception as exc:
            _write_launcher_log(traceback.format_exc())
            return {"ok": False, "message": f"没能设置模拟器：{exc}"}

    def migrate_data(self, selected_folder):
        try:
            result = relocate_user_data(selected_folder)
            size_mb = result["bytes"] / (1024 * 1024)
            return {
                "ok": True,
                "message": (
                    f"用户数据已复制并校验完成：{result['files']} 个文件，"
                    f"约 {size_mb:.1f} MB。\n\n新目录：{result['target']}\n"
                    "原目录尚未删除，重新启动 Takopus 后再确认清理。"
                ),
            }
        except Exception as exc:
            _write_launcher_log(traceback.format_exc())
            return {"ok": False, "message": f"迁移没有完成：{exc}\n原目录未删除。"}

    def cleanup_old_data(self, confirmation_token):
        try:
            result = cleanup_previous_data(str(confirmation_token or ""))
            return {
                "ok": True,
                "message": f"旧数据副本已清理：{result['source']}\n当前数据仍保存在：{result['target']}",
            }
        except Exception as exc:
            _write_launcher_log(traceback.format_exc())
            return {"ok": False, "message": f"旧副本没有删除：{exc}"}

    def export_diagnostics(self):
        try:
            path = create_diagnostic_bundle()
            try:
                subprocess.Popen(
                    ["explorer.exe", "/select,", str(path)],
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
            except OSError:
                os.startfile(path.parent)
            return {"ok": True, "message": f"错误反馈包已经生成，并在文件夹中替你选好了。\n\n{path.name}"}
        except Exception as exc:
            _write_launcher_log(traceback.format_exc())
            return {"ok": False, "message": f"暂时没能生成错误反馈包：{exc}"}


def _launcher_html() -> str:
    return (HTML
            .replace("__VERSION__", CURRENT_VERSION)
            .replace("__PET_URI__", _asset_data_uri("onigiri.svg", "panel/frontend/src/assets", "image/svg+xml"))
            .replace("__CN_URI__", _asset_data_uri("cartridge-cn.webp", mime="image/webp"))
            .replace("__JP_URI__", _asset_data_uri("cartridge-jp.webp", mime="image/webp")))


def main():
    ensure_runtime_data()
    Api()._create_launcher_window()
    webview.start(debug=False, icon=str(_launcher_icon_path()))


def _launcher_icon_path() -> Path:
    return _project_root() / "launcher" / "assets" / "maamaru-launcher.ico"


def _asset_data_uri(name: str, directory: str = "launcher/assets", mime: str = "image/png") -> str:
    # WebView2 NavigateToString 对 HTML 总大小有限制（约 2MB），
    # 内联大图会直接导致窗口初始化失败；大图须先缩到启动器专用小图。
    path = _project_root() / directory / name
    return f"data:{mime};base64," + base64.b64encode(path.read_bytes()).decode("ascii")


def _project_root() -> Path:
    return Path(__file__).resolve().parent.parent


def _repair_runtime_files() -> list[str]:
    """Restore writable JSON defaults without overwriting healthy user data."""
    repaired = []
    for target, source, label in _runtime_defaults():
        if not target.exists():
            continue
        try:
            json.loads(target.read_text(encoding="utf-8"))
        except Exception:
            backup = target.with_suffix(target.suffix + f".broken-{time.strftime('%Y%m%d-%H%M%S')}")
            target.replace(backup)
            if source.is_file():
                target.write_bytes(source.read_bytes())
            else:
                target.write_text("{}\n", encoding="utf-8")
            repaired.append(f"已备份并重建损坏的{label}")
    ensure_runtime_data()
    return repaired


def _runtime_defaults():
    from touken.runtime_paths import CONFIG_PATH, PANEL_CONFIG_PATH, SCHEDULE_PATH

    return (
        (CONFIG_PATH, _project_root() / "touken_config.example.json", "本丸配置"),
        (PANEL_CONFIG_PATH, _project_root() / "panel" / "panel_config.example.json", "面板配置"),
        (SCHEDULE_PATH, _project_root() / "panel" / "expedition_schedule.json", "远征排班"),
    )


def _version_tuple(value: str) -> tuple[int, ...]:
    parts = []
    for segment in value.split("."):
        digits = "".join(char for char in segment if char.isdigit())
        parts.append(int(digits or 0))
    return tuple((parts + [0, 0, 0])[:3])


def _port_alive(port: int = 8080) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.5):
            return True
    except OSError:
        return False


def _panel_mode(port: int) -> str | None:
    """端口有人不等于那是Takopus；必须由模式接口验明正身。"""
    try:
        with urllib.request.urlopen(
                f"http://127.0.0.1:{port}/api/app-mode", timeout=0.8) as response:
            payload = json.loads(response.read().decode("utf-8"))
        mode = payload.get("mode") if isinstance(payload, dict) else None
        return mode if mode in {"automation", "ledger", "jp"} else None
    except (OSError, ValueError, json.JSONDecodeError):
        return None


def _mode_label(mode: str) -> str:
    return {"ledger": "纯净账房", "automation": "国服本丸", "jp": "日服本丸"}[mode]


def _available_port(preferred: int) -> int:
    """优先使用稳定端口；被 QQ 等程序占用时自动申请本机空闲端口。"""
    for candidate in (preferred, 0):
        if candidate and _port_alive(candidate):
            continue
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
                probe.bind(("127.0.0.1", candidate))
                probe.listen(1)
                port = int(probe.getsockname()[1])
        except OSError:
            continue
        if port:
            return port
    raise OSError("找不到可用的本机端口")


def _write_launcher_log(content: str) -> None:
    try:
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        path = LOG_DIR / "launcher.log"
        # The panel startup hook writes the original exception before Uvicorn
        # converts it to SystemExit(3).  Append here instead of erasing it.
        with path.open("a", encoding="utf-8") as stream:
            if path.stat().st_size:
                stream.write("\n\n--- launcher ---\n")
            stream.write(content)
    except OSError:
        pass
