"""拼多多爬虫"""

import re
import json
import logging
from typing import Optional, Dict, Any
from decimal import Decimal

from bs4 import BeautifulSoup

from .base import BaseCrawler, CrawlerFactory
from ..models.product import Product, Platform
from ..models.price_record import PriceRecord


logger = logging.getLogger(__name__)


@CrawlerFactory.register(Platform.PDD)
class PDDCrawler(BaseCrawler):
    """拼多多爬虫

    注意：拼多多主要是移动端APP，网页版数据有限
    实际使用时可能需要：
    1. 使用拼多多开放平台API
    2. 使用移动端抓包方式
    """

    platform = Platform.PDD

    # URL模式
    URL_PATTERN = re.compile(r"yangkeduo\.com/goods(?:\d+)?\.html\?.*goods_id=(\d+)")
    URL_PATTERN2 = re.compile(r"mobile\.yangkeduo\.com/goods\.html\?.*goods_id=(\d+)")
    URL_PATTERN3 = re.compile(r"pinduoduo\.com/goods\.html\?.*goods_id=(\d+)")

    @property
    def headers(self) -> Dict[str, str]:
        """拼多多专用请求头"""
        base_headers = super().headers
        base_headers.update({
            "Referer": "https://mobile.yangkeduo.com/",
        })
        return base_headers

    def parse_sku_from_url(self, url: str) -> Optional[str]:
        """从URL解析商品ID"""
        for pattern in [self.URL_PATTERN, self.URL_PATTERN2, self.URL_PATTERN3]:
            match = pattern.search(url)
            if match:
                return match.group(1)

        # 尝试通用方式
        if "goods_id=" in url:
            match = re.search(r"goods_id=(\d+)", url)
            if match:
                return match.group(1)
        return None

    async def get_product_info(self, sku_id: str) -> Optional[Product]:
        """获取商品信息"""
        url = f"https://mobile.yangkeduo.com/goods.html?goods_id={sku_id}"
        html = await self.fetch(url, headers={
            **self.headers,
            "User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 14_0 like Mac OS X) AppleWebKit/605.1.15",
        })
        if not html:
            return None

        try:
            soup = BeautifulSoup(html, "lxml")

            name = ""
            image_url = ""
            shop_name = ""

            # 从页面标题提取名称
            title_elem = soup.select_one("title")
            if title_elem:
                name = title_elem.get_text(strip=True).replace("-拼多多", "").strip()

            # 尝试从脚本数据中提取
            for script in soup.find_all("script"):
                script_text = script.string or ""
                if "window.rawData" in script_text or "goodsName" in script_text:
                    # 提取商品名称
                    name_match = re.search(r'"goodsName"\s*:\s*"([^"]+)"', script_text)
                    if name_match:
                        name = name_match.group(1)

                    # 提取图片
                    img_match = re.search(r'"thumbUrl"\s*:\s*"([^"]+)"', script_text)
                    if img_match:
                        image_url = img_match.group(1)

                    # 提取店铺名
                    shop_match = re.search(r'"mallName"\s*:\s*"([^"]+)"', script_text)
                    if shop_match:
                        shop_name = shop_match.group(1)
                    break

            # 提取og:image
            if not image_url:
                og_image = soup.find("meta", property="og:image")
                if og_image:
                    image_url = og_image.get("content", "")

            return Product(
                platform=Platform.PDD,
                sku_id=sku_id,
                name=name,
                url=url,
                image_url=image_url,
                shop_name=shop_name,
            )
        except Exception as e:
            logger.error(f"解析拼多多商品信息失败: {sku_id}, 错误: {e}")
            return None

    async def get_price(self, product: Product) -> Optional[PriceRecord]:
        """获取商品价格"""
        sku_id = product.sku_id
        url = f"https://mobile.yangkeduo.com/goods.html?goods_id={sku_id}"

        html = await self.fetch(url, headers={
            **self.headers,
            "User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 14_0 like Mac OS X) AppleWebKit/605.1.15",
        })
        if not html:
            return None

        try:
            price = Decimal("0")
            original_price = Decimal("0")
            sales_count = 0

            # 尝试从脚本数据中提取价格
            for script in BeautifulSoup(html, "lxml").find_all("script"):
                script_text = script.string or ""
                if "minGroupPrice" in script_text or "minNormalPrice" in script_text:
                    # 拼团价
                    group_match = re.search(r'"minGroupPrice"\s*:\s*(\d+)', script_text)
                    if group_match:
                        # 拼多多价格以分为单位
                        price = Decimal(group_match.group(1)) / 100

                    # 原价
                    normal_match = re.search(r'"minNormalPrice"\s*:\s*(\d+)', script_text)
                    if normal_match:
                        original_price = Decimal(normal_match.group(1)) / 100

                    # 销量
                    sales_match = re.search(r'"sideSalesTip"\s*:\s*"已拼(\d+(?:\.\d+)?)(万)?件?"', script_text)
                    if sales_match:
                        sales_num = float(sales_match.group(1))
                        if sales_match.group(2) == "万":
                            sales_num *= 10000
                        sales_count = int(sales_num)

                    break

            # 备用方式：从页面元素提取
            if price == 0:
                soup = BeautifulSoup(html, "lxml")
                price_elem = soup.select_one('[class*="price"]')
                if price_elem:
                    price_text = price_elem.get_text(strip=True)
                    price_text = re.sub(r"[^\d.]", "", price_text)
                    if price_text:
                        try:
                            price = Decimal(price_text)
                        except:
                            pass

            return PriceRecord(
                price=price,
                original_price=original_price if original_price > 0 else price,
                sales_count=sales_count,
            )
        except Exception as e:
            logger.error(f"解析拼多多价格失败: {sku_id}, 错误: {e}")
            return None
