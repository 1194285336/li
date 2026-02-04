"""京东爬虫"""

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


@CrawlerFactory.register(Platform.JD)
class JDCrawler(BaseCrawler):
    """京东爬虫"""

    platform = Platform.JD

    # 京东商品页URL模式
    PRODUCT_URL_PATTERN = re.compile(r"item\.jd\.com/(\d+)\.html")
    # 京东价格API
    PRICE_API = "https://p.3.cn/prices/mgets"

    @property
    def headers(self) -> Dict[str, str]:
        """京东专用请求头"""
        base_headers = super().headers
        base_headers.update({
            "Referer": "https://www.jd.com/",
            "Host": "item.jd.com",
        })
        return base_headers

    def parse_sku_from_url(self, url: str) -> Optional[str]:
        """从URL解析SKU ID"""
        match = self.PRODUCT_URL_PATTERN.search(url)
        if match:
            return match.group(1)
        # 尝试其他URL格式
        if "sku=" in url:
            match = re.search(r"sku=(\d+)", url)
            if match:
                return match.group(1)
        return None

    async def get_product_info(self, sku_id: str) -> Optional[Product]:
        """获取商品信息"""
        url = f"https://item.jd.com/{sku_id}.html"
        html = await self.fetch(url)
        if not html:
            return None

        try:
            soup = BeautifulSoup(html, "lxml")

            # 提取商品名称
            name_elem = soup.select_one(".sku-name")
            name = name_elem.get_text(strip=True) if name_elem else ""

            # 提取店铺名称
            shop_elem = soup.select_one(".shopName a") or soup.select_one(".name a")
            shop_name = shop_elem.get_text(strip=True) if shop_elem else ""

            # 提取商品图片
            img_elem = soup.select_one("#spec-img") or soup.select_one(".main-img img")
            image_url = ""
            if img_elem:
                image_url = img_elem.get("data-origin") or img_elem.get("src", "")
                if image_url.startswith("//"):
                    image_url = "https:" + image_url

            # 提取分类
            category_elems = soup.select(".crumb a")
            category = " > ".join([e.get_text(strip=True) for e in category_elems[:3]])

            return Product(
                platform=Platform.JD,
                sku_id=sku_id,
                name=name,
                url=url,
                image_url=image_url,
                shop_name=shop_name,
                category=category,
            )
        except Exception as e:
            logger.error(f"解析京东商品信息失败: {sku_id}, 错误: {e}")
            return None

    async def get_price(self, product: Product) -> Optional[PriceRecord]:
        """获取商品价格"""
        sku_id = product.sku_id

        # 方法1: 通过价格API获取
        price_record = await self._get_price_from_api(sku_id)
        if price_record:
            return price_record

        # 方法2: 通过商品页面解析
        return await self._get_price_from_page(sku_id)

    async def _get_price_from_api(self, sku_id: str) -> Optional[PriceRecord]:
        """通过API获取价格"""
        try:
            url = f"{self.PRICE_API}?skuIds=J_{sku_id}"
            headers = {
                **self.headers,
                "Host": "p.3.cn",
                "Referer": f"https://item.jd.com/{sku_id}.html",
            }
            data = await self.fetch_json(url, headers=headers)
            if data and len(data) > 0:
                price_info = data[0]
                return PriceRecord(
                    price=Decimal(str(price_info.get("p", 0))),
                    original_price=Decimal(str(price_info.get("m", 0))),
                    discount_price=Decimal(str(price_info.get("op", 0))),
                )
        except Exception as e:
            logger.warning(f"京东价格API获取失败: {sku_id}, 错误: {e}")
        return None

    async def _get_price_from_page(self, sku_id: str) -> Optional[PriceRecord]:
        """通过页面解析价格"""
        url = f"https://item.jd.com/{sku_id}.html"
        html = await self.fetch(url)
        if not html:
            return None

        try:
            soup = BeautifulSoup(html, "lxml")

            # 尝试从页面数据中提取价格
            price = Decimal("0")
            original_price = Decimal("0")

            # 查找价格元素
            price_elem = soup.select_one(".p-price .price")
            if price_elem:
                price_text = price_elem.get_text(strip=True).replace("¥", "").replace(",", "")
                try:
                    price = Decimal(price_text)
                except:
                    pass

            # 查找原价
            origin_elem = soup.select_one(".p-price del")
            if origin_elem:
                origin_text = origin_elem.get_text(strip=True).replace("¥", "").replace(",", "")
                try:
                    original_price = Decimal(origin_text)
                except:
                    original_price = price

            # 获取促销信息
            promotion_info = ""
            promo_elem = soup.select_one(".J-prom-tip")
            if promo_elem:
                promotion_info = promo_elem.get_text(strip=True)

            # 获取库存状态
            stock_status = ""
            stock_elem = soup.select_one("#stock-state")
            if stock_elem:
                stock_status = stock_elem.get_text(strip=True)

            # 获取评价数
            review_count = 0
            review_elem = soup.select_one("#comment-count a")
            if review_elem:
                review_text = review_elem.get_text(strip=True)
                match = re.search(r"(\d+)", review_text.replace("+", "").replace("万", "0000"))
                if match:
                    review_count = int(match.group(1))

            return PriceRecord(
                price=price,
                original_price=original_price if original_price > 0 else price,
                promotion_info=promotion_info,
                stock_status=stock_status,
                review_count=review_count,
            )
        except Exception as e:
            logger.error(f"解析京东价格页面失败: {sku_id}, 错误: {e}")
            return None
