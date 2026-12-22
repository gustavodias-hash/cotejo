"""Interface entry point: ``python main.py`` or ``python main.py --demo``."""

import argparse
import sys

from core.i18n import Language


def parse_arguments(argv=None):
    parser = argparse.ArgumentParser(
        prog="cotejo",
        description="Stock, price and lead time lookups on supplier portals.",
    )
    parser.add_argument(
        "--demo",
        action="store_true",
        help="run against simulated local portals with fictional data",
    )
    parser.add_argument(
        "--smoke-test",
        action="store_true",
        help="open the program off screen, check it, close it and return 0 or 1",
    )
    parser.add_argument(
        "--lang",
        choices=[str(name) for name in Language],
        help="language of this run; without it, the saved choice or the system",
    )
    return parser.parse_args(argv)


def main(argv=None):
    arguments = parse_arguments(argv)
    if arguments.smoke_test:
        from ui.smoke_test import run

        return run()

    from core.app_state import app_state

    settings = app_state.settings
    portals = None
    try:
        if arguments.demo or settings.demo_requested:
            from demo.runtime import start_demo

            portals = start_demo(settings)
        # After the demo, which has its own saved choices.
        settings.apply_language(arguments.lang)

        from ui.application import Application

        return Application(sys.argv[:1]).run()
    finally:
        if portals is not None:
            portals.stop()


if __name__ == "__main__":
    raise SystemExit(main())
