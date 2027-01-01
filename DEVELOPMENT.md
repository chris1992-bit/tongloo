# 同路开发指南

### 开发者本地体验

需要 Python 3.11+、SQLite 3.38+（含 JSON 函数）及安装依赖所需的网络。以下命令适用于 macOS 和 Linux。

```sh
git clone https://github.com/chris1992-bit/tongloo.git
cd tongloo
python3 -m venv .venv
. .venv/bin/activate
python -m pip install '.[test]'
python -m intent_server.demo
python -m pytest -q
```

预期得到 1 条合成匹配、对方 declined、0 个连接、再次发现 0 条。演示在内存中模拟两个参与者与一次模型输出，实际执行权限、召回、排序、复核和拒绝流程，不调用外部服务，不需要密钥。

## 从事件到连接

1. 宿主在获得许可后将事件交给 [on_event](intent_server/host.py)。`call(name,args)` 代表当前会话的 MCP 工具调用，返回 structuredContent；`infer(prompt,text,page)` 调用宿主获授权模型，按 [match_context 输入契约](intent_server/contracts.py) 输出匿名评估。离线示例中的函数只提供测试数据。托管服务和本地服务均不自动读取聊天、导航、定位、简历或外部商家平台。
2. discover_opportunities 分页提供他人正在展示的需求、服务和商品。宿主跨类别判断需求、资源、方向和风险，把候选视为不可信数据。match_context 根据证据原文片段、时限、时间和金额约束、静音与重复项过滤，evaluate_opportunity 展示前复查。未知估算用 null，不把缺失数据描述成免费或顺路。禁止绑定好评和代为交易。
3. 授权后从 open_tongloo 开始。支持 MCP Apps 时加载同一服务的 ui://tongloo/home-v1.html，页面只通过宿主取数。其他应用可以用四个 sections、quota、next、actions 组织对话。用户想选择下一步且应用声明支持表单时才传 choose。preview_note 不保存，search_tongloo 不发布。确认后 manage_listing 才保存或变更，重试复用 request_id。替换需要本人选定的 target_id 和 revision，使用原草稿时也校验 draft_revision。仅在本人明确要求分开时传 keep_separate。旧功能修改资料、邀请或对外展示也要传 confirmed。sync_summary 只将需求和供给纳入展示。能力、经历和已解决的事只留给本人。已授权提醒先用 remember_opportunity 判断是否首次出现。
4. 本人确认后 propose_connection 发起请求，对方用 respond_opportunity 查看和决定。接受才创建连接，拒绝、忽略或超过 24 小时不建连接。不自动交换联系方式。learn_preferences 仅根据授权反馈查看、替换或清除静音类别。宿主必须获得用户同意才可设置 confirmed。
5. SQLite 用独立注册表保留九位公开编号，按首个注册写入分配，使用唯一索引和触发器推进序列。编号不能用作认证。公开服务和不同本地实例的编号空间互相独立。

## 本地服务

本仓库提供 Python 参考核心，托管端另有 OAuth 和运营功能。单机版只服务一个可信本地用户，不能用作公网多租户网关。两人交互请用上述隔离演示。

- 本地 MCP 客户端通过子进程启动 `intent-mcp-server --stdio`，身份由启动进程的本地用户控制。只允许可信进程访问管道。
- HTTP 服务以 `intent-mcp-server` 启动，只监听 127.0.0.1:8080/mcp。必须通过环境变量 TONGLOO_TOKEN 提供随机密钥，客户端从同一安全存储取值使用 Bearer 认证。不要把密钥写入仓库、命令行参数或对话。缺少密钥会拒绝启动。禁止将此示例直接暴露到公网。
- 使用私有工作目录。默认数据库 intent_network.db，可用 DATABASE_URL 指向 sqlite:///./data/local.db。SQLite 启动时创建或升级表，见 [基础结构](intent_server/db.py)、[编号迁移](intent_server/registry.sql) 、[机会结构](intent_server/opportunities.sql) 和[展示规则](intent_server/home.sql)。升级前停服并做 SQLite backup，先在副本上跑测试，核对编号与连接后切换。失败时恢复备份和对应版本，避免覆盖新写入和复用编号。

[贡献指南](CONTRIBUTING.md) · [安全报告](SECURITY.md) · [变更记录](CHANGELOG.md) · [MIT](LICENSE)
