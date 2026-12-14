# 兼容性与验证记录

## 中转实测反馈

2026-12-14，用户确认在自己的 API Key 中转环境中可以直接使用原生 `image_gen`。该反馈仅覆盖这套中转配置。其他供应商需确认其 Images 接口支持 `gpt-image-2`。

## 0.177.4 的原生工具条件

[官方更新记录](https://learn.chatgpt.com/docs/changelog)于 2026-12-12 发布 `0.177.4`。该版本检查生图功能、账号、供应商能力、模型图像输入和认证路径。自定义中转走静态 actor 请求头分支时，`requires_openai_auth` 需要为 `false`。工具直接调用设置控制向模型展示工具的方式。相关代码见 [工具可用性](https://github.com/openai/codex/blob/rust-v0.177.4/codex-rs/core/src/tools/spec_plan.rs#L1001-L1036)、[供应商判断](https://github.com/openai/codex/blob/rust-v0.177.4/codex-rs/model-provider-info/src/lib.rs#L745-L753)和[生图扩展](https://github.com/openai/codex/blob/rust-v0.177.4/codex-rs/ext/image-generation/src/extension.rs)。

## 官方文档核对

- [生图](https://learn.chatgpt.com/docs/image-generation)：官方仍提供内置生图入口，使用 `gpt-image-2`；常规官方生图无需此第三方中转配置工具。
- [Profiles](https://learn.chatgpt.com/docs/config-file/config-advanced#profiles)：使用 `$CODEX_HOME/<名称>.config.toml`，以 `--profile` 选择。官方说明 0.134.0 起不再读取旧的内嵌 profile 和顶层选择器。本次修复按独立文件处理，不自动迁移旧格式。
- [配置参考](https://learn.chatgpt.com/docs/config-file/config-reference)：仍列有 `requires_openai_auth`、`http_headers`、`env_key` 和 `features.code_mode.direct_only_tool_namespaces`。直接 bearer 仍受支持但不推荐。查阅文档未提供 actor header 注册兼容方式的支持保证。

## 本机环境与结果

以下自动化测试使用 Windows 桌面包自带的真实后端、合成 API Key 和回环模拟服务。`app-server` 测试检查桌面协议事件，`exec` 测试独立验证工具往返。两者都使用合成 PNG。

| 项目 | 实际验证 |
| --- | --- |
| Windows 桌面包 | OpenAI.Codex `26.1209.5187.0` |
| 桌面包自带后端 | `0.177.4` |
| 模型标识 | `gpt-6.1-sol`、`gpt-6.3-astra` 和自定义目录中的模型 |
| API Key 登录，已有静态 actor 头，`requires_openai_auth = true` | `account/read` 返回 `apiKey`，工具未声明，`NATIVE_SCHEMA_NOT_ADVERTISED` |
| 保留静态头并使用供应商 Key，`requires_openai_auth = false` | `app-server` 和 `exec` 分别完成工具声明、图片请求及图片回传，收到 `imageGeneration` 完成事件 |
| 去除 actor header 的对照 | 工具未声明，`NATIVE_SCHEMA_NOT_ADVERTISED` |
| 修复后主配置与独立 profile | HTTP/SSE 模拟往返、临时配置提交及恢复通过 |
| profile 加载方式 | exec 实际传 `--profile`，验证临时主配置与独立层的继承 |
| app-server 的 profile 检查 | 使用有效配置的临时扁平副本，实际启动临时线程并完成一轮对话 |
| 自动化测试 | 27 项通过，无跳过（设置应用后端路径后运行） |
| Windows 启动器 | PowerShell 语法解析、Status JSON、非法作用域参数检查通过 |
| 发布包 | 随包源码、SHA-256、显式文件清单及重复构建一致性检查通过 |

回归覆盖供应商及功能继承、profile 独立供应商、缺失文件及非法名称、旧格式拒绝、登录约束、凭据入口、主配置与 profile 并发修改、重复安装、恢复冲突、强制恢复前备份、提交回滚、跨作用域无改动安装、历史两文件备份及清单路径校验。

复现命令和后端路径设置见 [开发说明](../CONTRIBUTING.md#验证)。测试源码随发布包提供。

## 在其他环境复验

- 可在应用运行时使用 Check 查看前后结果。完全退出应用后，对主配置或明确选定的 profile 运行 Install。
- 用对应配置启动新会话；CLI profile 会话需显式 `codex --profile <名称>`。
- 验证原生工具实际出现、真实中转接受请求并返回图片。
- 若使用桌面端、WebSocket、项目覆盖层或参考图片编辑，分别核实该实际路径。

自动化测试只在临时目录中写入和恢复配置。付费生图、桌面 UI 和桌面 profile 选择需要在对应环境中单独确认。
