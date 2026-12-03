# StudyAgent · 智能学习助理

《软件工程》实验三；陈倩林 · 242806010126 · 计科1班。

**当前为代码与本地验证版，尚未替换公网实验一。** 三个真实SQLite工具、单Agent模型循环、服务端确认、中文界面与执行轨迹已实现。没有模型API密钥时明确提示未配置，不运行脚本模型或固定答案。真实模型20例全部待运行，不能据单元测试声称达到16/20。

![StudyAgent桌面实际界面，模型未配置](docs/agent/verification/images/desktop-chat.png)

## 版本和旧作业

- 本分支 `studyagent-v1`：实验三；新入口 `agent_app.py`。
- `main`：仍为实验一；原入口 `app.py` 与原模板、原测试保留。
- `lab1-preserved-20261203`：实验一原源码，提交 `6c54e4977ae083c81d1f70fe34c3ea605ada1294`。
- [实验一原README（历史状态，不作当前免费承诺）](docs/agent/实验一README_历史.md)。
- 目标替换地址：`https://studytask-production-44f96ffe.up.railway.app`，Railway `mellow-miracle` / `studytask`。
- 实验二仓库、腾讯云和数据不动。不要推送本分支到main，以免同时触发另一个同仓库服务。

Git源码备份不含线上SQLite。原站25条公开任务页面已在本机忽略目录快照，不是完整数据库备份；切换前仍须备份原运行库或由本人明确决定旧运行数据不需要保留。

## 本地启动

Python 3.11+，Windows / Linux / macOS。

```bash
git clone --branch studyagent-v1 https://github.com/cql123-love/study-task.git StudyAgent
cd StudyAgent
python -m venv .venv
```

Windows PowerShell：

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.lock.txt
# 密钥仅在本机私有环境或部署平台变量中填写，不提交Git，不粘贴聊天
$env:STUDYAGENT_API_KEY="<在本机私下填写，不要使用此占位文本>"
$env:STUDYAGENT_MODEL="glm-4.7-flash"
$env:STUDYAGENT_REFERENCE_DATE="2026-11-06"
.\.venv\Scripts\python.exe agent_app.py
```

Linux/macOS：

```bash
.venv/bin/python -m pip install -r requirements.lock.txt
# 在私有环境配置STUDYAGENT_API_KEY后启动
.venv/bin/python agent_app.py
```

浏览器访问 `http://127.0.0.1:5093/`。未配密钥也能看样例作业、待办和界面，但不会获得伪造模型回复。`.env.example` 是变量说明，程序不自动读取.env；部署请用平台Variables，本地请用私有环境设置。

初始化：`python tools/init_agent_db.py`，数据库默认 `instance/studyagent.db`，生成附录C样例作业；每个新浏览器首次访问生成自己隔离的三条样例待办。不覆盖实验一 `studytask.db`。

模型默认兼容智谱标准 `/chat/completions` 工具协议，白名单Flash型号避免误选其他型号；免费、限额和可用性必须由本人在平台确认，代码不承诺平台永久免费。模型会员订阅不等于API密钥。

## 功能与演示

1. 查“下周哪些课程有作业到期”：模型真实调用get_assignments。
2. 查“我已有的全部待办”：真实调用get_tasks。
3. “每天1小时，先查作业和待办，再安排下周计划”：计划结合上下文和日期。
4. 请求创建待办：先出现名称、课程、截止、优先级的待确认快照，未写任务表。
5. 确认后模型再次调用create_task，按精确授权写入，展示真实task_id；取消不写入。
6. 执行记录能展开参数和结果、下载JSON；浏览器之间任务和对话隔离。

默认是指导书**固定教学日期2026-11-06**，“下周”为2026-11-09～15，不是当前真实日期。样例估计工时单独标注，计划质量仍需真实模型评估。

## 测试与诚实验收

```bash
python tools/verify_agent.py
python tools/evaluate_agent.py
```

