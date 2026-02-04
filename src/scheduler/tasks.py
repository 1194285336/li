"""定时任务模块"""

import asyncio
import logging
from datetime import datetime
from typing import Dict, Any, Optional, List

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger

from ..models.product import Platform
from ..crawlers.base import CrawlerFactory
from ..storage.database import Database
from ..analytics.statistics import PriceStatistics
from ..visualization.charts import ChartGenerator
from ..notification.pusher import NotificationPusher, create_pusher


logger = logging.getLogger(__name__)


class TaskScheduler:
    """任务调度器"""

    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self.scheduler = AsyncIOScheduler()

        # 初始化数据库
        db_config = config.get("database", {})
        db_path = db_config.get("path", "data/price_tracker.db")
        self.db = Database(db_path)

        # 初始化统计服务
        self.stats = PriceStatistics(self.db)

        # 初始化图表生成器
        chart_config = config.get("chart", {})
        output_dir = chart_config.get("output_dir", "output/charts")
        self.chart_generator = ChartGenerator(self.db, output_dir)

        # 初始化推送器
        notification_config = config.get("notification", {})
        self.pusher = create_pusher(notification_config)

        # 爬虫配置
        self.crawler_config = config.get("crawler", {})

    def start(self):
        """启动调度器"""
        scheduler_config = self.config.get("scheduler", {})

        # 添加价格爬取任务
        crawl_interval = scheduler_config.get("crawl_interval_hours", 6)
        self.scheduler.add_job(
            self.crawl_all_prices,
            IntervalTrigger(hours=crawl_interval),
            id="crawl_prices",
            name="爬取价格",
            replace_existing=True,
        )

        # 添加报表生成任务
        report_cron = scheduler_config.get("report_cron", "0 9 * * *")
        self.scheduler.add_job(
            self.generate_and_send_report,
            CronTrigger.from_crontab(report_cron),
            id="daily_report",
            name="每日报告",
            replace_existing=True,
        )

        # 添加推送任务
        push_cron = scheduler_config.get("push_cron", "0 9 * * 1")
        self.scheduler.add_job(
            self.send_weekly_summary,
            CronTrigger.from_crontab(push_cron),
            id="weekly_push",
            name="周报推送",
            replace_existing=True,
        )

        self.scheduler.start()
        logger.info("任务调度器已启动")

    def stop(self):
        """停止调度器"""
        self.scheduler.shutdown()
        logger.info("任务调度器已停止")

    async def crawl_all_prices(self):
        """爬取所有商品价格"""
        logger.info("开始执行价格爬取任务...")

        products = self.db.get_all_products(active_only=True)
        logger.info(f"共有 {len(products)} 个商品需要爬取")

        # 按平台分组
        products_by_platform: Dict[Platform, list] = {}
        for product in products:
            if product.platform not in products_by_platform:
                products_by_platform[product.platform] = []
            products_by_platform[product.platform].append(product)

        # 按平台爬取
        for platform, platform_products in products_by_platform.items():
            try:
                crawler = CrawlerFactory.create(platform, self.crawler_config)
                logger.info(f"开始爬取 {platform.value} 平台的 {len(platform_products)} 个商品")

                for product in platform_products:
                    try:
                        price_record = await crawler.crawl(product)
                        if price_record:
                            self.db.save_price_record(price_record)
                            logger.debug(f"保存价格: {product.name} = ¥{price_record.price}")

                            # 检查价格异常变动
                            await self._check_price_alert(product, price_record)
                    except Exception as e:
                        logger.error(f"爬取商品失败 {product.name}: {e}")

            except ValueError as e:
                logger.error(f"不支持的平台 {platform}: {e}")

        logger.info("价格爬取任务完成")

    async def _check_price_alert(self, product, current_record):
        """检查并发送价格异常提醒"""
        if not self.pusher:
            return

        # 获取上一次价格
        history = self.db.get_price_history(product.id, limit=2)
        if len(history) < 2:
            return

        previous = history[1]
        if previous.price <= 0:
            return

        change_rate = float((current_record.price - previous.price) / previous.price)
        alert_threshold = self.config.get("alert_threshold", 0.1)

        if abs(change_rate) >= alert_threshold:
            await self.pusher.send_price_alert(
                product_name=product.name,
                platform=product.platform_name,
                old_price=float(previous.price),
                new_price=float(current_record.price),
                change_rate=change_rate,
                url=product.url,
            )

    async def generate_and_send_report(self):
        """生成并发送报告"""
        logger.info("开始生成每日报告...")

        # 生成统计报告
        report = self.stats.generate_summary_report(days=7)

        # 生成图表
        charts = self.chart_generator.generate_all_charts(days=7)

        # 发送报告
        if self.pusher:
            await self.pusher.send_daily_report(report, charts)
            logger.info("每日报告已发送")
        else:
            logger.warning("未配置推送器，报告未发送")

        logger.info("每日报告任务完成")

    async def send_weekly_summary(self):
        """发送周报汇总"""
        logger.info("开始生成周报...")

        # 生成汇总仪表板
        dashboard = self.chart_generator.generate_summary_dashboard(days=7)

        # 生成报告数据
        report = self.stats.generate_summary_report(days=7)

        if self.pusher:
            await self.pusher.send_daily_report(report, [dashboard] if dashboard else [])
            logger.info("周报已发送")

    async def crawl_single_product(self, product_id: int) -> Optional[Dict]:
        """爬取单个商品价格"""
        product = self.db.get_product(product_id)
        if not product:
            logger.error(f"商品不存在: {product_id}")
            return None

        try:
            crawler = CrawlerFactory.create(product.platform, self.crawler_config)
            price_record = await crawler.crawl(product)
            if price_record:
                self.db.save_price_record(price_record)
                return price_record.to_dict()
        except Exception as e:
            logger.error(f"爬取失败: {e}")

        return None

    async def add_product_from_url(self, url: str, group_id: int = None) -> Optional[Dict]:
        """从URL添加商品

        Args:
            url: 商品URL
            group_id: 商品组ID（可选）

        Returns:
            添加的商品信息
        """
        # 检测平台
        platform = None
        for p in Platform:
            try:
                crawler = CrawlerFactory.create(p, self.crawler_config)
                sku_id = crawler.parse_sku_from_url(url)
                if sku_id:
                    platform = p
                    break
            except:
                continue

        if not platform:
            logger.error(f"无法识别URL所属平台: {url}")
            return None

        try:
            crawler = CrawlerFactory.create(platform, self.crawler_config)
            sku_id = crawler.parse_sku_from_url(url)

            # 获取商品信息
            product = await crawler.get_product_info(sku_id)
            if not product:
                logger.error(f"无法获取商品信息: {url}")
                return None

            product.group_id = group_id

            # 保存商品
            saved = self.db.save_product(product)

            # 立即爬取一次价格
            price_record = await crawler.crawl(saved)
            if price_record:
                self.db.save_price_record(price_record)

            logger.info(f"商品添加成功: {saved.name}")
            return saved.to_dict()

        except Exception as e:
            logger.error(f"添加商品失败: {e}")
            return None

    def run_once_crawl(self):
        """立即执行一次爬取（同步方法）"""
        asyncio.get_event_loop().run_until_complete(self.crawl_all_prices())

    def run_once_report(self):
        """立即执行一次报告生成（同步方法）"""
        asyncio.get_event_loop().run_until_complete(self.generate_and_send_report())


async def main_async(config: Dict[str, Any]):
    """异步主函数"""
    scheduler = TaskScheduler(config)
    scheduler.start()

    try:
        # 保持运行
        while True:
            await asyncio.sleep(1)
    except KeyboardInterrupt:
        scheduler.stop()


def run_scheduler(config: Dict[str, Any]):
    """运行调度器"""
    asyncio.run(main_async(config))
