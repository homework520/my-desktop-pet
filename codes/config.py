# codes/config.py
import json
import os
import sys
from pathlib import Path

from dotenv import load_dotenv


# ============================================================
# 项目路径
# ============================================================

def _is_macos_app() -> bool:
    """判断当前是否运行在 macOS 的 .app 包内。"""
    if sys.platform != "darwin":
        return False
    exe = Path(sys.executable).resolve()
    return (
        exe.parent.name == "MacOS"
        and exe.parent.parent.name == "Contents"
    )


def _frozen_base_dir() -> Path:
    """
    打包后的外部目录。

    Windows 是 exe 所在目录；
    macOS 是 .app 所在的目录（方便把 .env 和 persona 放在 .app 旁边）。
    """
    exe = Path(sys.executable).resolve()
    if _is_macos_app() and len(exe.parents) > 3:
        return exe.parents[3]
    return exe.parent


def _bundle_dirs() -> list[Path]:
    """PyInstaller 可能把资源放在不同目录，按顺序查找。"""
    exe = Path(sys.executable).resolve()
    dirs = [exe.parent]

    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        dirs.insert(0, Path(meipass))

    if _is_macos_app():
        contents = exe.parent.parent
        dirs.extend(
            [
                contents / "Resources",
                contents / "Frameworks",
                contents / "MacOS",
            ]
        )

    dirs.append(exe.parent / "_internal")

    unique = []
    for path in dirs:
        if path not in unique:
            unique.append(path)
    return unique


def _project_dir() -> Path:
    """开发时是仓库根目录；打包后是 exe / .app 所在目录。"""
    if getattr(sys, "frozen", False):
        return _frozen_base_dir()
    return Path(__file__).resolve().parent.parent


def _resource_dir() -> Path:
    """图片等随程序分发的资源目录。"""
    if getattr(sys, "frozen", False):
        for directory in _bundle_dirs():
            if (directory / "pictures").exists():
                return directory
        return _frozen_base_dir()
    return _project_dir()


def _persona_dir() -> Path:
    """
    人设目录。

    打包后优先读外部 persona，方便改完立刻生效；
    没有的话再回退到程序内置的那一份。
    """
    if getattr(sys, "frozen", False):
        user_persona = _frozen_base_dir() / "persona"
        if user_persona.exists():
            return user_persona
        for directory in _bundle_dirs():
            bundled = directory / "persona"
            if bundled.exists():
                return bundled
        return user_persona
    return _project_dir() / "persona"


BASE_DIR = _project_dir()
RESOURCE_DIR = _resource_dir()
PERSONA_DIR = _persona_dir()


def _script_path() -> Path:
    """
    剧本原文（清洗后）。打包后优先读 exe 同级的 script 目录。
    文件不存在时检索自动禁用，不影响启动。
    """
    if getattr(sys, "frozen", False):
        exe_dir = Path(sys.executable).resolve().parent
        for candidate in (
            exe_dir / "script" / "原文清洗.txt",
            exe_dir / "_internal" / "script" / "原文清洗.txt",
            # macOS：把 script 文件夹放在 .app 旁边也能被读到
            _frozen_base_dir() / "script" / "原文清洗.txt",
        ):
            if candidate.exists():
                return candidate
        return exe_dir / "script" / "原文清洗.txt"
    return _project_dir() / "persona_v2" / "原文清洗.txt"


SCRIPT_PATH = _script_path()

# ============================================================
# 用户配置（密钥等）
# ============================================================
#
# 打包给别人用的时候，让对方在第一次启动时填密钥，
# 存到系统给应用放配置的地方，不要放在 .app 里面——
# .app 是只读的，而且下次覆盖安装就丢了。

APP_DIR_NAME = "喜结连李"


def _user_config_dir() -> Path:
    """系统里存用户配置的目录。"""
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / APP_DIR_NAME
    if sys.platform == "win32":
        base = os.getenv("APPDATA")
        if base:
            return Path(base) / APP_DIR_NAME
        return Path.home() / "AppData" / "Roaming" / APP_DIR_NAME
    return Path.home() / ".config" / APP_DIR_NAME


USER_CONFIG_DIR = _user_config_dir()
USER_CONFIG_PATH = USER_CONFIG_DIR / "config.json"


