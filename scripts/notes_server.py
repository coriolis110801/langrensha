"""单进程无自动重载启动 127.0.0.1:18766 服务，不触碰 db.sqlite3。"""

import os
import signal
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def main():
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "werewolf_game.settings")
    signal.signal(signal.SIGTERM, lambda *_args: sys.exit(0))

    import django

    django.setup()
    from django.contrib.staticfiles.management.commands.runserver import Command

    cmd = Command()
    cmd.check_migrations = lambda: None
    cmd.handle(
        addrport="127.0.0.1:18766",
        use_reloader=False,
        use_threading=True,
        use_ipv6=False,
        use_static_handler=True,
        insecure_serving=False,
        skip_checks=True,
        verbosity=1,
    )


if __name__ == "__main__":
    main()
