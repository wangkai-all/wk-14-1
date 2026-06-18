import uuid
import json
import hashlib
from datetime import datetime, timezone
from typing import Any, Dict, Optional
import re


def generate_id(prefix: str = "") -> str:
    return f"{prefix}{uuid.uuid4().hex[:16]}"


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def to_isoformat(dt: Optional[datetime] = None) -> str:
    if dt is None:
        dt = utc_now()
    return dt.isoformat()


def json_dumps(obj: Any, **kwargs) -> str:
    default = kwargs.pop("default", str)
    return json.dumps(obj, default=default, ensure_ascii=False, **kwargs)


def json_loads(s: str, **kwargs) -> Any:
    return json.loads(s, **kwargs)


def sha256_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def md5_hash(text: str) -> str:
    return hashlib.md5(text.encode("utf-8")).hexdigest()


VAR_PATTERN = re.compile(r"\{\{\s*([a-zA-Z_][a-zA-Z0-9_.]*)\s*\}\}")


def extract_template_variables(template: str) -> list[str]:
    return list(set(VAR_PATTERN.findall(template)))


def render_template(template: str, context: Dict[str, Any]) -> str:
    def replace_var(match):
        var_path = match.group(1)
        value = get_nested_value(context, var_path)
        return str(value) if value is not None else ""

    return VAR_PATTERN.sub(replace_var, template)


def get_nested_value(data: Dict[str, Any], path: str) -> Any:
    keys = path.split(".")
    value = data
    for key in keys:
        if isinstance(value, dict):
            value = value.get(key)
        elif isinstance(value, list) and key.isdigit():
            idx = int(key)
            value = value[idx] if 0 <= idx < len(value) else None
        else:
            return None
        if value is None:
            return None
    return value


def set_nested_value(data: Dict[str, Any], path: str, value: Any) -> None:
    keys = path.split(".")
    current = data
    for key in keys[:-1]:
        if key not in current or not isinstance(current[key], dict):
            current[key] = {}
        current = current[key]
    current[keys[-1]] = value


def deep_merge(base: Dict[str, Any], override: Dict[str, Any]) -> Dict[str, Any]:
    result = base.copy()
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = deep_merge(result[key], value)
        else:
            result[key] = value
    return result


def truncate_text(text: str, max_length: int = 200, suffix: str = "...") -> str:
    if len(text) <= max_length:
        return text
    return text[:max_length - len(suffix)] + suffix


def safe_get(d: Dict[str, Any], *keys: str, default: Any = None) -> Any:
    current = d
    for key in keys:
        if isinstance(current, dict) and key in current:
            current = current[key]
        else:
            return default
    return current


class SingletonMeta(type):
    _instances: Dict[type, Any] = {}

    def __call__(cls, *args, **kwargs):
        if cls not in cls._instances:
            cls._instances[cls] = super().__call__(*args, **kwargs)
        return cls._instances[cls]
