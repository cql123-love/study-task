"use strict";
const $ = selector => document.querySelector(selector);
const csrf = $('meta[name="csrf-token"]').content;
let state = null, busy = false, currentView = "chat", toastTimer;
const titles = {chat:"学习对话", assignments:"课程作业", tasks:"我的待办", traces:"执行记录"};
const icons = () => window.lucide?.createIcons();
const el = (tag, text, className) => {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;
  return node;
};
const icon = name => { const node = el("i"); node.dataset.lucide = name; return node; };
const tag = (text, kind = "") => el("span", text, `tag ${kind}`);
const due = value => value.replace("T", " ");
function toast(message) {
  $("#toast").textContent = message; $("#toast").hidden = false;
  clearTimeout(toastTimer); toastTimer = setTimeout(() => {$("#toast").hidden = true;}, 6000);
}
async function api(url, data) {
  const response = await fetch(url, {credentials:"same-origin", cache:"no-store",
    ...(data !== undefined ? {method:"POST", headers:{"Content-Type":"application/json", "X-CSRF-Token":csrf}, body:JSON.stringify(data)} : {})});
  let body;
  try { body = await response.json(); } catch { throw new Error("服务没有返回有效响应，请稍后重试。"); }
  if (!response.ok) throw new Error(body.error || "请求失败");
  return body;
}
function showView(view) {
  currentView = view;
  Object.keys(titles).forEach(name => {$("#view-" + name).hidden = name !== view;});
  document.querySelectorAll("[data-view]").forEach(button => button.classList.toggle("active", button.dataset.view === view));
  $("#view-title").textContent = titles[view]; icons();
}
function message(role, content) {
  const node = el("article", undefined, `message ${role}`);
  const label = el("div", undefined, "message-label");
  if (role === "assistant") {const img = el("img"); img.src = "/assets/mark.svg"; img.alt = ""; label.append(img);}
  label.append(el("span", role === "user" ? "你" : "StudyAgent"));
  node.append(label, el("div", content, "message-content"));
  return node;
}
function renderMessages() {
  const visible = state.messages.filter(m => (m.role === "user" || m.role === "assistant") && m.content && !m.tool_calls);
  const welcome = $("#welcome");
  if (!visible.length) {
    if (!welcome) {
      const box = el("div", undefined, "welcome");
      box.append(el("p","STUDYAGENT","eyebrow"),el("h1","今天，从哪项任务开始？"));
      const quick = el("div", undefined, "quick-actions");
      ["下周哪些课程有作业到期？","只看优先级高的待办"].forEach(prompt=>{
        const button = el("button", prompt); button.type = "button"; button.addEventListener("click",()=>send(prompt)); quick.append(button);
      });
      box.append(quick); $("#messages").replaceChildren(box);
    }
    return;
  }
  $("#messages").replaceChildren(...visible.map(m => message(m.role,m.content)));
  $("#messages").scrollTop = $("#messages").scrollHeight;
}
function renderPending() {
  $("#pending-plan").hidden = !state.pending;
  $("#plan-items").replaceChildren();
  state.pending?.items.forEach(item=>{
    const row = el("div",undefined,"plan-item");
    row.append(el("strong",item.title),el("small",`${item.course} · ${due(item.due_at)} · ${item.priority}优先级`));
    $("#plan-items").append(row);
  });
}
function renderAssignments() {
  $("#assignment-preview").replaceChildren(); $("#assignment-list").replaceChildren();
  const pending = state.assignments.filter(a=>a.status === "未完成");
  $("#assignment-count").textContent = pending.length; $("#open-assignments").textContent = pending.length;
  state.assignments.forEach((a,index)=>{
    const course = el("span",undefined,"course");
    course.append(el("span","","course-dot " + ["","blue","rose","blue"][index % 4]),el("span",a.course));
    if (a.status === "未完成") {
      const mini = el("div",undefined,"assignment-mini");
      mini.append(course.cloneNode(true), el("h3",a.title),el("time",`${a.due_at.slice(5,10).replace("-"," / ")} 截止`));
      $("#assignment-preview").append(mini);
    }
    const card = el("article",undefined,"assignment-card");
    const bottom = el("div",undefined,"card-bottom");
    bottom.append(el("time",due(a.due_at)),tag(a.status,a.status === "已提交" ? "green" : "blue"));
    card.append(course,el("h2",a.title),el("p",a.description),el("p",`预计 ${a.estimated_minutes} 分钟 · 样例估计`),bottom);
    $("#assignment-list").append(card);
  });
}
function renderTasks() {
  const search = $("#task-search").value.trim().toLowerCase();
  const status = $("#task-status").value, priority = $("#task-priority").value;
  const tasks = state.tasks.filter(t=>(!status || t.status === status) && (!priority || t.priority === priority) && (!search || (t.title+t.course).toLowerCase().includes(search)));
  $("#task-count").textContent = state.tasks.filter(t=>t.status !== "已完成").length;
  $("#tasks-summary").textContent = `${state.tasks.filter(t=>t.status === "已完成").length} / ${state.tasks.length} 已完成`;
  $("#task-rows").replaceChildren(...tasks.map(t=>{
    const row = el("tr"), title = el("td",t.title); title.append(el("small",`#${t.id}`));
    const deadline = el("td"); deadline.append(el("time",due(t.due_at)));
    const p = el("td"); p.append(tag(t.priority,t.priority === "高" ? "red" : t.priority === "中" ? "amber" : ""));
    const s = el("td"); s.append(tag(t.status,t.status === "已完成" ? "green" : t.status === "进行中" ? "blue" : ""));
    row.append(title,el("td",t.course),deadline,p,s); return row;
  }));
  $("#tasks-empty").hidden = tasks.length > 0;
}
function renderTraces() {
  const list = $("#trace-list"), preview = $("#run-preview");
  list.replaceChildren(); preview.replaceChildren();
  if (!state.traces.length) {
    list.append(el("p","当前对话暂无执行记录。","empty-state"));
    preview.append(el("p","暂无执行记录","muted")); return;
  }
  const statusNames = {created:"已创建",duplicate:"已存在",requires_confirmation:"待确认",read:"已查询",completed:"完成",failed:"失败"};
  state.traces.forEach((trace,index)=>{
    const row = el("details",undefined,"trace-row"), summary = el("summary");
    const title = el("div"); title.append(el("code",trace.name),el("small",`${trace.created_at.replace("T"," ").slice(0,19)} UTC · ${trace.elapsed_ms} ms`));
    summary.append(icon(trace.kind === "model" ? "sparkles" : "wrench"),title,tag(statusNames[trace.status]||trace.status,trace.status === "failed" ? "red" : trace.status === "requires_confirmation" ? "amber" : "green"));
    const detail = el("div",undefined,"trace-detail");
    for (const [label,obj] of [["输入参数",trace.arguments],["执行结果",trace.result]]) {
      const panel = el("div"); panel.append(el("h3",label),el("pre",JSON.stringify(obj,null,2))); detail.append(panel);
    }
    row.append(summary,detail); list.append(row);
    if (index < 4) {
      const mini = el("div",undefined,"run-mini " + (trace.status === "failed" ? "failed" : ""));
      const text = el("div"); text.append(el("code",trace.name),el("small",`${statusNames[trace.status]||trace.status} · ${trace.elapsed_ms} ms`));
      mini.append(icon(trace.status === "failed" ? "circle-alert" : "circle-check"),text); preview.append(mini);
    }
  });
}
function renderConversations() {
  $("#conversations").replaceChildren(...state.conversations.map(c=>{
    const button = el("button",c.title,c.id === state.conversation ? "active" : "");
    button.title = c.title; button.disabled = busy;
    button.addEventListener("click",async()=>{if(busy)return;try{await load(c.id);showView("chat");}catch(e){toast(e.message);}});
    return button;
  }));
}
async function load(cid) {
  state = await api("/api/state" + (cid ? "?conversation="+encodeURIComponent(cid) : ""));
  $("#reference-date").textContent = "教学日期 " + state.reference_date;
  $("#connection").classList.toggle("ready",state.model.configured);
  $("#connection span:last-child").textContent = state.model.configured ? "模型已配置" : "模型未配置";
  $("#model-label").textContent = state.model.name;
  $("#storage-label").textContent = state.storage.persistent_volume ? "持久卷已挂载" : "未确认云端持久存储";
  $("#notice").hidden = state.model.configured;
  $("#notice").textContent = state.model.configured ? "" : "模型尚未接通：管理员需配置 API 密钥。样例作业与待办可查看，对话尚不可用。";
  renderMessages(); renderAssignments(); renderTasks(); renderPending(); renderTraces(); renderConversations(); icons();
}
async function send(text,extra={}) {
  if (busy || !state) return;
  busy = true; setBusy(true); showView("chat");
  $("#welcome")?.remove();
  $("#messages").append(message("user",text || (extra.confirm_id ? "确认创建刚才的待办" : "取消创建")));
  const wait = el("div",undefined,"thinking"); wait.append(el("span","","dot"),el("span","正在处理…")); $("#messages").append(wait);
  $("#messages").scrollTop = $("#messages").scrollHeight;
  try {
    const result = await api("/api/chat",{conversation:state.conversation,message:text,...extra});
    if (result.status === "unconfigured" || result.status === "rate_limited") toast(result.reply);
    await load(state.conversation);
    if (!state.messages.length || result.status === "unconfigured" || result.status === "rate_limited") {
      $("#messages").append(message("assistant",result.reply));
    }
    $("#message-input").value = "";
  } catch(error) {
    toast(error.message);
    try { await load(state.conversation); } catch {}
  } finally {
    wait.remove(); busy = false; setBusy(false); $("#message-input").focus();
  }
}
function setBusy(value) {
  $("#send").disabled = value; $("#new-chat").disabled = value;
  $("#confirm-plan").disabled = value; $("#reject-plan").disabled = value;
  $("#message-input").disabled = value;
  $("#composer-status").textContent = value ? "正在执行" : "StudyAgent";
  document.querySelectorAll("#conversations button").forEach(b=>{b.disabled = value;});
}
document.querySelectorAll("[data-view]").forEach(button=>button.addEventListener("click",()=>showView(button.dataset.view)));
document.querySelectorAll("[data-prompt]").forEach(button=>button.addEventListener("click",()=>send(button.dataset.prompt)));
$("#chat-form").addEventListener("submit",event=>{event.preventDefault();const text=$("#message-input").value.trim();if(text)send(text);});
$("#message-input").addEventListener("keydown",event=>{if(event.key === "Enter" && !event.shiftKey && !event.isComposing){event.preventDefault();$("#chat-form").requestSubmit();}});
$("#new-chat").addEventListener("click",async()=>{if(busy)return;try{const data=await api("/api/conversations",{});await load(data.conversation);showView("chat");}catch(e){toast(e.message);}});
$("#confirm-plan").addEventListener("click",()=>{if(state.pending)send("",{confirm_id:state.pending.id});});
$("#reject-plan").addEventListener("click",()=>send("",{reject:true}));
$("#open-traces").addEventListener("click",()=>showView("traces"));
$("#export-traces").addEventListener("click",()=>{if(state)window.location.assign("/api/export?conversation="+encodeURIComponent(state.conversation));});
["#task-search","#task-status","#task-priority"].forEach(selector=>$(selector).addEventListener("input",()=>{if(state)renderTasks();}));
load().catch(error=>{$("#notice").hidden=false;$("#notice").classList.add("error");$("#notice").textContent=error.message;});
icons();
