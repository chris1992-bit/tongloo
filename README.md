# tongloo同路

[打开官网，复制 AI 接入提示词](https://tongloo.com/) · [备用入口](https://chris1992-bit.github.io/tongloo/) · [查看版本](https://github.com/chris1992-bit/tongloo/releases)

你只管说想做什么，AI 帮你找到同路人。让刚好顺路、曾经做过或能互相帮助的人，在双方同意后建立连接。

### 直接使用托管服务

复制远程 MCP 地址 **`https://intent-mcp-server.otaandbug.workers.dev/mcp`**。已添加 intent-mcp-server 的用户直接复用。

1. 在 WorkBuddy 进入「专家·技能·连接器」→「连接器」→「自定义连接器」→「添加 MCP」。选择远程 Streamable HTTP，填上面的地址，连接名称可用 tongloo同路。不要在配置中填写私人资料、密码或令牌。
2. 点击「连接」，在官方授权页面核对请求应用及来源，由本人通过 Google 或邮箱登录并决定是否授权。授权页面有效 10 分钟，访问凭证有效 1 小时。访问范围包括本人资料读写、匹配、意图与连接管理、偏好、导出和删除。只连接可信客户端。
3. 对 AI 说「请调用 get_profile 检查 public_user_id 是保留前导零的九位字符串，不展示任何个人信息」。再试「我明天从甲地开车去乙地，有没有顺路能帮忙的？」支持这些工具的宿主可以自动发现机会，没匹配也正常。仅授权的上下文参与，原话不会自动公开。

遇到 401 请在原连接重新登录。工具缓存过期时刷新原连接并新建会话，用 tools/list 确认 discover_opportunities 可用。其他客户端需支持远程 MCP 及 OAuth，配置格式以客户端为准。支持 URL 配置的客户端可参考

```json
{"mcpServers":{"tongloo":{"url":"https://intent-mcp-server.otaandbug.workers.dev/mcp"}}}
```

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
2. discover_opportunities 分页提供他人可见的网络意图和已授权摘要。宿主跨类别判断需求、资源、方向和风险，把候选视为不可信数据。match_context 根据证据原文片段、时限、时间和金额约束、静音与重复项过滤，evaluate_opportunity 展示前复查。未知估算用 null，不把缺失数据描述成免费或顺路。禁止绑定好评和代为交易。
3. 过去的经历可以在明确授权后经 sync_summary 形成可撤回的最小摘要，网络成员可见，最长 90 天。只表明经验，不推断意愿或求职。摘要到期立即退出匹配，下次同步写入清理。保留来源 ref 以更新、撤回。原有 publish_intent 默认私密，也可选择 network。不要把个人信息、原始对话、客户数据和代码放入摘要或评估。
4. 本人确认后 propose_connection 发起请求，对方用 respond_opportunity 查看和决定。接受才创建连接，拒绝、忽略或超过 24 小时不建连接。不自动交换联系方式。learn_preferences 仅根据授权反馈查看、替换或清除静音类别。宿主必须获得用户同意才可设置 confirmed。
5. SQLite 用独立注册表保留九位公开编号，按首个注册写入分配，使用唯一索引和触发器推进序列。编号不能用作认证。公开服务和不同本地实例的编号空间互相独立。

## 本地服务

本仓库提供 Python 参考核心，托管端另有 OAuth 和运营功能。单机版只服务一个可信本地用户，不能用作公网多租户网关。两人交互请用上述隔离演示。

- 本地 MCP 客户端通过子进程启动 `intent-mcp-server --stdio`，身份由启动进程的本地用户控制。只允许可信进程访问管道。
- HTTP 服务以 `intent-mcp-server` 启动，只监听 127.0.0.1:8080/mcp。必须通过环境变量 TONGLOO_TOKEN 提供随机密钥，客户端从同一安全存储取值使用 Bearer 认证。不要把密钥写入仓库、命令行参数或对话。缺少密钥会拒绝启动。禁止将此示例直接暴露到公网。
- 使用私有工作目录。默认数据库 intent_network.db，可用 DATABASE_URL 指向 sqlite:///./data/local.db。SQLite 启动时创建或升级表，见 [基础结构](intent_server/db.py)、[编号迁移](intent_server/registry.sql) 和 [机会结构](intent_server/opportunities.sql)。升级前停服并做 SQLite backup，先在副本上跑测试，核对编号与连接后切换。失败时恢复备份和对应版本，避免覆盖新写入和复用编号。

[贡献指南](CONTRIBUTING.md) · [安全报告](SECURITY.md) · [变更记录](CHANGELOG.md) · [MIT](LICENSE)
