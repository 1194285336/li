"""价格统计分析模块"""

import logging
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Optional, List, Dict, Any
from dataclasses import dataclass

import pandas as pd
import numpy as np

from ..models.product import Product, Platform
from ..models.price_record import PriceRecord
from ..storage.database import Database


logger = logging.getLogger(__name__)


@dataclass
class PriceStats:
    """价格统计结果"""
    product_id: int
    product_name: str
    platform: Platform
    current_price: Decimal
    min_price: Decimal
    max_price: Decimal
    avg_price: Decimal
    price_change: Decimal       # 价格变化
    price_change_rate: float    # 价格变化率
    lowest_date: datetime       # 最低价日期
    highest_date: datetime      # 最高价日期
    data_points: int            # 数据点数量
    start_date: datetime
    end_date: datetime

    def to_dict(self) -> dict:
        return {
            "product_id": self.product_id,
            "product_name": self.product_name,
            "platform": self.platform.value if self.platform else None,
            "current_price": float(self.current_price),
            "min_price": float(self.min_price),
            "max_price": float(self.max_price),
            "avg_price": float(self.avg_price),
            "price_change": float(self.price_change),
            "price_change_rate": self.price_change_rate,
            "lowest_date": self.lowest_date.isoformat() if self.lowest_date else None,
            "highest_date": self.highest_date.isoformat() if self.highest_date else None,
            "data_points": self.data_points,
            "start_date": self.start_date.isoformat() if self.start_date else None,
            "end_date": self.end_date.isoformat() if self.end_date else None,
        }


@dataclass
class GroupPriceComparison:
    """商品组价格对比"""
    group_id: int
    group_name: str
    platforms: Dict[Platform, PriceStats]
    lowest_platform: Platform       # 当前最低价平台
    lowest_price: Decimal           # 当前最低价
    highest_platform: Platform      # 当前最高价平台
    highest_price: Decimal          # 当前最高价
    price_diff: Decimal             # 最高最低价差
    price_diff_rate: float          # 价差比例

    def to_dict(self) -> dict:
        return {
            "group_id": self.group_id,
            "group_name": self.group_name,
            "platforms": {p.value: s.to_dict() for p, s in self.platforms.items()},
            "lowest_platform": self.lowest_platform.value if self.lowest_platform else None,
            "lowest_price": float(self.lowest_price),
            "highest_platform": self.highest_platform.value if self.highest_platform else None,
            "highest_price": float(self.highest_price),
            "price_diff": float(self.price_diff),
            "price_diff_rate": self.price_diff_rate,
        }


