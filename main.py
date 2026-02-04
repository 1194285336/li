#!/usr/bin/env python3
"""
价格追踪平台 - 主入口

功能：
1. 定时爬取京东、淘宝、拼多多、抖音平台的商品价格
2. 统计价格趋势数据
3. 生成统计图表并定时推送
"""

import os
import sys
import asyncio
import logging
import argparse
from pathlib import Path

import yaml

# 添加项目根目录到路径
sys.path.insert(0, str(Path(__file__).parent))

from src.models.product import Product, Platform
from src.models.sku_mapping import ProductGroup, SKUMapping
from src.storage.database import Database
from src.crawlers.base import CrawlerFactory
from src.analytics.statistics import PriceStatistics
from src.visualization.charts import ChartGenerator
from src.scheduler.tasks import TaskScheduler
from src.notification.pusher import create_pusher


def setup_logging(config: dict):
    """配置日志"""
    log_config = config.get("logging", {})
    log_level = getattr(logging, log_config.get("level", "INFO").upper())
    log_format = log_config.get("format", "%(asctime)s - %(name)s - %(levelname)s - %(message)s")
    log_file = log_config.get("file", "logs/price_tracker.log")

    # 确保日志目录存在
    Path(log_file).parent.mkdir(parents=True, exist_ok=True)

    logging.basicConfig(
        level=log_level,
        format=log_format,
        handlers=[
            logging.StreamHandler(),
            logging.FileHandler(log_file, encoding="utf-8"),
        ]
    )