第一条跑本地单元/SQLite/Flask/HTTP协议测试：当前84项通过，含实验一13项、实验三71项。证据在 [验收记录](docs/agent/验收记录.md) 和 `docs/agent/verification/`。

第二条必须有真实API密钥：逐条运行老师20例，保存实际回复、工具轨迹和前后数据快照。当前没有密钥，所以20例NOT_RUN；没有把测试夹具当成真实模型通过率。自动检查只标REVIEW_REQUIRED/FAIL，需要本人审阅事实、每天时长和截止约束后确认是否≥16/20且未授权写入为0。

浏览器检查：`node tools/ui_agent.cjs`，需Playwright和本机Edge，针对5093临时演示库执行，禁止对公网运行。实测桌面1440×1000、手机390×844共8个视图无整页溢出，0脚本错误；截图为模型未配置状态，不是公网成功证据。

## 复用原网站部署

完整流程：[部署切换](docs/agent/部署切换.md)。

先备份旧库、确认Railway试用和持久存储，再只将 `mellow-miracle` 的 `studytask` 分支切到 `studyagent-v1`，配置文件路径 `/railway.agent.json`。另一个服务和实验二不改。

```bash
# Build
pip install -r requirements.lock.txt
# Start
gunicorn agent_app:app --bind 0.0.0.0:$PORT --workers 1 --threads 4 --timeout 120
# Healthcheck
/healthz
```

必须配置私有模型密钥、稳定会话密钥、HTTPS cookie；正式数据库 `/data/studyagent.db`，挂持久卷到 `/data`，`STUDYAGENT_REQUIRE_VOLUME=1`，没有卷则拒绝正式启动，不能把临时盘当持久存储。

Railway截图显示试用剩余11天或$4.59。替换应用不重置额度，也不保证长期免费；出现付费提示停止并核对，不自动购买或开续费。服务是否能保留原域名、上线后模型可用性、真实业务和重启保留均须实际验收。

## 材料索引

| 材料 | 位置 |
|---|---|
| Agent总体设计与安全取舍 | [总体设计](docs/agent/总体设计.md) |
| 执行与确认流程图 | [PNG](docs/agent/执行流程.png)、[PlantUML](docs/agent/执行流程.puml) |
| 三工具接口与参数 | [工具接口说明](docs/agent/工具接口说明.md) |
| 样例与初始化 | `sample_data.json`、`docs/agent/sample.sql`、`tools/init_agent_db.py` |
| 20例评估与轨迹 | `tools/evaluate_agent.py`、`docs/agent/verification/live-evaluation.json` |
| 本地结果与局限 | [验收记录](docs/agent/验收记录.md) |
| AI协作过程 | [AI_DEV_LOG.md](AI_DEV_LOG.md) |
| 六部分报告 | [Markdown](docs/agent/实验报告.md)、[PDF](docs/agent/实验报告.pdf)、[Word](docs/agent/实验报告.docx) |
| 演示材料 | [实验三答辩.pptx](docs/agent/实验三答辩.pptx) |
| 部署与回退 | [部署切换](docs/agent/部署切换.md) |

## 已知限制

公开教学演示不是完整账号认证，cookie清除后是新访客；全局限流仍防止简单无限消耗。不得录入真实敏感资料。模型可能幻觉或安排超时，必须通过真实输出验证；持久确认边界保护写入，不保证计划质量。最近8个完整回合进入模型上下文，旧历史仍存库。失败不自动重试，授权完成即消费，需要重新确认未完成项。

**提交前仍需：模型账号与API、旧运行库备份、持久存储确认、切换部署、真实20例和人工审阅，以及据实际结果更新报告与PPT。** 本仓库准备版不宣称实验全部通过。

报告材料再生成：在另备的文档工具环境安装 `python-docx`、`python-pptx`、`reportlab`、`pypdf` 后运行 `python tools/build_agent_materials.py`。这些库不属于线上应用依赖。PDF已检查六页和内容高度，Office文件已检查结构及幻灯片坐标，尚未逐页人工审阅Word/PPT。
