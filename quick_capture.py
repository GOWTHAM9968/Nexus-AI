
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QMessageBox


def quick_capture(window, callback):

    screen = QApplication.primaryScreen()

    if screen is None:
        QMessageBox.warning(
            window,
            "Capture Error",
            "No screen detected."
        )
        return

    window.showMinimized()

    def capture():

        try:
            pixmap = screen.grabWindow(0)

            if pixmap.isNull():
                raise RuntimeError(
                    "Screen capture failed."
                )

            QApplication.clipboard().setImage(
                pixmap.toImage()
            )

        except Exception as error:

            window.showNormal()

            QMessageBox.warning(
                window,
                "Capture Error",
                str(error)
            )

            return

        window.showNormal()
        window.raise_()
        window.activateWindow()

        callback()

    QTimer.singleShot(800, capture)