def read_user_config() -> dict:
    """读用户配置。文件不存在或坏了都返回空字典，不要影响启动。"""
    try:
        with open(USER_CONFIG_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def write_user_config(data: dict) -> bool:
    try:
        USER_CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        with open(USER_CONFIG_PATH, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        return True
    except Exception:
        return False


def save_api_key(key: str) -> bool:
    """保存密钥，并立刻让本进程用上新密钥。"""
    global API_KEY
    key = (key or "").strip()
    if not key:
        return False
    data = read_user_config()
    data["api_key"] = key
    if not write_user_config(data):
        return False
    API_KEY = key
    return True


# 密钥只从环境变量 / .env / 用户配置读取，不要写进源码
load_dotenv(BASE_DIR / ".env")


def _load_api_key() -> str:
    key = os.getenv("DEEPSEEK_API_KEY", "").strip()
    if key and not key.startswith("sk-xxxx"):
        return key
    saved = str(read_user_config().get("api_key", "")).strip()
    if saved and not saved.startswith("sk-xxxx"):
        return saved
    return ""


API_KEY = _load_api_key()


def reload_api_key() -> str:
    """重新读一次密钥（用户刚在界面上填完时调用）。"""
    global API_KEY
    API_KEY = _load_api_key()
    return API_KEY


def has_api_key() -> bool:
    return bool(API_KEY)


PICTURE_DIR = RESOURCE_DIR / "pictures" / "finally"

# 待机模式使用的随机立绘目录
STANDBY_MODE_IMAGE_DIR = RESOURCE_DIR / "pictures" / "see"

# 待机模式随机立绘轮换间隔（秒）
STANDBY_ROTATE_SECONDS = 60

STANDBY_IMAGE = PICTURE_DIR / "standby.png"
SPEAKING_IMAGE = PICTURE_DIR / "speaking.png"
# 睡眠功能已注释
# SLEEPING_IMAGE = PICTURE_DIR / "sleeping.png"
FLOATING_IMAGE = PICTURE_DIR / "float.png"


# ============================================================
# DeepSeek 配置（密钥来自 .env 或用户配置，见上面的 API_KEY）
# ============================================================

API_BASE_URL = os.getenv("DEEPSEEK_API_BASE_URL", "https://api.deepseek.com").strip()
MODEL_NAME = os.getenv("DEEPSEEK_MODEL", "deepseek-chat").strip()


# ============================================================
# 对话参数
# ============================================================

# 单次回复的最大 token 数。约 100~140 汉字，
# 和气泡的打字机速度对齐，避免说太久用户已经点掉了。
MAX_TOKENS = 300

# 开机问候的最大 token 数
GREETING_MAX_TOKENS = 100

# 频率惩罚：压制「这条命是你的」这类口头禅反复循环。
# 不要调高——情绪化的语言本来就是重复的，压太狠会把话压平。
FREQUENCY_PENALTY = 0.1

# 情绪档位：被戳到痛处会升级，隔几轮没有新的刺激才回落
MOOD_ENABLED = True
MOOD_DECAY_TURNS = 2

# ============================================================
# 原文检索（RAG）
# ============================================================

# 是否按对话内容检索剧本原文。原文文件缺失时自动禁用。
RETRIEVAL_ENABLED = True

# 每轮注入几段原文
RETRIEVAL_TOP_K = 3

# 相关度低于这个值就不注入，避免硬凑一段不相干的原文
RETRIEVAL_MIN_SCORE = 1.0

# 是否按时间自动切换场景。手动切换过场景后，以手动为准。
SCENE_AUTO_ENABLED = True

# 打字速度：每个字符多少毫秒
TYPEWRITER_INTERVAL = 45

# 一句话完整显示后，存在下一句话时至少等待多久才能点击下一句
NEXT_SENTENCE_LOCK_MS = 500

# 有下一句话时，完整显示后的最长等待时间
# 这里不自动跳下一句，只允许用户点击
SENTENCE_STAY_MS = 2000

# 最后一条话显示多久后自动消失
LAST_SENTENCE_STAY_MS = 3000

# 淡出动画
FADE_OUT_DURATION_MS = 500


# ============================================================
# 桌宠界面
# ============================================================

PET_WIDTH = 360
PET_HEIGHT = 620

IMAGE_WIDTH = 360
IMAGE_HEIGHT = 360

WINDOW_OPACITY = 1.0

# 是否启动时置顶
ALWAYS_ON_TOP = True


# ============================================================
# 扩展功能
# ============================================================

# 开启后，长时间没有互动会主动说话
IDLE_CHAT_ENABLED = True

# 多久没有操作后触发主动聊天
IDLE_CHAT_SECONDS = 60

# 点击角色时是否产生互动
PET_CLICK_REACTION_ENABLED = True

# 最多保存多少轮聊天。窗口太长，模型会模仿自己前面的腔调，越聊越腻。
MAX_HISTORY = 14

# 睡眠功能已注释
# 多久没有互动后睡觉
# SLEEP_AFTER_SECONDS = 200
#
# 睡眠台词显示多久后自动收起
# SLEEP_BUBBLE_MS = 6000
