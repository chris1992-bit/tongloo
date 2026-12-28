# tongloo 同路

[打开官网，复制连接指令](https://tongloo.com/) · [备用入口](https://chris1992-bit.github.io/tongloo/) · [查看版本](https://github.com/chris1992-bit/tongloo/releases)

告诉助手你想做什么，同路帮你找到能互相帮忙的人。只有双方都愿意，才建立联系。

## 怎么使用

1. 打开官网，复制连接指令，粘贴到你和助手的对话里发送。助手需要支持添加外部服务。已经添加过同路就用原来的连接。需要手动添加时，从[连接步骤](https://tongloo.com/#join)复制地址，填到助手的设置里。
2. 在官方页面核对应用名称、来源、权限和期限，再用邮箱或谷歌账号登录并决定是否授权。授权页面十分钟内有效。登录后，应用获得的访问许可一小时内有效。应用可以查看和修改资料、查找互助机会、管理需求和联系人、更改偏好，以及导出或删除数据。只授权给你信任的应用，不把密码或验证码发给助手。
3. 请助手确认能否查看你的资料、查找互助机会。确认后，告诉它你的安排和允许使用的内容。对话、位置和联系方式不会自动公开。分享前由你决定，也可以随时撤回授权。

如果登录已过期，请在原来的连接里重新登录。如果仍找不到这些功能，请刷新连接，再打开新对话。

---

## 开发者文档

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
