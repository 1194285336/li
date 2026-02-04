"""价格记录模型"""

from datetime import datetime
from dataclasses import dataclass, field
from typing import Optional
from decimal import Decimal


@dataclass
class PriceRecord:
    """价格记录"""
    id: Optional[int] = None
    product_id: int = 0                     # 商品ID
    price: Decimal = Decimal("0")           # 当前价格
    original_price: Decimal = Decimal("0")  # 原价
    discount_price: Decimal = Decimal("0")  # 优惠后价格
    coupon_info: str = ""                   # 优惠券信息
    promotion_info: str = ""                # 促销信息
    stock_status: str = ""                  # 库存状态
    sales_count: int = 0                    # 销量
    review_count: int = 0                   # 评价数
    crawled_at: datetime = field(default_factory=datetime.now)

    @property
    def discount_rate(self) -> float:
        """计算折扣率"""
        if self.original_price and self.original_price > 0:
            return float(self.price / self.original_price)
        return 1.0

    @property
    def discount_amount(self) -> Decimal:
        """计算优惠金额"""
        return self.original_price - self.price

    def to_dict(self) -> dict:
        """转换为字典"""
        return {
            "id": self.id,
            "product_id": self.product_id,
            "price": str(self.price),
            "original_price": str(self.original_price),
            "discount_price": str(self.discount_price),
            "coupon_info": self.coupon_info,
            "promotion_info": self.promotion_info,
            "stock_status": self.stock_status,
            "sales_count": self.sales_count,
            "review_count": self.review_count,
            "crawled_at": self.crawled_at.isoformat() if self.crawled_at else None,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "PriceRecord":
        """从字典创建"""
        return cls(
            id=data.get("id"),
            product_id=data.get("product_id", 0),
            price=Decimal(str(data.get("price", 0))),
            original_price=Decimal(str(data.get("original_price", 0))),
            discount_price=Decimal(str(data.get("discount_price", 0))),
            coupon_info=data.get("coupon_info", ""),
            promotion_info=data.get("promotion_info", ""),
            stock_status=data.get("stock_status", ""),
            sales_count=data.get("sales_count", 0),
            review_count=data.get("review_count", 0),
            crawled_at=datetime.fromisoformat(data["crawled_at"]) if data.get("crawled_at") else datetime.now(),
        )
