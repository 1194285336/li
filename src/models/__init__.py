"""数据模型"""

from .product import Product, Platform
from .price_record import PriceRecord
from .sku_mapping import SKUMapping, ProductGroup

__all__ = ["Product", "Platform", "PriceRecord", "SKUMapping", "ProductGroup"]
