from __future__ import annotations

import os
import sys

from rally_connect_input_csv_maker import __version__
from rally_connect_input_csv_maker.app import RallyConnectApp, main
from rally_connect_input_csv_maker.schema import bundled_icon_path, bundled_template_path


def _smoke_test() -> None:
    import openpyxl  # noqa: F401

    template_path = bundled_template_path()
    if not template_path.exists():
        raise FileNotFoundError(f"Bundled template missing: {template_path}")
    icon_path = bundled_icon_path()
    if not icon_path.exists():
        raise FileNotFoundError(f"Bundled icon missing: {icon_path}")
    print(f"Rally Connect Input CSV Maker Lite {__version__} smoke test OK")


def _gui_smoke_test() -> None:
    if sys.platform == "darwin":
        _smoke_test()
        print("macOS GUI smoke test skipped; launch the app bundle with open or Finder")
        return
    app = RallyConnectApp()
    app.update_idletasks()
    app.update()
    app.destroy()
    print(f"Rally Connect Input CSV Maker Lite {__version__} GUI smoke test OK")


if __name__ == "__main__":
    if os.environ.get("RALLY_CONNECT_GUI_SMOKE_TEST") == "1":
        _gui_smoke_test()
    elif os.environ.get("RALLY_CONNECT_SMOKE_TEST") == "1":
        _smoke_test()
    else:
        main()