def load_config(config_path: str = "config/config.yaml") -> dict:
    """加载配置文件"""
    with open(config_path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def cmd_run(args, config):
    """运行调度器"""
    from src.scheduler.tasks import run_scheduler
    print("启动价格追踪服务...")
    print("按 Ctrl+C 停止")
    run_scheduler(config)


async def cmd_crawl(args, config):
    """立即执行爬取"""
    scheduler = TaskScheduler(config)
    await scheduler.crawl_all_prices()


async def cmd_report(args, config):
    """生成报告"""
    scheduler = TaskScheduler(config)
    await scheduler.generate_and_send_report()


async def cmd_add_product(args, config):
    """添加商品"""
    scheduler = TaskScheduler(config)
    result = await scheduler.add_product_from_url(args.url, args.group_id)
    if result:
        print(f"商品添加成功:")
        print(f"  ID: {result['id']}")
        print(f"  名称: {result['name']}")
        print(f"  平台: {result['platform']}")
        print(f"  SKU: {result['sku_id']}")
    else:
        print("商品添加失败")


def cmd_add_group(args, config):
    """添加商品组"""
    db = Database(config.get("database", {}).get("path", "data/price_tracker.db"))
    group = ProductGroup(
        name=args.name,
        brand=args.brand or "",
        model=args.model or "",
        specification=args.spec or "",
        category=args.category or "",
    )
    saved = db.save_product_group(group)
    print(f"商品组创建成功:")
    print(f"  ID: {saved.id}")
    print(f"  名称: {saved.name}")


def cmd_list_products(args, config):
    """列出所有商品"""
    db = Database(config.get("database", {}).get("path", "data/price_tracker.db"))
    products = db.get_all_products(active_only=not args.all)

    if not products:
        print("暂无商品")
        return

    print(f"\n{'ID':<6} {'平台':<8} {'SKU':<15} {'名称':<40} {'组ID':<6}")
    print("-" * 85)
    for p in products:
        name = p.name[:37] + "..." if len(p.name) > 40 else p.name
        print(f"{p.id:<6} {p.platform_name:<8} {p.sku_id:<15} {name:<40} {p.group_id or '-':<6}")


def cmd_list_groups(args, config):
    """列出所有商品组"""
    db = Database(config.get("database", {}).get("path", "data/price_tracker.db"))
    groups = db.get_all_product_groups(active_only=not args.all)

    if not groups:
        print("暂无商品组")
        return

    print(f"\n{'ID':<6} {'名称':<30} {'品牌':<15} {'型号':<15}")
    print("-" * 70)
    for g in groups:
        print(f"{g.id:<6} {g.name:<30} {g.brand:<15} {g.model:<15}")


async def cmd_price_history(args, config):
    """查看价格历史"""
    db = Database(config.get("database", {}).get("path", "data/price_tracker.db"))
    product = db.get_product(args.product_id)

    if not product:
        print(f"商品不存在: {args.product_id}")
        return

    print(f"\n商品: {product.name}")
    print(f"平台: {product.platform_name}")
    print(f"\n{'时间':<20} {'价格':<12} {'原价':<12} {'销量':<10}")
    print("-" * 60)

    records = db.get_price_history(args.product_id, limit=args.limit or 20)
    for r in records:
        print(f"{r.crawled_at.strftime('%Y-%m-%d %H:%M'):<20} ¥{float(r.price):<11.2f} ¥{float(r.original_price):<11.2f} {r.sales_count:<10}")


async def cmd_compare(args, config):
    """对比商品组价格"""
    db = Database(config.get("database", {}).get("path", "data/price_tracker.db"))
    stats = PriceStatistics(db)

    comparison = stats.get_group_comparison(args.group_id, days=args.days or 30)
    if not comparison:
        print(f"商品组不存在或无数据: {args.group_id}")
        return

    print(f"\n商品组: {comparison.group_name}")
    print(f"统计周期: 近{args.days or 30}天\n")

    print(f"{'平台':<10} {'当前价':<12} {'最低价':<12} {'最高价':<12} {'均价':<12} {'变化率':<10}")
    print("-" * 70)

    for platform, s in comparison.platforms.items():
        change_str = f"{s.price_change_rate*100:+.1f}%"
        print(f"{s.platform.value if s.platform else '-':<10} "
              f"¥{float(s.current_price):<11.2f} "
              f"¥{float(s.min_price):<11.2f} "
              f"¥{float(s.max_price):<11.2f} "
              f"¥{float(s.avg_price):<11.2f} "
              f"{change_str:<10}")

    print(f"\n最低价平台: {comparison.lowest_platform.value if comparison.lowest_platform else '-'} (¥{float(comparison.lowest_price):.2f})")
    print(f"最高价平台: {comparison.highest_platform.value if comparison.highest_platform else '-'} (¥{float(comparison.highest_price):.2f})")
    print(f"价差: ¥{float(comparison.price_diff):.2f} ({comparison.price_diff_rate*100:.1f}%)")


def cmd_chart(args, config):
    """生成图表"""
    db = Database(config.get("database", {}).get("path", "data/price_tracker.db"))
    chart_config = config.get("chart", {})
    generator = ChartGenerator(db, chart_config.get("output_dir", "output/charts"))

    if args.product_id:
        path = generator.generate_price_trend_chart(args.product_id, days=args.days or 30)
        if path:
            print(f"图表已生成: {path}")
        else:
            print("图表生成失败")
    elif args.group_id:
        path = generator.generate_group_comparison_chart(args.group_id, days=args.days or 30)
        if path:
            print(f"对比图表已生成: {path}")
        else:
            print("图表生成失败")
    else:
        paths = generator.generate_all_charts(days=args.days or 30)
        print(f"已生成 {len(paths)} 个图表:")
        for p in paths:
            print(f"  - {p}")


def main():
    """主函数"""
    parser = argparse.ArgumentParser(
        description="价格追踪平台 - 跨平台商品价格监控工具",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  %(prog)s run                          # 启动定时任务服务
  %(prog)s crawl                        # 立即执行一次爬取
  %(prog)s add-group -n "iPhone 16"     # 创建商品组
  %(prog)s add -u "https://item.jd.com/xxx.html" -g 1  # 添加商品到组
  %(prog)s list                         # 列出所有商品
  %(prog)s compare -g 1                 # 对比商品组各平台价格
  %(prog)s chart -g 1                   # 生成商品组对比图表
        """
    )
    parser.add_argument("-c", "--config", default="config/config.yaml", help="配置文件路径")

    subparsers = parser.add_subparsers(dest="command", help="子命令")

    # run 命令
    run_parser = subparsers.add_parser("run", help="启动定时任务服务")

    # crawl 命令
    crawl_parser = subparsers.add_parser("crawl", help="立即执行一次爬取")

    # report 命令
    report_parser = subparsers.add_parser("report", help="生成并发送报告")

    # add 命令
    add_parser = subparsers.add_parser("add", help="添加商品")
    add_parser.add_argument("-u", "--url", required=True, help="商品URL")
    add_parser.add_argument("-g", "--group-id", type=int, help="商品组ID")

    # add-group 命令
    add_group_parser = subparsers.add_parser("add-group", help="添加商品组")
    add_group_parser.add_argument("-n", "--name", required=True, help="商品组名称")
    add_group_parser.add_argument("-b", "--brand", help="品牌")
    add_group_parser.add_argument("-m", "--model", help="型号")
    add_group_parser.add_argument("-s", "--spec", help="规格")
    add_group_parser.add_argument("--category", help="分类")

    # list 命令
    list_parser = subparsers.add_parser("list", help="列出所有商品")
    list_parser.add_argument("-a", "--all", action="store_true", help="包含已禁用的商品")

    # list-groups 命令
    list_groups_parser = subparsers.add_parser("list-groups", help="列出所有商品组")
    list_groups_parser.add_argument("-a", "--all", action="store_true", help="包含已禁用的组")

    # history 命令
    history_parser = subparsers.add_parser("history", help="查看价格历史")
    history_parser.add_argument("product_id", type=int, help="商品ID")
    history_parser.add_argument("-l", "--limit", type=int, default=20, help="显示条数")

    # compare 命令
    compare_parser = subparsers.add_parser("compare", help="对比商品组价格")
    compare_parser.add_argument("-g", "--group-id", type=int, required=True, help="商品组ID")
    compare_parser.add_argument("-d", "--days", type=int, default=30, help="统计天数")

    # chart 命令
    chart_parser = subparsers.add_parser("chart", help="生成图表")
    chart_parser.add_argument("-p", "--product-id", type=int, help="商品ID")
    chart_parser.add_argument("-g", "--group-id", type=int, help="商品组ID")
    chart_parser.add_argument("-d", "--days", type=int, default=30, help="统计天数")

    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        return

    # 加载配置
    config = load_config(args.config)
    setup_logging(config)

    # 执行命令
    if args.command == "run":
        cmd_run(args, config)
    elif args.command == "crawl":
        asyncio.run(cmd_crawl(args, config))
    elif args.command == "report":
        asyncio.run(cmd_report(args, config))
    elif args.command == "add":
        asyncio.run(cmd_add_product(args, config))
    elif args.command == "add-group":
        cmd_add_group(args, config)
    elif args.command == "list":
        cmd_list_products(args, config)
    elif args.command == "list-groups":
        cmd_list_groups(args, config)
    elif args.command == "history":
        asyncio.run(cmd_price_history(args, config))
    elif args.command == "compare":
        asyncio.run(cmd_compare(args, config))
    elif args.command == "chart":
        cmd_chart(args, config)


if __name__ == "__main__":
    main()
