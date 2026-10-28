# Hak Cipta (c) 2026 ZaiskyDNA (https://github.com/ZaiskyDNA). Seluruh hak dilindungi. Lihat LICENSE.
from typing import Literal, Optional

from pydantic import BaseModel


class ConnectionTestRequest(BaseModel):
    source_type: Literal["rtsp", "file"]
    source_url: str
    credential_ref: Optional[str] = None


class ConnectionTestResponse(BaseModel):
    result: Literal["ok", "auth_failed", "unreachable", "timeout"]
    width: Optional[int] = None
    height: Optional[int] = None
    fps: Optional[float] = None
