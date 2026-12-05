"""分发版入口：默认启动本机 Web 工作台，``--cli`` 则转发到 CLI。

PyInstaller 打包后 ``sys.executable`` 就是本程序，Web 界面调用解析/检查时
会通过 ``--cli`` 再回到这里执行命令行，因此不需要用户另装 Python。
"""

from __future__ import annotations

import sys


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if args and args[0] == "--cli":
        from .cli import main as cli_main

        return cli_main(args[1:])
    from .web import main as web_main

    return web_main(args)


if __name__ == "__main__":
    raise SystemExit(main())
