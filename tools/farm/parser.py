from __future__ import annotations

import re
from dataclasses import dataclass
from email import policy
from email.parser import BytesParser
from pathlib import Path
from typing import Dict, Optional, Union

_CROP_RE = re.compile(
    r'crops/(?P<slug>[a-z_]+)_s[0-9]+\.png"></div>'
    r'<span[^>]*>(?P<name>[^<]+)</span></div>'
    r'<div[^>]*>(?P<hold>\d+)</div>'
    r'<div[^>]*><span[^>]*>\$(?P<price>[0-9.]+)</span></div>'
    r'<div[^>]*>(?P<change>[^<]+)</div>'
    r'<div[^>]*>[^<]*<svg[^>]*><polyline points="(?P<trend>[^"]+)"[^>]*>'
    r'</polyline></svg></div>'
    r'<div[^>]*>(?P<yest>[^<]*)</div>'
    r'<div[^>]*>(?P<upd>[^<]+)</div>'
)

@dataclass
class CropInfo:
    slug: str
    name: str
    hold: int
    price: float
    change: str
    trend_points: str
    yest_avg: str
    update_time: str

def parse_mhtml_content(content: Union[bytes, Path]) -> Dict[str, CropInfo]:
    """解析 MHTML 或 HTML 网页文件内容，提取作物价格字典 {作物名称: CropInfo}"""
    raw_bytes: bytes
    if isinstance(content, Path):
        raw_bytes = content.read_bytes()
    else:
        raw_bytes = content

    html_str: Optional[str] = None

    # 优先尝试作为 MHTML 解析
    try:
        msg = BytesParser(policy=policy.default).parsebytes(raw_bytes)
        for part in msg.walk():
            if part.get_content_type() == "text/html":
                payload = part.get_payload(decode=True)
                if payload:
                    html_str = payload.decode("utf-8", errors="replace")
                    break
    except Exception:
        pass

    # 如果非 MHTML 复合文档或解析未果，尝试作为纯 HTML 文本处理
    if html_str is None:
        try:
            html_str = raw_bytes.decode("utf-8")
        except UnicodeDecodeError:
            html_str = raw_bytes.decode("gbk", errors="replace")

    crops: Dict[str, CropInfo] = {}
    for m in _CROP_RE.finditer(html_str):
        name = m.group("name").strip()
        crops[name] = CropInfo(
            slug=m.group("slug").strip(),
            name=name,
            hold=int(m.group("hold")),
            price=float(m.group("price")),
            change=m.group("change").strip(),
            trend_points=m.group("trend").strip(),
            yest_avg=m.group("yest").strip(),
            update_time=m.group("upd").strip(),
        )

    if not crops:
        raise ValueError("未能从上传的文件中匹配到任何作物数据，请确认是否为黑与白福利站的回收行情页归档文件。")

    return crops
