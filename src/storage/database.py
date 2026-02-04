"""数据库操作模块"""

import logging
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Optional, List, Dict, Any

from sqlalchemy import create_engine, Column, Integer, String, Float, Boolean, DateTime, Text, ForeignKey, Index
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, relationship
from sqlalchemy.pool import StaticPool

from ..models.product import Product, Platform
from ..models.price_record import PriceRecord
from ..models.sku_mapping import ProductGroup, SKUMapping


logger = logging.getLogger(__name__)
Base = declarative_base()


# ORM模型定义
class ProductGroupORM(Base):
    """商品组表"""
    __tablename__ = "product_groups"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(500), nullable=False)
    brand = Column(String(200), default="")
    model = Column(String(200), default="")
    specification = Column(String(500), default="")
    description = Column(Text, default="")
    category = Column(String(200), default="")
    tags = Column(String(500), default="")
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.now)
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)

    # 关联
    products = relationship("ProductORM", back_populates="group")
    sku_mappings = relationship("SKUMappingORM", back_populates="group")


class ProductORM(Base):
    """商品表"""
    __tablename__ = "products"

    id = Column(Integer, primary_key=True, autoincrement=True)
    platform = Column(String(20), nullable=False)
    sku_id = Column(String(100), nullable=False)
    name = Column(String(500), nullable=False)
    url = Column(String(1000), default="")
    image_url = Column(String(1000), default="")
    shop_name = Column(String(200), default="")
    category = Column(String(200), default="")
    group_id = Column(Integer, ForeignKey("product_groups.id"), nullable=True)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.now)
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)

    # 关联
    group = relationship("ProductGroupORM", back_populates="products")
    price_records = relationship("PriceRecordORM", back_populates="product", order_by="desc(PriceRecordORM.crawled_at)")

    # 索引
    __table_args__ = (
        Index("idx_platform_sku", "platform", "sku_id", unique=True),
        Index("idx_group_id", "group_id"),
    )


class PriceRecordORM(Base):
    """价格记录表"""
    __tablename__ = "price_records"

    id = Column(Integer, primary_key=True, autoincrement=True)
    product_id = Column(Integer, ForeignKey("products.id"), nullable=False)
    price = Column(Float, nullable=False)
    original_price = Column(Float, default=0)
    discount_price = Column(Float, default=0)
    coupon_info = Column(String(500), default="")
    promotion_info = Column(String(500), default="")
    stock_status = Column(String(100), default="")
    sales_count = Column(Integer, default=0)
    review_count = Column(Integer, default=0)
    crawled_at = Column(DateTime, default=datetime.now)

    # 关联
    product = relationship("ProductORM", back_populates="price_records")

    # 索引
    __table_args__ = (
        Index("idx_product_crawled", "product_id", "crawled_at"),
    )


class SKUMappingORM(Base):
    """SKU映射表"""
    __tablename__ = "sku_mappings"

    id = Column(Integer, primary_key=True, autoincrement=True)
    group_id = Column(Integer, ForeignKey("product_groups.id"), nullable=False)
    platform = Column(String(20), nullable=False)
    platform_sku_id = Column(String(100), nullable=False)
    product_id = Column(Integer, ForeignKey("products.id"), nullable=True)
    is_primary = Column(Boolean, default=False)
    match_confidence = Column(Float, default=1.0)
    match_method = Column(String(50), default="manual")
    notes = Column(Text, default="")
    created_at = Column(DateTime, default=datetime.now)

    # 关联
    group = relationship("ProductGroupORM", back_populates="sku_mappings")

    # 索引
    __table_args__ = (
        Index("idx_platform_sku_mapping", "platform", "platform_sku_id", unique=True),
        Index("idx_group_mapping", "group_id"),
    )


