"""抖音电商爬虫"""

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


@CrawlerFactory.register(Platform.DOUYIN)
class DouyinCrawler(BaseCrawler):
    """抖音电商爬虫

    注意：抖音电商反爬较严格，实际使用时可能需要：
    1. 使用 Playwright 模拟浏览器
    2. 使用抖音开放平台API
    3. 处理登录状态和Cookie
    """

    platform = Platform.DOUYIN

    # URL模式
    URL_PATTERN = re.compile(r"haohuo\.jinritemai\.com/(?:views/product/)?item(?:2)?\.html\?.*id=(\d+)")
    URL_PATTERN2 = re.compile(r"buyin\.jinritemai\.com/.*?(\d{19})")
    URL_PATTERN3 = re.compile(r"ec\.snssdk\.com/.*product_id=(\d+)")

    @property
    def headers(self) -> Dict[str, str]:
        """抖音专用请求头"""
        base_headers = super().headers
        base_headers.update({
            "Referer": "https://haohuo.jinritemai.com/",
        })
        return base_headers

    def parse_sku_from_url(self, url: str) -> Optional[str]:
        """从URL解析商品ID"""
        for pattern in [self.URL_PATTERN, self.URL_PATTERN2, self.URL_PATTERN3]:
            match = pattern.search(url)
            if match:
                return match.group(1)

        # 尝试通用方式
        if "id=" in url:
            match = re.search(r"id=(\d+)", url)
            if match:
                return match.group(1)
        if "product_id=" in url:
            match = re.search(r"product_id=(\d+)", url)
            if match:
                return match.group(1)
        return None

    async def get_product_info(self, sku_id: str) -> Optional[Product]:
        """获取商品信息"""
        # 抖音电商H5页面
        url = f"https://haohuo.jinritemai.com/views/product/item2.html?id={sku_id}"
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
                name = title_elem.get_text(strip=True)

            # 尝试从脚本数据中提取
            for script in soup.find_all("script"):
                script_text = script.string or ""
                if "window.__INIT_PROPS__" in script_text or "productDetail" in script_text:
                    # 尝试解析JSON数据
                    json_match = re.search(r"window\.__INIT_PROPS__\s*=\s*(\{.*?\});", script_text, re.DOTALL)
                    if json_match:
                        try:
                            data = json.loads(json_match.group(1))
                            product_data = data.get("pageProps", {}).get("product", {})
                            name = product_data.get("name", name)
                            image_url = product_data.get("img", "")
                            shop_name = data.get("pageProps", {}).get("shop", {}).get("name", "")
                        except json.JSONDecodeError:
                            pass

                    # 备用提取方式
                    if not name:
                        name_match = re.search(r'"name"\s*:\s*"([^"]+)"', script_text)
                        if name_match:
                            name = name_match.group(1)

                    if not image_url:
                        img_match = re.search(r'"img"\s*:\s*"([^"]+)"', script_text)
                        if img_match:
                            image_url = img_match.group(1)
                    break

            # 提取og:image
            if not image_url:
                og_image = soup.find("meta", property="og:image")
                if og_image:
                    image_url = og_image.get("content", "")

            return Product(
                platform=Platform.DOUYIN,
                sku_id=sku_id,
                name=name,
                url=url,
                image_url=image_url,
                shop_name=shop_name,
            )
        except Exception as e:
            logger.error(f"解析抖音商品信息失败: {sku_id}, 错误: {e}")
            return None

    async def get_price(self, product: Product) -> Optional[PriceRecord]:
        """获取商品价格"""
        sku_id = product.sku_id
        url = f"https://haohuo.jinritemai.com/views/product/item2.html?id={sku_id}"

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

            soup = BeautifulSoup(html, "lxml")

            # 尝试从脚本数据中提取价格
            for script in soup.find_all("script"):
                script_text = script.string or ""
                if "price" in script_text.lower() and ("window.__INIT_PROPS__" in script_text or "productDetail" in script_text):
                    # 尝试解析JSON
                    json_match = re.search(r"window\.__INIT_PROPS__\s*=\s*(\{.*?\});", script_text, re.DOTALL)
                    if json_match:
                        try:
                            data = json.loads(json_match.group(1))
                            product_data = data.get("pageProps", {}).get("product", {})
                            # 抖音价格可能以分为单位
                            price_val = product_data.get("price", 0)
                            if price_val > 10000:  # 可能是分
                                price = Decimal(str(price_val)) / 100
                            else:
                                price = Decimal(str(price_val))

                            origin_val = product_data.get("marketPrice", price_val)
                            if origin_val > 10000:
                                original_price = Decimal(str(origin_val)) / 100
                            else:
                                original_price = Decimal(str(origin_val))

                            sales_count = product_data.get("soldNum", 0)
                        except json.JSONDecodeError:
                            pass

                    # 备用提取
                    if price == 0:
                        price_match = re.search(r'"price"\s*:\s*(\d+(?:\.\d+)?)', script_text)
                        if price_match:
                            price_val = float(price_match.group(1))
                            if price_val > 10000:
                                price = Decimal(str(price_val)) / 100
                            else:
                                price = Decimal(str(price_val))

                    if original_price == 0:
                        origin_match = re.search(r'"marketPrice"\s*:\s*(\d+(?:\.\d+)?)', script_text)
                        if origin_match:
                            origin_val = float(origin_match.group(1))
                            if origin_val > 10000:
                                original_price = Decimal(str(origin_val)) / 100
                            else:
                                original_price = Decimal(str(origin_val))
                    break

            return PriceRecord(
                price=price,
                original_price=original_price if original_price > 0 else price,
                sales_count=sales_count,
            )
        except Exception as e:
            logger.error(f"解析抖音价格失败: {sku_id}, 错误: {e}")
            return None
