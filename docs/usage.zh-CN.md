# 原生 image_gen 注册脚本

这个 Windows 配置助手让 Codex 通过已有的自定义 Responses 供应商调用原生 `image_gen`。脚本沿用本地模型、地址和 API Key。已有用户确认自己的中转可以直接使用，测试环境和协议检查范围见 [验证记录](verification.zh-CN.md)。

2026-12-14 在 `0.177.4` 上核对。自定义中转使用 API Key 时，单独开启 `features.image_generation` 仍可能看不到 `image_gen`。脚本保留已有中转静态 actor 请求头，配置供应商认证并将 `image_gen` 设为直接调用。该兼容方式依赖客户端实现，实际出图还需要中转支持原生 Images 接口和 `gpt-image-2`。

- [官方生图入口](https://learn.chatgpt.com/docs/image-generation)
- [独立 profile 与配置层](https://learn.chatgpt.com/docs/config-file/config-advanced#profiles)
- [配置字段参考](https://learn.chatgpt.com/docs/config-file/config-reference)
- [本项目验证记录](verification.zh-CN.md)

## Responses Lite 自检

只检查请求顶层 `tools` 可能漏判工具声明。官方 rust-v0.153.4 的
`build_responses_request()` 在模型启用 Responses Lite 时，会将工具定义放到
`input` 内 `type = additional_tools`、`role = developer` 的项中，顶层 tools 不提供。
因此，自检同时识别顶层工具声明和 `input` 中的 additional_tools 工具声明。

诊断输出记录工具声明的位置和请求结构摘要，帮助区分失败阶段。
实际检查通过之前不会提交用户配置。

## 使用

需要 Windows 本机已有 Python 3.11 或以上版本；无需额外依赖包。
双击 `check.cmd` 可在应用运行时查看当前配置与拟安装配置的 API Key 模拟结果。
安装或恢复前，请完全退出 ChatGPT/Codex（包括托盘实例）、CodexPlusPlus、CC Switch 和终端中的 Codex。
将完整 ZIP 解压到新目录，双击 `install.cmd`，或者在发布目录运行 PowerShell 启动器：

```powershell
powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -File .\codex-native-imagegen-register.ps1 -Action Install -VersionTimeoutSeconds 60
```

普通用户身份运行，不需管理员权限。只有当前安装包与 App 运行时缓存
SHA-256 相同时，才使用对应缓存后端。
`files_modified: false` 表示本次没有提交配置；已有改动不会因此自动撤销。

`status.cmd`：读安装状态。Status 不输出启动横幅，正常结果可直接作 JSON 解析。
`restore.cmd`：在退出 App 后恢复到最近一次实际写入前的状态，只处理该次安装修改过的文件。
PowerShell 启动器对应参数为 `-Action Check` / `Status` / `Restore`。
启动器直接调用随包的 `src/native_imagegen_register.py`，不再内嵌压缩源码或生成临时执行源码。顶层 `.ps1` 可使用同目录 `src/` 或展开的 `codex-native-imagegen-register/src/`；缺少源码时明确报错，不能只下载 `.ps1` 独立运行。

## 主配置与独立 profile

不传 `-Profile` 时只读取、修改 `$CODEX_HOME/config.toml`，不会猜测当前会话使用的 profile。选择 profile 的示例：

```powershell
.\check.cmd -Profile review
.\install.cmd -Profile review
```

或者使用 PowerShell 启动器：

```powershell
powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -File .\codex-native-imagegen-register.ps1 -Action Check -Profile review
powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -File .\codex-native-imagegen-register.ps1 -Action Install -Profile review
```

源码入口为 `py -3 src/native_imagegen_register.py check --profile review --backend "应用自带 codex.exe 的绝对路径"`。通过 `-CodexHome` / `--home` 可显式指定配置目录。

`review` 对应 `$CODEX_HOME/review.config.toml`。按主配置、独立 profile 的顺序合并 TOML 表；标量和数组由 profile 覆盖，未覆盖的供应商字段继续继承。模型、供应商、凭据入口和功能设置都从合并结果读取。注册补丁只写入选中的 profile，不改主配置或其他 profile。继承的 Key 已有有效入口时不会另复制到 profile。
若独立 profile 已提供完整的供应商、模型及凭据入口，允许主配置文件不存在，不会额外创建主配置。

profile 名称只允许英文字母、数字、连字符和下划线；不存在的文件、路径穿越、无效 TOML 或旧的 `profile` / `[profiles.*]` 会明确停止。旧格式需要先按官方说明迁移到独立文件，再显式选择；本工具不自动迁移或猜测旧配置的用途。

若主配置中存在需删除的 actor header 大小写重复项或环境变量覆盖，独立 profile 不能通过省略字段来删除继承值。此时脚本停止并要求先清理主配置中的该项，不悄悄修改共享配置。

安装脚本的 `-Profile` 只选择要处理的文件，不会激活应用的 profile。CLI 实测需另用 `codex --profile review`。桌面端是否加载独立 profile 由客户端决定；本机检查不能证明桌面端已选择该文件。项目 `.codex/config.toml` 和应用启动参数等更高优先级覆盖不在本工具的修改或自检范围内。

## 重复安装与恢复

每次安装都重新读取当前主配置、所选独立 profile（若有）和 `auth.json`，不要求它们与旧安装快照相同。
已更换供应商、模型、地址、Key 或更新登录状态时，直接重新执行安装即可。

安装只在明确选定的主配置或 profile 中补齐供应商及生图兼容设置：

- `requires_openai_auth = false`。
- 保留已有非空静态 actor header 值，缺失或为空时补入兼容标记。同值的大小写重复项会合并，多个不同的非空值会触发报错。清理该 header 的环境变量覆盖，其他 headers 保留。
- `features.image_generation = true`。
- `features.code_mode.direct_only_tool_namespaces` 包含且仅包含一个 `image_gen`，保留其他 namespace 及其顺序。

供应商、模型、`base_url`、现有 Key、审批与沙箱设置及其他配置值保持不变。
已有 `env_key` 或显式 bearer 时保留原有凭据配置。若 Key 仅存在于 API Key 模式的
`auth.json`，会把同一个 Key 补到当前供应商的 `experimental_bearer_token`，
确保 `requires_openai_auth=false` 后仍有可用的认证入口；不会更换 Key 的值。
安装不删除、不重写 `auth.json`，也不清理其中的旧登录占位数据。

自检通过后，需要写入时会新建备份，保存本次执行前的原始文件；之前的备份目录继续保留。
无需修改时不重写配置文件，也不替换已有恢复点。首次执行即无需修改时，会记录当前状态供查询与恢复。
恢复点以整个 CODEX_HOME 为单位，恢复最近一次实际写入，不是逐个 profile 独立回退。跨 profile 的无改动检查也不会替换原恢复点；此时安装结果中的 `checked_configuration` 是本次检查对象，`configuration` 和 `backup` 仍说明已有恢复记录。
无论是否保留旧脚本标记，实际键名和表头中的多余引号都会进行一次兼容性规范化并备份，
之后再次运行保持字节不变。普通表头的尾部注释移到前一行保留，避免编辑器漏认表边界。
`files_modified` 表示本次是否实际改动配置；Status 中的快照匹配结果仅供诊断，不再作为安装前提。

恢复操作撤销最近一次实际写入，保留那次安装前已有的模型、Key 和其他设置。
未被该次安装修改的文件不会恢复，因此后续更新的 `auth.json` 不会被改回旧内容。
若最近一次写入的主配置或 profile 在安装后又被编辑，恢复仍会停止；明确要覆盖时可用
`-Action Restore -ForceRestore`，脚本会先另存当前待恢复文件。历史安装记录仍可读取，
若历史安装曾修改过认证文件，则按对应记录恢复。

备份清单支持主配置、认证文件和所选 profile；旧版的两文件备份仍可恢复。Status/Restore 自动读取该清单，不接受 `-Profile`。未修改的文件不会恢复，即使之后已更新登录状态或共享主配置。

安装自检期间或写入期间主配置、认证文件或所选 profile 发生新的文件修改时，仍会停止以避免覆盖并发编辑。
未完成的安装事务、损坏的备份记录或受管限制也需要先处理；这与旧快照不一致是不同情况。

## CC Switch 兼容与已有重复表

普通字段与表头使用 `model_provider`、`base_url` 和 `[model_providers.custom]`
等常规写法，只有 TOML 语法要求时才给键名加引号。处理不依赖旧脚本注释，
覆盖全带引号、部分带引号、单引号、表头内部空格和尾部注释等写法。

规范化前后都会解析并校验配置含义一致；扫描会跳过字符串内容、数组和内联值，
不会把提示词、URL、Key 或注释中类似表头的文字当作真实配置修改。
仅需键名规范化时保留其余内容和注释；内联 provider、点号赋值、数组表或编辑器无法识别的
多行关键字段，会一次性展开为常规格式并保存原始备份，配置值保持不变。
无需再规范化时保持文件原始字节。

CC Switch 的文本编辑仍要求供应商 ID 可用常规表路径表达，例如 `custom`。
包含点号或空格、必须使用引号的特殊 ID 会保留其 TOML 含义，不会擅自改名；
这类配置不在本次保存函数兼容验证范围内，不能据此保证编辑器支持。

若文件已经包含重复表，脚本会明确报错且不写入。请在故障电脑上先备份文件，
将重复供应商段的字段合并到同一个表中，并核对冲突值；不要仅删除表头，否则字段可能归入错误的表。
TOML 解析恢复正常后，再执行安装。此修复不自动操作 CC Switch 的数据库或供应商列表。

## 自检与验证边界

生成安装计划、启动自检和提交配置前，都会检查实际待写入配置中的凭据入口。
自检沿用该配置的 `env_key` 或显式 bearer 认证方式，仅将密钥替换为本机模拟 Key；
不会为缺失凭据的配置无条件添加 bearer 再判断成功。诊断字段
`provider_authentication_route` 记录所验证的方式，不包含真实 Key 或环境变量名称。

同时识别：

- 普通 Responses：`tools` 中的 `image_gen` namespace 及其 `imagegen` function。
- Responses Lite：`input` 的 developer additional_tools 项内，同一个 namespace/function。

不会把用户文字、提示词里提到的 image_gen、MCP 名称、任意嵌套 JSON 当作工具已注册。
只有后端真实发出的工具声明中存在该工具，模拟服务才发出相应 function_call；
随后必须看到原生 Images 请求，以及匹配 call_id 的 function_call_output 中的测试图片。
图片回传检查会验证工具结果类型和图片内容，不只匹配请求里的 base64 子串。
没有跳过条件，也没有在模拟请求中凭空塞入一个不存在的工具后假报成功。

测试只使用临时配置、临时工作目录、本机模拟 Responses/Images 接口和合成 PNG。
不读取用户会话，不将真实 Key 传给检查子进程，不向真实中转发出生图请求。
测试图片不是模型生成的图片，不会当作你的生成结果交付。
检查后模拟服务退出、临时目录清理，不安装常驻服务。

自检保留有效的 `image_generation`、`defer_image_generation` 和 code mode 相关开关。真实凭据、actor 值和地址均替换为本机测试值。`app-server` 在独立临时目录中使用合成 API Key，经 `account/read`、`thread/start`、`turn/start` 发起会话，检查 `imageGeneration` 项和回合完成事件。`exec` 使用另一台回环模拟服务单独完成图片往返。

profile 检查会在临时 CODEX_HOME 中创建主配置与独立文件，实际通过 `codex --profile <名称> exec` 验证加载及继承。`app-server` 使用合并后的临时扁平副本。桌面 UI 的 profile 选择仍需实测。

本机模拟只覆盖 HTTP/SSE，将临时供应商的 WebSocket 关闭；原用户设置保留。不会覆盖完整用户配置、项目覆盖层、真实中转 WebSocket、参考图编辑接口或桌面 UI。输出用以下字段明确范围：

- `configuration_scope`：`user_base` 或 `user_profile`。
- `sanitized_effective_config_tested`：是否使用脱敏后的有效功能配置。
- `profile_loader_tested` / `profile_inheritance_tested`：本次是否已通过独立 profile 发出模型请求。
- `account_probe_uses_flattened_config`：账号检查是否使用临时扁平副本。
- `transport_tested: "http_sse"`，`websocket_tested: false`，`project_overrides_tested: false`。

## 如何看输出

状态包括：

- `NOT_APPLIED_BACKEND_START_FAILED`：启动或来源校验失败，未提交配置。
- `NOT_APPLIED_NATIVE_PROBE_FAILED`：未通过原生工具往返检查，未提交配置。
- `INSTALLED_NATIVE_PROBE_PASSED`：原生后端本机检查通过，已备份并写入配置。
- `CHECK_PASSED` 表示拟安装配置通过。查看 `message` 和 `configuration.configuration_change_needed` 判断是否需要安装。

`local_native_probe.current_api_key_probe` 记录 Check 对当前配置进行的 API Key 登录模拟，`app_server_probe` 记录拟安装配置的桌面协议结果，`diagnostics` 记录拟安装配置的 `exec` 结果。两份配置等价时复用同一次桌面协议检查。若当前为 `NATIVE_SCHEMA_NOT_ADVERTISED` 而其余两项通过，可退出应用后运行 `install.cmd`。`APP_SERVER_TURN_INCOMPLETE` 表示回合未正常完成，`APP_SERVER_IMAGE_ITEM_MISSING` 表示缺少已完成的图片事件。

`local_native_probe.diagnostics` 只输出计数、固定枚举和布尔值：

| 字段 | 用途 |
| --- | --- |
| `responses_request_count` | 实际截获多少个本机 Responses 请求 |
| `native_schema_locations` | 在 `tools` 还是 `input.additional_tools.tools` 找到原生工具 |
| `wire_formats_seen` | 观察到的普通或 Lite 工具容器，不推断真实中转支持情况 |
| `request_shapes` | 每个请求工具容器的数量和位置，不含模型、输入正文、描述或密钥 |
| `native_tool_call_issued` | 模拟服务是否已基于后端声明发出原生工具调用 |
| `native_tool_output_seen` | 是否看到相同 call_id 的工具结果 |
| `tool_output_error_class` | 必要时只给预定义错误分类，不输出原文 |
| `stage` | 以下失败阶段或本机往返通过 |

`stage` 可能为：

- `NO_RESPONSES_REQUEST_CAPTURED`：没有截获模型请求，不能认定工具未注册。
- `NATIVE_SCHEMA_NOT_ADVERTISED`：有请求，但在支持的两种工具容器中都没找到原生工具。
- `NATIVE_TOOL_CALL_DID_NOT_REACH_IMAGES`：工具声明已看到，但调用未到达模拟图片接口。
- `IMAGE_RESULT_NOT_RETURNED_TO_MODEL`：模拟图片接口已调用，但没有看到匹配的图片工具结果。
- `LOCAL_NATIVE_ROUNDTRIP_PASSED`：本机完整往返通过，仍不代表真实中转或桌面 UI 测试通过。
- `PROBE_ERROR` / `EXEC_EXIT_NOT_ZERO`：检查发生错误或后端非零退出。

若仍失败，可以分享 `local_native_probe` 整段。不要分享 config.toml、auth.json、
备份文件或真实 API 日志。安装成功后的其他字段可能包含本地备份路径。

## 兼容配置与风险

只对当前供应商增加/设置注册兼容项：requires_openai_auth=false，
features.image_generation=true，features.code_mode.direct_only_tool_namespaces 加入 image_gen，
以及已有的 `x-openai-actor-authorization` 静态值或脚本补充的非凭据标记。
不更换模型 ID，不编造模型图像能力，不修改应用二进制，不关闭用户的审批或沙箱。

脚本补充的 actor 标记仅用于本机工具注册，可能出现在普通聊天及图片请求中。中转需要忽略或去除脚本补充的标记，否则中转或上游可能拒绝请求。
这不是官方支持承诺，不能保证任意 App/中转兼容。

保留现有环境变量或显式 bearer；Key 仅位于 API Key 模式的 auth.json 时，
将原值补到当前 provider，原 auth.json 仍保持不变。
配置和备份可能含明文 Key，不要分享。
已有供应商凭据时，不依赖、不改写其他登录状态。需要从认证文件读取 Key 时，
受管登录限制、密钥库状态或凭据来源歧义仍会停止，而不是猜选或绕过。
官方不推荐直接在 TOML 中存放 `experimental_bearer_token`，优先使用 `env_key`。本工具保留现有凭据方式；仅 auth.json 含 Key 时仍兼容补齐显式 bearer，不自动创建环境变量或更换认证来源。
需要补齐字段时保留目标文件其他 TOML 配置值，但排版/注释会重写，原始字节先备份；
无需修改时保持文件原始字节。

本机检查使用相同模型 ID，但并非真实桌面会话；项目配置、App 覆盖参数、
缓存模型信息和服务端协议均可能改变实际结果。
安装通过后仍需重开 App、新建会话，检查原生工具调用、真实图片和中转请求。
不会将本机检查通过说成 OAuth 成功或实际中转生图已完成。

## 源码与构建

源码和构建器均在包内。在项目根目录执行 `python scripts/build_bundle.py` 生成发布文件。

## 历史协议参考

以下是旧版协议实现的固定参考，不能单独证明当前兼容性。当前版本的实际检查结果见 [验证记录](verification.zh-CN.md)。

- 模型请求将工具放入 AdditionalTools 的分支：
  https://github.com/openai/codex/blob/rust-v0.153.4/codex-rs/core/src/client.rs#L882-L930
- AdditionalTools 的 JSON 类型与 role/tools 字段：
  https://github.com/openai/codex/blob/rust-v0.153.4/codex-rs/protocol/src/models.rs#L908-L918
- Lite 工具序列化（保留 image_gen namespace）：
  https://github.com/openai/codex/blob/rust-v0.153.4/codex-rs/tools/src/tool_spec.rs#L89-L134
- 原生图片工具及其工具结果：
  https://github.com/openai/codex/blob/rust-v0.153.4/codex-rs/ext/image-generation/src/tool.rs#L549-L627
