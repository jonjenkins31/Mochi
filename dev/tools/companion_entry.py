"""Frozen companion entry point; no development checkout imports at runtime."""

import multiprocessing
import os
import sys

os.environ.setdefault("JAEGER_AGENT_NO_TOOLS", "1")
os.environ.setdefault("JAEGER_AGENT_NO_SKILLS", "1")
if __name__ == "__main__":
    multiprocessing.freeze_support()
    if "--doctor" in sys.argv:
        from core.doctor import main

        raise SystemExit(main())
    from interfaces.stdio_avatar import main

    main()
