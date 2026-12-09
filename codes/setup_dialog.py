# codes/setup_dialog.py

"""
首次启动时让用户填 DeepSeek 密钥的窗口。

为什么要有这个东西：
打包给别人用的时候，对方不懂什么叫 .env，也不知道怎么建隐藏文件。
所以密钥改成在界面上填，填完存到系统的用户配置目录里。
"""

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
)

import config
from api_client import test_api_key

KEY_URL = "https://platform.deepseek.com/api_keys"


class _KeyTestWorker(QThread):
    """在后台线程里试密钥，避免界面卡住。"""

    finished_with_result = Signal(bool, str)

    def __init__(self, key, parent=None):
        super().__init__(parent)
        self.key = key

    def run(self):
        try:
            ok, message = test_api_key(self.key)
        except Exception as e:
            ok, message = False, str(e)
        self.finished_with_result.emit(ok, message)


class ApiKeyDialog(QDialog):
    """填密钥的窗口。"""

    def __init__(self, client=None, parent=None, first_run=False):

        super().__init__(parent)

        self._worker = None
        self._saved_key = ""

        self.setWindowTitle("喜结连李 · 填写密钥")
        self.setWindowFlag(Qt.WindowStaysOnTopHint, True)
        self.setMinimumWidth(460)
        self.setModal(True)

        self._build_ui(first_run)
    # --------------------------------------------------------

    def _build_ui(self, first_run):

        layout = QVBoxLayout(self)
        layout.setContentsMargins(26, 22, 26, 20)
        layout.setSpacing(12)

        title = QLabel(
            "先填一个 DeepSeek 密钥" if first_run else "重新填写 DeepSeek 密钥"
        )
        title.setStyleSheet(
            "font-size: 17px; font-weight: 600; color: #4A3F3A;"
        )
        layout.addWidget(title)

        intro = QLabel(
            "桌宠说话要用 DeepSeek 的接口，需要你自己的密钥。"
            "填一次就行，以后打开不用再填。"
        )
        intro.setWordWrap(True)
        intro.setStyleSheet("color: #6B5D57; font-size: 13px;")
        layout.addWidget(intro)

        steps = QLabel(
            "1. 打开 <a href='%s'>platform.deepseek.com</a> 注册并登录<br>"
            "2. 左边点「API keys」，再点「创建 API key」<br>"
            "3. 复制那串以 sk- 开头的字符，粘贴到下面"
            % KEY_URL
        )
        steps.setWordWrap(True)
        steps.setOpenExternalLinks(True)
        steps.setStyleSheet(
            "color: #6B5D57; font-size: 13px; background: #FFF6F1;"
            "border: 1px solid #F0DDD4; border-radius: 10px; padding: 10px;"
        )
        layout.addWidget(steps)

        self.key_edit = QLineEdit()
        self.key_edit.setPlaceholderText("sk-...")
        self.key_edit.setMinimumHeight(38)
        self.key_edit.setStyleSheet(
            "QLineEdit { border: 1px solid #E3CFC7; border-radius: 9px;"
            "padding: 6px 10px; font-size: 14px; background: #FFFFFF; }"
            "QLineEdit:focus { border: 1px solid #E8A98F; }"
        )
        layout.addWidget(self.key_edit)

        self.status = QLabel("")
        self.status.setWordWrap(True)
        self.status.setStyleSheet("font-size: 12px; color: #A08B84;")
        layout.addWidget(self.status)

        buttons = QHBoxLayout()
        buttons.setSpacing(10)

        self.later_button = QPushButton("稍后再说")
        self.later_button.setMinimumHeight(36)
        self.later_button.clicked.connect(self.reject)

        self.save_button = QPushButton("测试并保存")
        self.save_button.setMinimumHeight(36)
        self.save_button.setDefault(True)
        self.save_button.clicked.connect(self._on_save)

        buttons.addStretch()
        buttons.addWidget(self.later_button)
        buttons.addWidget(self.save_button)

        layout.addLayout(buttons)

        self.key_edit.returnPressed.connect(self._on_save)

    # --------------------------------------------------------

    def saved_key(self) -> str:
        return self._saved_key

    def _on_save(self):

        key = self.key_edit.text().strip()

        if not key:
            self._set_status("还没有填密钥。", error=True)
            return

        if not key.startswith("sk-"):
            self._set_status(
                "DeepSeek 的密钥一般以 sk- 开头，请检查是不是复制错了。",
                error=True,
            )
            return

        if len(key) < 20:
            self._set_status("这串字符太短了，可能没复制完整。", error=True)
            return

        self._set_busy(True)
        self._set_status("正在测试这个密钥……")

        self._worker = _KeyTestWorker(key, self)
        self._worker.finished_with_result.connect(
            lambda ok, msg: self._on_test_done(ok, msg, key)
        )
        self._worker.start()

    def _on_test_done(self, ok, message, key):

        self._set_busy(False)

        if not ok:
            self._set_status(message, error=True)
            return

        self._finish(key)

    def _finish(self, key):

        if not config.save_api_key(key):
            self._set_status(
                "密钥没法保存到磁盘，请检查磁盘权限。", error=True
            )
            return

        self._saved_key = key
        self.accept()

    def _set_busy(self, busy):

        self.save_button.setEnabled(not busy)
        self.key_edit.setEnabled(not busy)
        self.later_button.setEnabled(not busy)
        self.save_button.setText("测试中…" if busy else "测试并保存")

    def _set_status(self, text, error=False):

        self.status.setText(text)
        self.status.setStyleSheet(
            "font-size: 12px; color: %s;" % ("#C0503C" if error else "#6E8B6B")
        )
