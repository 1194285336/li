"""商品模型定义"""

from enum import Enum
from datetime import datetime
from dataclasses import dataclass, field
from typing import Optional


class Platform(Enum):
    """电商平台枚举"""
    JD = "jd"           # 京东
    TAOBAO = "taobao"   # 淘宝/天猫
    PDD = "pdd"         # 拼多多
    DOUYIN = "douyin"   # 抖音电商

    @classmethod
    def from_str(cls, value: str) -> "Platform":
        """从字符串转换"""
        mapping = {
            "jd": cls.JD,
            "京东": cls.JD,
            "taobao": cls.TAOBAO,
            "淘宝": cls.TAOBAO,
            "天猫": cls.TAOBAO,
            "tmall": cls.TAOBAO,
            "pdd": cls.PDD,
            "拼多多": cls.PDD,
            "pinduoduo": cls.PDD,
            "douyin": cls.DOUYIN,
            "抖音": cls.DOUYIN,
        }
        return mapping.get(value.lower(), None)


@dataclass
class Product:
    """商品信息"""
    id: Optional[int] = None
    platform: Platform = None
    sku_id: str = ""            # 平台SKU ID
    name: str = ""              # 商品名称
    url: str = ""               # 商品链接
    image_url: str = ""         # 商品图片
    shop_name: str = ""         # 店铺名称
    category: str = ""          # 商品分类
    group_id: Optional[int] = None  # 所属商品组ID（用于跨平台映射）
    is_active: bool = True      # 是否启用追踪
    created_at: datetime = field(default_factory=datetime.now)
    updated_at: datetime = field(default_factory=datetime.now)

    @property
    def platform_name(self) -> str:
        """获取平台中文名"""
        names = {
            Platform.JD: "京东",
            Platform.TAOBAO: "淘宝",
            Platform.PDD: "拼多多",
            Platform.DOUYIN: "抖音",
        }
        return names.get(self.platform, "未知")

    def to_dict(self) -> dict:
        """转换为字典"""
        return {
            "id": self.id,
            "platform": self.platform.value if self.platform else None,
            "sku_id": self.sku_id,
            "name": self.name,
            "url": self.url,
            "image_url": self.image_url,
            "shop_name": self.shop_name,
            "category": self.category,
            "group_id": self.group_id,
            "is_active": self.is_active,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Product":
        """从字典创建"""
        return cls(
            id=data.get("id"),
            platform=Platform(data["platform"]) if data.get("platform") else None,
            sku_id=data.get("sku_id", ""),
            name=data.get("name", ""),
            url=data.get("url", ""),
            image_url=data.get("image_url", ""),
            shop_name=data.get("shop_name", ""),
            category=data.get("category", ""),
            group_id=data.get("group_id"),
            is_active=data.get("is_active", True),
            created_at=datetime.fromisoformat(data["created_at"]) if data.get("created_at") else datetime.now(),
            updated_at=datetime.fromisoformat(data["updated_at"]) if data.get("updated_at") else datetime.now(),
        )
