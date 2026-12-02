"""GameOVER entry point."""

import logging
import sys
from logging.handlers import RotatingFileHandler

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QMessageBox

from app.controller import ASSETS, Controller
from app.main_window import STYLE
from app.persistence import Store
from app.windows_integration import SingleInstance, Windows, current_sid, state_dir


def main():
    if sys.platform != "win32":
        raise SystemExit("GameOVER requires Windows 11.")
    app = QApplication([sys.argv[0]])
    app.setApplicationName("GameOVER")
    icon = QIcon(str(ASSETS / "GameOver.ico"))
    app.setWindowIcon(icon)
    app.setStyle("Fusion")
    app.setStyleSheet(STYLE)
    app.setQuitOnLastWindowClosed(False)
    if "--check-package" in sys.argv:
        # The build runner only validates bundled assets and the Qt platform plugin.
        audio = (ASSETS / "GameOver.mp3").read_bytes()
        return int(icon.pixmap(32, 32).isNull() or len(audio) < 1024)

    singleton = None
    store = None
    try:
        sid = current_sid()
        singleton = SingleInstance(sid)
        if not singleton.acquired:
            return 0
        folder = state_dir()
        folder.mkdir(parents=True, exist_ok=True)
        logfile = RotatingFileHandler(
            folder / "GameOVER.log", maxBytes=128_000, backupCount=1, encoding="utf-8"
        )
        logging.basicConfig(level=logging.INFO, handlers=[logfile])
        store = Store(folder / "state.sqlite3")
        controller = Controller(Windows(), store, sid)
        result = app.exec()
        del controller
        return result
    except Exception:
        logging.exception("GameOVER startup failed.")
        QMessageBox.critical(
            None, "GameOVER", "GameOVER could not open. Check the data folder for details."
        )
        return 1
    finally:
        if store:
            store.close()
        if singleton:
            singleton.close()


if __name__ == "__main__":
    sys.exit(main())
