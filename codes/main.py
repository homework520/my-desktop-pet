# codes/main.py

import sys

from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QMessageBox,
)

import config
from api_client import DeepSeekClient
from persona import PersonaStore
from pet_window import PetWindow
from setup_dialog import ApiKeyDialog


def _setup_logging():
    """
    打包后没有控制台，print 出去的东西全丢了。

    出问题时让人能找到一个日志文件，比让用户描述现象有用得多。
    """
    if not getattr(sys, "frozen", False):
        return

    try:
        log_dir = config.USER_CONFIG_DIR / "logs"
        log_dir.mkdir(parents=True, exist_ok=True)
        handle = open(
            log_dir / "app.log",
            "a",
            encoding="utf-8",
            buffering=1,
        )
        sys.stdout = handle
        sys.stderr = handle
    except Exception:
        pass


def _ask_for_key() -> bool:
    """第一次打开时问密钥。返回 False 表示用户放弃了。"""

    dialog = ApiKeyDialog(first_run=True)

    if dialog.exec() == QDialog.Accepted:
        return True

    QMessageBox.information(
        None,
        "还差一步",
        "没有密钥，桌宠就说不了话。\n"
        "下次打开还会再问你一次，也可以从菜单栏的图标里重新填写。",
    )
    return False


def main():

    _setup_logging()

    app = QApplication(sys.argv)

    app.setQuitOnLastWindowClosed(
        False
    )

    # --------------------------------------------------------
    # 密钥：没有就先问
    # --------------------------------------------------------

    if not config.has_api_key():
        if not _ask_for_key():
            return 0

    # --------------------------------------------------------
    # 创建人设与 AI
    # --------------------------------------------------------

    try:

        persona = PersonaStore()
        api_client = DeepSeekClient(persona)

    except Exception as e:

        print(e)
        QMessageBox.critical(
            None,
            "启动失败",
            str(e),
        )
        return 1

    app.setApplicationName(
        persona.persona.app_name
    )

    app.setApplicationDisplayName(
        persona.persona.app_name
    )

    # --------------------------------------------------------
    # 创建桌宠
    # --------------------------------------------------------

    window = PetWindow(
        api_client
    )

    # 默认放到屏幕右下角
    screen = (
        app.primaryScreen()
        .availableGeometry()
    )

    x = (
        screen.right()
        - window.width()
        - 30
    )

    y = (
        screen.bottom()
        - window.height()
        - 30
    )

    window.move(
        x,
        y,
    )

    window.show()

    # --------------------------------------------------------
    # 启动
    # --------------------------------------------------------

    return app.exec()


if __name__ == "__main__":
    sys.exit(
        main()
    )
