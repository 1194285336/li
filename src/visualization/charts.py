"""图表生成模块"""

import os
import logging
from datetime import datetime, timedelta
from typing import List, Dict, Any, Optional
from pathlib import Path

import matplotlib.pyplot as plt
import matplotlib.dates as mdates
from matplotlib.font_manager import FontProperties
import pandas as pd
import numpy as np

from ..models.product import Platform
from ..storage.database import Database
from ..analytics.statistics import PriceStatistics


logger = logging.getLogger(__name__)

# 设置中文字体
plt.rcParams["font.sans-serif"] = ["SimHei", "Arial Unicode MS", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False


# 平台颜色配置
PLATFORM_COLORS = {
    Platform.JD: "#E53935",         # 京东红
    Platform.TAOBAO: "#FF6600",     # 淘宝橙
    Platform.PDD: "#E02E24",        # 拼多多红
    Platform.DOUYIN: "#000000",     # 抖音黑
}

PLATFORM_NAMES = {
    Platform.JD: "京东",
    Platform.TAOBAO: "淘宝",
    Platform.PDD: "拼多多",
    Platform.DOUYIN: "抖音",
}


class ChartGenerator:
    """图表生成器"""

    def __init__(self, db: Database, output_dir: str = "output/charts"):
        self.db = db
        self.stats = PriceStatistics(db)
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)

    def generate_price_trend_chart(
        self,
        product_id: int,
        days: int = 30,
        show_original_price: bool = True,
        figsize: tuple = (12, 6),
    ) -> Optional[str]:
        """生成单个商品的价格趋势图

        Args:
            product_id: 商品ID
            days: 时间范围
            show_original_price: 是否显示原价
            figsize: 图表尺寸

        Returns:
            图表文件路径
        """
        product = self.db.get_product(product_id)
        if not product:
            logger.error(f"商品不存在: {product_id}")
            return None

        df = self.stats.get_price_trend_data(product_id, days)
        if df.empty:
            logger.warning(f"没有价格数据: {product_id}")
            return None

        fig, ax = plt.subplots(figsize=figsize)

        color = PLATFORM_COLORS.get(product.platform, "#1976D2")

        # 绘制当前价格曲线
        ax.plot(
            df["time"], df["price"],
            color=color, linewidth=2, marker="o", markersize=4,
            label=f"当前价格 ({PLATFORM_NAMES.get(product.platform, product.platform.value)})"
        )

        # 绘制原价曲线
        if show_original_price and "original_price" in df.columns:
            ax.plot(
                df["time"], df["original_price"],
                color=color, linewidth=1, linestyle="--", alpha=0.5,
                label="原价"
            )

        # 标注最低价和最高价
        min_idx = df["price"].idxmin()
        max_idx = df["price"].idxmax()
        min_price = df.loc[min_idx, "price"]
        max_price = df.loc[max_idx, "price"]
        min_time = df.loc[min_idx, "time"]
        max_time = df.loc[max_idx, "time"]

        ax.annotate(
            f"最低: ¥{min_price:.2f}",
            xy=(min_time, min_price),
            xytext=(10, -20), textcoords="offset points",
            fontsize=9, color="green",
            arrowprops=dict(arrowstyle="->", color="green", alpha=0.7)
        )

        ax.annotate(
            f"最高: ¥{max_price:.2f}",
            xy=(max_time, max_price),
            xytext=(10, 20), textcoords="offset points",
            fontsize=9, color="red",
            arrowprops=dict(arrowstyle="->", color="red", alpha=0.7)
        )

        # 设置标题和标签
        ax.set_title(f"{product.name[:30]}... 价格趋势", fontsize=14, pad=10)
        ax.set_xlabel("日期", fontsize=10)
        ax.set_ylabel("价格 (元)", fontsize=10)

        # 格式化日期轴
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%m-%d"))
        ax.xaxis.set_major_locator(mdates.DayLocator(interval=max(1, days // 10)))
        plt.xticks(rotation=45)

        # 添加网格和图例
        ax.grid(True, alpha=0.3)
        ax.legend(loc="upper right")

        # 调整布局
        plt.tight_layout()

        # 保存图表
        filename = f"trend_{product.platform.value}_{product.sku_id}_{datetime.now().strftime('%Y%m%d%H%M%S')}.png"
        filepath = self.output_dir / filename
        plt.savefig(filepath, dpi=150, bbox_inches="tight")
        plt.close()

        logger.info(f"图表已保存: {filepath}")
        return str(filepath)

    def generate_group_comparison_chart(
        self,
        group_id: int,
        days: int = 30,
        figsize: tuple = (14, 8),
    ) -> Optional[str]:
        """生成商品组的跨平台价格对比图

        Args:
            group_id: 商品组ID
            days: 时间范围
            figsize: 图表尺寸

        Returns:
            图表文件路径
        """
        group = self.db.get_product_group(group_id)
        if not group:
            logger.error(f"商品组不存在: {group_id}")
            return None

        products = self.db.get_products_by_group(group_id)
        if not products:
            logger.warning(f"商品组下没有商品: {group_id}")
            return None

        fig, (ax1, ax2) = plt.subplots(1, 2, figsize=figsize)

        # 图1: 价格趋势对比
        for product in products:
            df = self.stats.get_price_trend_data(product.id, days)
            if not df.empty:
                color = PLATFORM_COLORS.get(product.platform, "#1976D2")
                ax1.plot(
                    df["time"], df["price"],
                    color=color, linewidth=2, marker="o", markersize=3,
                    label=PLATFORM_NAMES.get(product.platform, product.platform.value)
                )

        ax1.set_title(f"{group.name} - 各平台价格趋势", fontsize=12)
        ax1.set_xlabel("日期", fontsize=10)
        ax1.set_ylabel("价格 (元)", fontsize=10)
        ax1.xaxis.set_major_formatter(mdates.DateFormatter("%m-%d"))
        ax1.xaxis.set_major_locator(mdates.DayLocator(interval=max(1, days // 10)))
        ax1.tick_params(axis="x", rotation=45)
        ax1.grid(True, alpha=0.3)
        ax1.legend(loc="upper right")

        # 图2: 当前价格柱状图对比
        comparison = self.stats.get_group_comparison(group_id, days)
        if comparison:
            platforms = list(comparison.platforms.keys())
            prices = [float(comparison.platforms[p].current_price) for p in platforms]
            colors = [PLATFORM_COLORS.get(p, "#1976D2") for p in platforms]
            labels = [PLATFORM_NAMES.get(p, p.value) for p in platforms]

            bars = ax2.bar(labels, prices, color=colors, alpha=0.8)

            # 在柱子上显示价格
            for bar, price in zip(bars, prices):
                ax2.text(
                    bar.get_x() + bar.get_width() / 2,
                    bar.get_height() + 0.5,
                    f"¥{price:.2f}",
                    ha="center", va="bottom", fontsize=10
                )

            # 标注最低价平台
            min_idx = prices.index(min(prices))
            bars[min_idx].set_edgecolor("green")
            bars[min_idx].set_linewidth(3)

            ax2.set_title(f"{group.name} - 当前价格对比", fontsize=12)
            ax2.set_ylabel("价格 (元)", fontsize=10)

            # 添加价差信息
            if comparison.price_diff > 0:
                ax2.text(
                    0.5, 0.02,
                    f"最大价差: ¥{float(comparison.price_diff):.2f} ({comparison.price_diff_rate*100:.1f}%)",
                    transform=ax2.transAxes, ha="center", fontsize=10,
                    bbox=dict(boxstyle="round", facecolor="wheat", alpha=0.5)
                )

        plt.tight_layout()

        # 保存图表
        filename = f"comparison_group{group_id}_{datetime.now().strftime('%Y%m%d%H%M%S')}.png"
        filepath = self.output_dir / filename
        plt.savefig(filepath, dpi=150, bbox_inches="tight")
        plt.close()

        logger.info(f"对比图表已保存: {filepath}")
        return str(filepath)

    def generate_price_distribution_chart(
        self,
        product_id: int,
        days: int = 90,
        figsize: tuple = (10, 6),
    ) -> Optional[str]:
        """生成价格分布直方图

        Args:
            product_id: 商品ID
            days: 时间范围
            figsize: 图表尺寸

        Returns:
            图表文件路径
        """
        product = self.db.get_product(product_id)
        if not product:
            return None

        df = self.stats.get_price_trend_data(product_id, days, interval="hour")
        if df.empty:
            return None

        fig, ax = plt.subplots(figsize=figsize)

        color = PLATFORM_COLORS.get(product.platform, "#1976D2")

        # 绘制直方图
        n, bins, patches = ax.hist(
            df["price"], bins=20, color=color, alpha=0.7,
            edgecolor="white", linewidth=1
        )

        # 添加均值和中位数线
        mean_price = df["price"].mean()
        median_price = df["price"].median()

        ax.axvline(mean_price, color="red", linestyle="--", linewidth=2, label=f"均值: ¥{mean_price:.2f}")
        ax.axvline(median_price, color="green", linestyle="-.", linewidth=2, label=f"中位数: ¥{median_price:.2f}")

        ax.set_title(f"{product.name[:30]}... 价格分布", fontsize=14)
        ax.set_xlabel("价格 (元)", fontsize=10)
        ax.set_ylabel("频次", fontsize=10)
        ax.legend(loc="upper right")
        ax.grid(True, alpha=0.3, axis="y")

        plt.tight_layout()

        filename = f"distribution_{product.platform.value}_{product.sku_id}_{datetime.now().strftime('%Y%m%d%H%M%S')}.png"
        filepath = self.output_dir / filename
        plt.savefig(filepath, dpi=150, bbox_inches="tight")
        plt.close()

        return str(filepath)

    def generate_summary_dashboard(
        self,
        group_ids: List[int] = None,
        days: int = 30,
        figsize: tuple = (16, 12),
    ) -> Optional[str]:
        """生成汇总仪表板

        Args:
            group_ids: 商品组ID列表，为空则使用所有组
            days: 时间范围
            figsize: 图表尺寸

        Returns:
            图表文件路径
        """
        if not group_ids:
            groups = self.db.get_all_product_groups()
            group_ids = [g.id for g in groups]

        if not group_ids:
            logger.warning("没有商品组数据")
            return None

        # 收集数据
        data = []
        for gid in group_ids[:10]:  # 最多显示10个组
            comparison = self.stats.get_group_comparison(gid, days)
            if comparison:
                data.append({
                    "group_name": comparison.group_name,
                    "lowest_platform": PLATFORM_NAMES.get(comparison.lowest_platform, ""),
                    "lowest_price": float(comparison.lowest_price),
                    "highest_price": float(comparison.highest_price),
                    "price_diff": float(comparison.price_diff),
                    "price_diff_rate": comparison.price_diff_rate,
                })

        if not data:
            return None

        df = pd.DataFrame(data)

        fig, axes = plt.subplots(2, 2, figsize=figsize)

        # 图1: 各商品组最低价平台分布饼图
        ax1 = axes[0, 0]
        platform_counts = df["lowest_platform"].value_counts()
        colors = [PLATFORM_COLORS.get(Platform.from_str(p), "#888888") for p in platform_counts.index]
        ax1.pie(platform_counts.values, labels=platform_counts.index, colors=colors,
                autopct="%1.1f%%", startangle=90)
        ax1.set_title("最低价平台分布", fontsize=12)

        # 图2: 价差率排名
        ax2 = axes[0, 1]
        df_sorted = df.sort_values("price_diff_rate", ascending=True).tail(10)
        colors = ["red" if r > 0.1 else "orange" if r > 0.05 else "green"
                  for r in df_sorted["price_diff_rate"]]
        bars = ax2.barh(df_sorted["group_name"], df_sorted["price_diff_rate"] * 100, color=colors)
        ax2.set_xlabel("价差率 (%)")
        ax2.set_title("商品价差率排名", fontsize=12)

        # 图3: 最低价对比
        ax3 = axes[1, 0]
        ax3.bar(df["group_name"], df["lowest_price"], color="#4CAF50", alpha=0.8)
        ax3.set_ylabel("价格 (元)")
        ax3.set_title("各商品最低价", fontsize=12)
        ax3.tick_params(axis="x", rotation=45)

        # 图4: 统计摘要文本
        ax4 = axes[1, 1]
        ax4.axis("off")

        summary_text = f"""
        汇总统计 (近{days}天)
        ───────────────────
        商品组数量: {len(data)}

        最低价平台分布:
        {chr(10).join([f"  {p}: {c}个" for p, c in platform_counts.items()])}

        平均价差率: {df['price_diff_rate'].mean()*100:.1f}%
        最大价差率: {df['price_diff_rate'].max()*100:.1f}%

        生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
        """

        ax4.text(0.1, 0.9, summary_text, transform=ax4.transAxes,
                 fontsize=11, verticalalignment="top", fontfamily="monospace",
                 bbox=dict(boxstyle="round", facecolor="wheat", alpha=0.5))

        plt.tight_layout()

        filename = f"dashboard_{datetime.now().strftime('%Y%m%d%H%M%S')}.png"
        filepath = self.output_dir / filename
        plt.savefig(filepath, dpi=150, bbox_inches="tight")
        plt.close()

        logger.info(f"仪表板已保存: {filepath}")
        return str(filepath)

    def generate_all_charts(self, days: int = 30) -> List[str]:
        """生成所有商品的图表

        Returns:
            生成的图表文件路径列表
        """
        charts = []

        # 生成汇总仪表板
        dashboard = self.generate_summary_dashboard(days=days)
        if dashboard:
            charts.append(dashboard)

        # 为每个商品组生成对比图
        groups = self.db.get_all_product_groups()
        for group in groups:
            comparison_chart = self.generate_group_comparison_chart(group.id, days)
            if comparison_chart:
                charts.append(comparison_chart)

        return charts
