# 分发版 exe 构建

把本机只读 Web 工作台和 CLI 打成一个 `tia-review.exe`，目标机器无需安装 Python。

## 构建

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File tools\build\build_exe.ps1
```

- PyInstaller 只在构建阶段使用，默认装在 `tools/build/.venv/`，不会成为项目运行依赖。
- 首次构建需要构建机能访问 PyPI；之后可用 `-SkipInstall` 复用环境。
- 产物：`dist\tia-review.exe`（单文件，启动时自解压到临时目录）。

## 运行

- 双击 `tia-review.exe`：启动本机服务并自动打开浏览器（默认端口 8765，被占用时自动换空闲端口）。
- 指定端口 / 不自动开浏览器：

```powershell
.\dist\tia-review.exe --port 8899 --no-browser
```

- 作为 CLI 使用（Web 界面内部也走这条路）：

```powershell
.\dist\tia-review.exe --cli version-check --in C:\tx\run1
.\dist\tia-review.exe --cli parse --in C:\tx\run1 --out model
```

## 配置覆盖

`standards/` 已打包进 exe。若现场需要改规则参数而不重新打包，可在 exe 同级放一个
`standards` 目录，或设置环境变量 `TIA_REVIEW_STANDARDS` 指向它；两者优先级：

1. `TIA_REVIEW_STANDARDS`
2. exe 同级 `standards\`
3. exe 内置 `standards`

`model`、`rpt`、`检查结果`、`projects` 等相对路径以 exe 所在目录为基准。

## 发布

推送 `v*` 标签，或在 Actions 里手动运行 `release` 工作流并填写标签，即可在
GitHub Release 中自动生成 `tia-review.exe` 与 `tia-review.exe.sha256`。
工作流会先跑全量测试，再打包发布。

```powershell
git tag v0.2.0
git push origin v0.2.0
```

## 说明

- 构建产物和构建环境已在 `.gitignore` 中排除，不提交进仓库。
- 仅监听 `127.0.0.1`，不上传任何工程文件。
