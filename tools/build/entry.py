"""PyInstaller 入口脚本：默认启动 Web 工作台，``--cli`` 转发 CLI。"""

from tia_review.app import main

if __name__ == "__main__":
    raise SystemExit(main())
