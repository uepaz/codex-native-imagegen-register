# 开发与发布

## 本地构建

使用 Python 3.11+，无需安装依赖。在仓库根目录运行：

```powershell
python scripts/build_bundle.py
```

修改业务逻辑时编辑 `src/native_imagegen_register.py`，修改 Windows 启动流程时编辑 `scripts/templates/launcher-template.ps1`。不要直接修改 `dist/` 中的生成文件；修改后重新构建。

新增需要随发布包交付的文件时，更新 `scripts/build_bundle.py` 中的 `RELEASE_FILES`。构建只将明确列出的文件写入 ZIP；不要使用整个工作目录打包。

## 验证

运行配置与事务回归测试、打包校验和 Windows 启动器冒烟测试：

```powershell
py -3 -I -X utf8 -m unittest discover -s tests -v
```

没有指定后端时，真实后端测试会明确跳过。要验证应用自带后端（不是 PATH 中另装的 CLI），指定实际绝对路径后重新运行：

```powershell
$env:NATIVE_IMAGEGEN_TEST_BACKEND = 'C:\实际应用安装目录\app\resources\codex.exe'
py -3 -I -X utf8 -m unittest discover -s tests -v
```

真实后端测试只使用临时 CODEX_HOME、合成凭据、回环模拟接口和合成 PNG；验证主配置与独立 profile 的工具往返、配置提交和恢复，不修改用户真实配置，也不调用付费生图。Windows 以外跳过 PowerShell 冒烟测试。

生成发布包后再运行 `git diff --check`。发布说明区分协议自检、桌面端实测和真实中转实测；不得用模拟通过代替后两项。当前结果记录在 `docs/verification.zh-CN.md`。

## GitHub 提交

提交前检查：

```powershell
git status --short
git diff --check
```

确认暂存清单只包含源码、模板、测试、文档和仓库配置。`dist/`、本地凭据、独立 profile、安装备份和运行日志已由 `.gitignore` 排除。

## 发布

1. 从通过测试的提交构建，核对 ZIP 文件清单及包内外 SHA-256。
2. 推送 `main`，为同一提交创建 `release-YYYY-MM-DD` 标签。
3. 将 `dist/` 顶层的 `.ps1`、`.zip` 和 `SHA256SUMS.txt` 上传为 GitHub Release 附件。引导用户下载完整 ZIP，单独的 `.ps1` 需要配套源码。
4. 在发布说明中写明测试环境和中转实测范围。发布后核对标签指向、附件和校验值。

本项目采用 [MIT License](LICENSE)。发布包包含许可证，分发时请保留版权声明和许可文本。
