# 项目目录结构

本仓库根目录同时承载公开源码和本机运行文件，按以下边界维护：

- 根目录的 Python、`web/`、`tests/`、`scripts/`、`docs/`：可提交的源码、测试和文档。
- `dist/`：正式便携 EXE 与运行时私用旁置。该目录不提交 Git；不要放构建临时目录、截图或测试包。
- `assets/`：本机可选资料。允许跟踪通用源码资产；`history*.json`、`history-icons/`、`catalog.zh.json`、`opgg.zh.json`、`portraits.json` 等私用/授权受限资料由 `.gitignore` 排除。
- `_archive/source-snapshots/`：历史源码副本。
- `_archive/packages/`：旧版 EXE、源码包、测试 ZIP 和通知文件。
- `_archive/build-and-checks/`：构建目录、临时 staging 和验收记录。
- `_archive/screenshots/`：界面截图。
- `_archive/local-scripts/`：机器专用部署与诊断脚本。

## 整理规则

1. 正式 EXE 发布到 `dist/`，保留旧版本；不要把测试包或隐藏 staging 留在 `dist/`。
2. 私用数据库与图片只放 `assets/` 或 `dist/` 的版本化旁置目录，不进入 Git/GitHub。
3. 可重复生成的 `__pycache__/`、`build/`、日志和临时文件直接清理，不归档。
4. 提交前运行：

```powershell
python -m unittest discover -s tests -v
python -m py_compile app.py app_window.py opgg.py tft_client.py tft_model.py win_process.py scripts/*.py
node --check web/app.js
node --check web/history.js
git diff --check
git status --short
```

5. 公共仓库不得包含真实账号标识、客户端凭据、访问令牌、本机绝对路径、私用抓取正文或未授权游戏素材。