class Database:
    """数据库操作类"""

    def __init__(self, db_path: str = "data/price_tracker.db"):
        self.db_path = db_path
        self.engine = create_engine(
            f"sqlite:///{db_path}",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
            echo=False,
        )
        self.SessionLocal = sessionmaker(bind=self.engine)
        self._init_db()

    def _init_db(self):
        """初始化数据库表"""
        Base.metadata.create_all(self.engine)
        logger.info("数据库初始化完成")

    def get_session(self):
        """获取数据库会话"""
        return self.SessionLocal()

    # ==================== 商品组操作 ====================

    def save_product_group(self, group: ProductGroup) -> ProductGroup:
        """保存商品组"""
        with self.get_session() as session:
            if group.id:
                orm_obj = session.query(ProductGroupORM).get(group.id)
                if orm_obj:
                    orm_obj.name = group.name
                    orm_obj.brand = group.brand
                    orm_obj.model = group.model
                    orm_obj.specification = group.specification
                    orm_obj.description = group.description
                    orm_obj.category = group.category
                    orm_obj.tags = group.tags
                    orm_obj.is_active = group.is_active
                    orm_obj.updated_at = datetime.now()
            else:
                orm_obj = ProductGroupORM(
                    name=group.name,
                    brand=group.brand,
                    model=group.model,
                    specification=group.specification,
                    description=group.description,
                    category=group.category,
                    tags=group.tags,
                    is_active=group.is_active,
                )
                session.add(orm_obj)

            session.commit()
            group.id = orm_obj.id
            return group

    def get_product_group(self, group_id: int) -> Optional[ProductGroup]:
        """获取商品组"""
        with self.get_session() as session:
            orm_obj = session.query(ProductGroupORM).get(group_id)
            if orm_obj:
                return ProductGroup(
                    id=orm_obj.id,
                    name=orm_obj.name,
                    brand=orm_obj.brand,
                    model=orm_obj.model,
                    specification=orm_obj.specification,
                    description=orm_obj.description,
                    category=orm_obj.category,
                    tags=orm_obj.tags,
                    is_active=orm_obj.is_active,
                    created_at=orm_obj.created_at,
                    updated_at=orm_obj.updated_at,
                )
            return None

    def get_all_product_groups(self, active_only: bool = True) -> List[ProductGroup]:
        """获取所有商品组"""
        with self.get_session() as session:
            query = session.query(ProductGroupORM)
            if active_only:
                query = query.filter(ProductGroupORM.is_active == True)
            groups = query.all()
            return [
                ProductGroup(
                    id=g.id,
                    name=g.name,
                    brand=g.brand,
                    model=g.model,
                    specification=g.specification,
                    description=g.description,
                    category=g.category,
                    tags=g.tags,
                    is_active=g.is_active,
                    created_at=g.created_at,
                    updated_at=g.updated_at,
                )
                for g in groups
            ]

    # ==================== 商品操作 ====================

    def save_product(self, product: Product) -> Product:
        """保存商品"""
        with self.get_session() as session:
            # 检查是否已存在
            existing = session.query(ProductORM).filter(
                ProductORM.platform == product.platform.value,
                ProductORM.sku_id == product.sku_id,
            ).first()

            if existing:
                existing.name = product.name
                existing.url = product.url
                existing.image_url = product.image_url
                existing.shop_name = product.shop_name
                existing.category = product.category
                existing.group_id = product.group_id
                existing.is_active = product.is_active
                existing.updated_at = datetime.now()
                orm_obj = existing
            else:
                orm_obj = ProductORM(
                    platform=product.platform.value,
                    sku_id=product.sku_id,
                    name=product.name,
                    url=product.url,
                    image_url=product.image_url,
                    shop_name=product.shop_name,
                    category=product.category,
                    group_id=product.group_id,
                    is_active=product.is_active,
                )
                session.add(orm_obj)

            session.commit()
            product.id = orm_obj.id
            return product

    def get_product(self, product_id: int) -> Optional[Product]:
        """获取商品"""
        with self.get_session() as session:
            orm_obj = session.query(ProductORM).get(product_id)
            if orm_obj:
                return self._orm_to_product(orm_obj)
            return None

    def get_product_by_sku(self, platform: Platform, sku_id: str) -> Optional[Product]:
        """根据平台和SKU获取商品"""
        with self.get_session() as session:
            orm_obj = session.query(ProductORM).filter(
                ProductORM.platform == platform.value,
                ProductORM.sku_id == sku_id,
            ).first()
            if orm_obj:
                return self._orm_to_product(orm_obj)
            return None

    def get_all_products(self, active_only: bool = True) -> List[Product]:
        """获取所有商品"""
        with self.get_session() as session:
            query = session.query(ProductORM)
            if active_only:
                query = query.filter(ProductORM.is_active == True)
            return [self._orm_to_product(p) for p in query.all()]

    def get_products_by_group(self, group_id: int) -> List[Product]:
        """获取商品组下的所有商品"""
        with self.get_session() as session:
            products = session.query(ProductORM).filter(
                ProductORM.group_id == group_id
            ).all()
            return [self._orm_to_product(p) for p in products]

    def get_products_by_platform(self, platform: Platform, active_only: bool = True) -> List[Product]:
        """获取平台下的所有商品"""
        with self.get_session() as session:
            query = session.query(ProductORM).filter(ProductORM.platform == platform.value)
            if active_only:
                query = query.filter(ProductORM.is_active == True)
            return [self._orm_to_product(p) for p in query.all()]

    def _orm_to_product(self, orm_obj: ProductORM) -> Product:
        """ORM对象转换为Product"""
        return Product(
            id=orm_obj.id,
            platform=Platform(orm_obj.platform),
            sku_id=orm_obj.sku_id,
            name=orm_obj.name,
            url=orm_obj.url,
            image_url=orm_obj.image_url,
            shop_name=orm_obj.shop_name,
            category=orm_obj.category,
            group_id=orm_obj.group_id,
            is_active=orm_obj.is_active,
            created_at=orm_obj.created_at,
            updated_at=orm_obj.updated_at,
        )

    # ==================== 价格记录操作 ====================

    def save_price_record(self, record: PriceRecord) -> PriceRecord:
        """保存价格记录"""
        with self.get_session() as session:
            orm_obj = PriceRecordORM(
                product_id=record.product_id,
                price=float(record.price),
                original_price=float(record.original_price),
                discount_price=float(record.discount_price),
                coupon_info=record.coupon_info,
                promotion_info=record.promotion_info,
                stock_status=record.stock_status,
                sales_count=record.sales_count,
                review_count=record.review_count,
                crawled_at=record.crawled_at,
            )
            session.add(orm_obj)
            session.commit()
            record.id = orm_obj.id
            return record

    def get_price_history(
        self,
        product_id: int,
        start_time: datetime = None,
        end_time: datetime = None,
        limit: int = None,
    ) -> List[PriceRecord]:
        """获取价格历史"""
        with self.get_session() as session:
            query = session.query(PriceRecordORM).filter(
                PriceRecordORM.product_id == product_id
            )
            if start_time:
                query = query.filter(PriceRecordORM.crawled_at >= start_time)
            if end_time:
                query = query.filter(PriceRecordORM.crawled_at <= end_time)
            query = query.order_by(PriceRecordORM.crawled_at.desc())
            if limit:
                query = query.limit(limit)

            return [self._orm_to_price_record(r) for r in query.all()]

    def get_latest_price(self, product_id: int) -> Optional[PriceRecord]:
        """获取最新价格"""
        with self.get_session() as session:
            orm_obj = session.query(PriceRecordORM).filter(
                PriceRecordORM.product_id == product_id
            ).order_by(PriceRecordORM.crawled_at.desc()).first()
            if orm_obj:
                return self._orm_to_price_record(orm_obj)
            return None

    def get_group_price_history(
        self,
        group_id: int,
        start_time: datetime = None,
        end_time: datetime = None,
    ) -> Dict[int, List[PriceRecord]]:
        """获取商品组的价格历史"""
        products = self.get_products_by_group(group_id)
        result = {}
        for product in products:
            result[product.id] = self.get_price_history(
                product.id, start_time, end_time
            )
        return result

    def _orm_to_price_record(self, orm_obj: PriceRecordORM) -> PriceRecord:
        """ORM对象转换为PriceRecord"""
        return PriceRecord(
            id=orm_obj.id,
            product_id=orm_obj.product_id,
            price=Decimal(str(orm_obj.price)),
            original_price=Decimal(str(orm_obj.original_price)),
            discount_price=Decimal(str(orm_obj.discount_price)),
            coupon_info=orm_obj.coupon_info,
            promotion_info=orm_obj.promotion_info,
            stock_status=orm_obj.stock_status,
            sales_count=orm_obj.sales_count,
            review_count=orm_obj.review_count,
            crawled_at=orm_obj.crawled_at,
        )

    # ==================== SKU映射操作 ====================

    def save_sku_mapping(self, mapping: SKUMapping) -> SKUMapping:
        """保存SKU映射"""
        with self.get_session() as session:
            # 检查是否已存在
            existing = session.query(SKUMappingORM).filter(
                SKUMappingORM.platform == mapping.platform.value,
                SKUMappingORM.platform_sku_id == mapping.platform_sku_id,
            ).first()

            if existing:
                existing.group_id = mapping.group_id
                existing.product_id = mapping.product_id
                existing.is_primary = mapping.is_primary
                existing.match_confidence = mapping.match_confidence
                existing.match_method = mapping.match_method
                existing.notes = mapping.notes
                orm_obj = existing
            else:
                orm_obj = SKUMappingORM(
                    group_id=mapping.group_id,
                    platform=mapping.platform.value,
                    platform_sku_id=mapping.platform_sku_id,
                    product_id=mapping.product_id,
                    is_primary=mapping.is_primary,
                    match_confidence=mapping.match_confidence,
                    match_method=mapping.match_method,
                    notes=mapping.notes,
                )
                session.add(orm_obj)

            session.commit()
            mapping.id = orm_obj.id
            return mapping

    def get_sku_mapping(self, platform: Platform, platform_sku_id: str) -> Optional[SKUMapping]:
        """获取SKU映射"""
        with self.get_session() as session:
            orm_obj = session.query(SKUMappingORM).filter(
                SKUMappingORM.platform == platform.value,
                SKUMappingORM.platform_sku_id == platform_sku_id,
            ).first()
            if orm_obj:
                return SKUMapping(
                    id=orm_obj.id,
                    group_id=orm_obj.group_id,
                    platform=Platform(orm_obj.platform),
                    platform_sku_id=orm_obj.platform_sku_id,
                    product_id=orm_obj.product_id,
                    is_primary=orm_obj.is_primary,
                    match_confidence=orm_obj.match_confidence,
                    match_method=orm_obj.match_method,
                    notes=orm_obj.notes,
                    created_at=orm_obj.created_at,
                )
            return None

    def get_mappings_by_group(self, group_id: int) -> List[SKUMapping]:
        """获取商品组的所有SKU映射"""
        with self.get_session() as session:
            mappings = session.query(SKUMappingORM).filter(
                SKUMappingORM.group_id == group_id
            ).all()
            return [
                SKUMapping(
                    id=m.id,
                    group_id=m.group_id,
                    platform=Platform(m.platform),
                    platform_sku_id=m.platform_sku_id,
                    product_id=m.product_id,
                    is_primary=m.is_primary,
                    match_confidence=m.match_confidence,
                    match_method=m.match_method,
                    notes=m.notes,
                    created_at=m.created_at,
                )
                for m in mappings
            ]
