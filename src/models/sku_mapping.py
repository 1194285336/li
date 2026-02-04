"""SKU映射模型 - 处理不同平台同一商品的映射关系"""

from datetime import datetime
from dataclasses import dataclass, field
from typing import Optional, List
from .product import Platform


@dataclass
class ProductGroup:
    """商品组 - 表示同一个实际商品在不同平台的集合"""
    id: Optional[int] = None
    name: str = ""                          # 商品组名称（统一名称）
    brand: str = ""                         # 品牌
    model: str = ""                         # 型号
    specification: str = ""                 # 规格
    description: str = ""                   # 描述
    category: str = ""                      # 分类
    tags: str = ""                          # 标签（逗号分隔）
    is_active: bool = True
    created_at: datetime = field(default_factory=datetime.now)
    updated_at: datetime = field(default_factory=datetime.now)

    def to_dict(self) -> dict:
        """转换为字典"""
        return {
            "id": self.id,
            "name": self.name,
            "brand": self.brand,
            "model": self.model,
            "specification": self.specification,
            "description": self.description,
            "category": self.category,
            "tags": self.tags,
            "is_active": self.is_active,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "ProductGroup":
        """从字典创建"""
        return cls(
            id=data.get("id"),
            name=data.get("name", ""),
            brand=data.get("brand", ""),
            model=data.get("model", ""),
            specification=data.get("specification", ""),
            description=data.get("description", ""),
            category=data.get("category", ""),
            tags=data.get("tags", ""),
            is_active=data.get("is_active", True),
            created_at=datetime.fromisoformat(data["created_at"]) if data.get("created_at") else datetime.now(),
            updated_at=datetime.fromisoformat(data["updated_at"]) if data.get("updated_at") else datetime.now(),
        )


@dataclass
class SKUMapping:
    """SKU映射记录 - 记录平台SKU与商品组的映射关系"""
    id: Optional[int] = None
    group_id: int = 0                       # 商品组ID
    platform: Platform = None               # 平台
    platform_sku_id: str = ""               # 平台SKU ID
    product_id: Optional[int] = None        # 关联的商品ID
    is_primary: bool = False                # 是否为该组的主要SKU
    match_confidence: float = 1.0           # 匹配置信度 (0-1)
    match_method: str = ""                  # 匹配方式: manual/auto/barcode
    notes: str = ""                         # 备注
    created_at: datetime = field(default_factory=datetime.now)

    def to_dict(self) -> dict:
        """转换为字典"""
        return {
            "id": self.id,
            "group_id": self.group_id,
            "platform": self.platform.value if self.platform else None,
            "platform_sku_id": self.platform_sku_id,
            "product_id": self.product_id,
            "is_primary": self.is_primary,
            "match_confidence": self.match_confidence,
            "match_method": self.match_method,
            "notes": self.notes,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "SKUMapping":
        """从字典创建"""
        return cls(
            id=data.get("id"),
            group_id=data.get("group_id", 0),
            platform=Platform(data["platform"]) if data.get("platform") else None,
            platform_sku_id=data.get("platform_sku_id", ""),
            product_id=data.get("product_id"),
            is_primary=data.get("is_primary", False),
            match_confidence=data.get("match_confidence", 1.0),
            match_method=data.get("match_method", ""),
            notes=data.get("notes", ""),
            created_at=datetime.fromisoformat(data["created_at"]) if data.get("created_at") else datetime.now(),
        )


class SKUMappingService:
    """SKU映射服务 - 提供映射管理功能"""

    def __init__(self, db):
        self.db = db

    async def create_group(self, name: str, brand: str = "", model: str = "",
                           specification: str = "", category: str = "") -> ProductGroup:
        """创建商品组"""
        group = ProductGroup(
            name=name,
            brand=brand,
            model=model,
            specification=specification,
            category=category,
        )
        return await self.db.save_product_group(group)

    async def add_sku_to_group(self, group_id: int, platform: Platform,
                               platform_sku_id: str, product_id: int = None,
                               is_primary: bool = False,
                               match_method: str = "manual") -> SKUMapping:
        """将SKU添加到商品组"""
        mapping = SKUMapping(
            group_id=group_id,
            platform=platform,
            platform_sku_id=platform_sku_id,
            product_id=product_id,
            is_primary=is_primary,
            match_method=match_method,
        )
        return await self.db.save_sku_mapping(mapping)

    async def get_group_products(self, group_id: int) -> List[dict]:
        """获取商品组下的所有商品"""
        return await self.db.get_products_by_group(group_id)

    async def find_mapped_products(self, platform: Platform,
                                   platform_sku_id: str) -> List[dict]:
        """查找映射的其他平台商品"""
        mapping = await self.db.get_sku_mapping(platform, platform_sku_id)
        if not mapping:
            return []
        return await self.db.get_products_by_group(mapping.group_id)

    async def get_all_groups(self, active_only: bool = True) -> List[ProductGroup]:
        """获取所有商品组"""
        return await self.db.get_all_product_groups(active_only)