class PriceStatistics:
    """价格统计分析服务"""

    def __init__(self, db: Database):
        self.db = db

    def get_product_stats(
        self,
        product_id: int,
        days: int = 30,
        start_time: datetime = None,
        end_time: datetime = None,
    ) -> Optional[PriceStats]:
        """获取单个商品的价格统计"""
        product = self.db.get_product(product_id)
        if not product:
            return None

        if not start_time:
            start_time = datetime.now() - timedelta(days=days)
        if not end_time:
            end_time = datetime.now()

        records = self.db.get_price_history(product_id, start_time, end_time)
        if not records:
            return None

        return self._calculate_stats(product, records, start_time, end_time)

    def get_group_comparison(
        self,
        group_id: int,
        days: int = 30,
    ) -> Optional[GroupPriceComparison]:
        """获取商品组的跨平台价格对比"""
        group = self.db.get_product_group(group_id)
        if not group:
            return None

        products = self.db.get_products_by_group(group_id)
        if not products:
            return None

        start_time = datetime.now() - timedelta(days=days)
        end_time = datetime.now()

        platform_stats: Dict[Platform, PriceStats] = {}
        for product in products:
            stats = self.get_product_stats(product.id, days=days)
            if stats:
                platform_stats[product.platform] = stats

        if not platform_stats:
            return None

        # 找出当前最低价和最高价平台
        current_prices = {p: s.current_price for p, s in platform_stats.items()}
        lowest_platform = min(current_prices, key=current_prices.get)
        highest_platform = max(current_prices, key=current_prices.get)
        lowest_price = current_prices[lowest_platform]
        highest_price = current_prices[highest_platform]
        price_diff = highest_price - lowest_price
        price_diff_rate = float(price_diff / lowest_price) if lowest_price > 0 else 0

        return GroupPriceComparison(
            group_id=group_id,
            group_name=group.name,
            platforms=platform_stats,
            lowest_platform=lowest_platform,
            lowest_price=lowest_price,
            highest_platform=highest_platform,
            highest_price=highest_price,
            price_diff=price_diff,
            price_diff_rate=price_diff_rate,
        )

    def get_price_trend_data(
        self,
        product_id: int,
        days: int = 30,
        interval: str = "day",
    ) -> pd.DataFrame:
        """获取价格趋势数据，支持不同时间粒度聚合

        Args:
            product_id: 商品ID
            days: 天数
            interval: 时间粒度 - day/hour/week

        Returns:
            DataFrame包含时间和价格列
        """
        start_time = datetime.now() - timedelta(days=days)
        records = self.db.get_price_history(product_id, start_time)

        if not records:
            return pd.DataFrame(columns=["time", "price", "original_price"])

        # 转换为DataFrame
        data = [{
            "time": r.crawled_at,
            "price": float(r.price),
            "original_price": float(r.original_price),
            "sales_count": r.sales_count,
        } for r in records]

        df = pd.DataFrame(data)
        df["time"] = pd.to_datetime(df["time"])
        df = df.set_index("time").sort_index()

        # 根据间隔聚合
        if interval == "hour":
            df = df.resample("H").agg({
                "price": "mean",
                "original_price": "mean",
                "sales_count": "last",
            }).dropna()
        elif interval == "day":
            df = df.resample("D").agg({
                "price": "mean",
                "original_price": "mean",
                "sales_count": "last",
            }).dropna()
        elif interval == "week":
            df = df.resample("W").agg({
                "price": "mean",
                "original_price": "mean",
                "sales_count": "last",
            }).dropna()

        return df.reset_index()

    def get_group_trend_data(
        self,
        group_id: int,
        days: int = 30,
        interval: str = "day",
    ) -> Dict[str, pd.DataFrame]:
        """获取商品组的价格趋势数据"""
        products = self.db.get_products_by_group(group_id)
        result = {}
        for product in products:
            df = self.get_price_trend_data(product.id, days, interval)
            if not df.empty:
                result[f"{product.platform.value}_{product.sku_id}"] = df
        return result

    def detect_price_alerts(
        self,
        product_id: int,
        alert_threshold: float = 0.1,
    ) -> List[Dict[str, Any]]:
        """检测价格异常变动

        Args:
            product_id: 商品ID
            alert_threshold: 价格变动阈值（比例）

        Returns:
            异常变动列表
        """
        records = self.db.get_price_history(product_id, limit=100)
        if len(records) < 2:
            return []

        alerts = []
        for i in range(len(records) - 1):
            current = records[i]
            previous = records[i + 1]

            if previous.price <= 0:
                continue

            change_rate = float((current.price - previous.price) / previous.price)

            if abs(change_rate) >= alert_threshold:
                alerts.append({
                    "type": "price_drop" if change_rate < 0 else "price_rise",
                    "current_price": float(current.price),
                    "previous_price": float(previous.price),
                    "change_rate": change_rate,
                    "current_time": current.crawled_at,
                    "previous_time": previous.crawled_at,
                })

        return alerts

    def get_lowest_price_platform(self, group_id: int) -> Optional[Dict[str, Any]]:
        """获取商品组中当前最低价的平台"""
        products = self.db.get_products_by_group(group_id)
        if not products:
            return None

        lowest = None
        for product in products:
            latest = self.db.get_latest_price(product.id)
            if latest and (lowest is None or latest.price < lowest["price"]):
                lowest = {
                    "product_id": product.id,
                    "platform": product.platform,
                    "platform_name": product.platform_name,
                    "sku_id": product.sku_id,
                    "price": latest.price,
                    "product_name": product.name,
                    "url": product.url,
                    "crawled_at": latest.crawled_at,
                }

        return lowest

    def _calculate_stats(
        self,
        product: Product,
        records: List[PriceRecord],
        start_time: datetime,
        end_time: datetime,
    ) -> PriceStats:
        """计算价格统计"""
        prices = [float(r.price) for r in records if r.price > 0]

        if not prices:
            return None

        current_price = Decimal(str(prices[0]))
        min_price = Decimal(str(min(prices)))
        max_price = Decimal(str(max(prices)))
        avg_price = Decimal(str(np.mean(prices)))

        # 找出最低价和最高价的日期
        min_record = min(records, key=lambda r: r.price if r.price > 0 else Decimal("inf"))
        max_record = max(records, key=lambda r: r.price)

        # 计算价格变化
        if len(prices) >= 2:
            first_price = Decimal(str(prices[-1]))
            price_change = current_price - first_price
            price_change_rate = float(price_change / first_price) if first_price > 0 else 0
        else:
            price_change = Decimal("0")
            price_change_rate = 0

        return PriceStats(
            product_id=product.id,
            product_name=product.name,
            platform=product.platform,
            current_price=current_price,
            min_price=min_price,
            max_price=max_price,
            avg_price=avg_price,
            price_change=price_change,
            price_change_rate=price_change_rate,
            lowest_date=min_record.crawled_at,
            highest_date=max_record.crawled_at,
            data_points=len(prices),
            start_date=start_time,
            end_date=end_time,
        )

    def generate_summary_report(
        self,
        days: int = 7,
    ) -> Dict[str, Any]:
        """生成汇总报告"""
        groups = self.db.get_all_product_groups()
        report = {
            "generated_at": datetime.now().isoformat(),
            "period_days": days,
            "groups": [],
            "summary": {
                "total_groups": len(groups),
                "total_products": 0,
                "price_drops": 0,
                "price_rises": 0,
            }
        }

        for group in groups:
            comparison = self.get_group_comparison(group.id, days)
            if comparison:
                group_data = comparison.to_dict()

                # 统计价格变动
                for platform, stats in comparison.platforms.items():
                    report["summary"]["total_products"] += 1
                    if stats.price_change < 0:
                        report["summary"]["price_drops"] += 1
                    elif stats.price_change > 0:
                        report["summary"]["price_rises"] += 1

                report["groups"].append(group_data)

        return report
