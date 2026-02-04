"""淘宝/天猫爬虫"""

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


@CrawlerFactory.register(Platform.TAOBAO)
class TaobaoCrawler(BaseCrawler):
    """淘宝/天猫爬虫

    注意：淘宝有较强的反爬措施，实际使用时可能需要：
    1. 使用 Selenium/Playwright 模拟浏览器
    2. 使用登录Cookie
    3. 使用代理IP池
    """

    platform = Platform.TAOBAO

    # URL模式
    TAOBAO_URL_PATTERN = re.compile(r"item\.taobao\.com/item\.htm\?.*id=(\d+)")
    TMALL_URL_PATTERN = re.compile(r"detail\.tmall\.com/item\.htm\?.*id=(\d+)")
    TMALL_HK_URL_PATTERN = re.compile(r"detail\.tmall\.hk/.*id=(\d+)")

    @property
    def headers(self) -> Dict[str, str]:
        """淘宝专用请求头"""
        base_headers = super().headers
        base_headers.update({
            "Referer": "https://www.taobao.com/",
        })
        return base_headers

    def parse_sku_from_url(self, url: str) -> Optional[str]:
        """从URL解析商品ID"""
        for pattern in [self.TAOBAO_URL_PATTERN, self.TMALL_URL_PATTERN, self.TMALL_HK_URL_PATTERN]:
            match = pattern.search(url)
            if match:
                return match.group(1)

        # 尝试通用方式
        if "id=" in url:
            match = re.search(r"id=(\d+)", url)
            if match:
                return match.group(1)
        return None

    def _is_tmall(self, url: str) -> bool:
        """判断是否为天猫商品"""
        return "tmall.com" in url or "tmall.hk" in url

    async def get_product_info(self, sku_id: str) -> Optional[Product]:
        """获取商品信息

        注意：由于淘宝的反爬机制，这里提供的是基础实现
        实际生产环境需要使用 Playwright 等工具
        """
        # 先尝试天猫
        url = f"https://detail.tmall.com/item.htm?id={sku_id}"
        product = await self._parse_product_page(url, sku_id)
        if product:
            return product

        # 再尝试淘宝
        url = f"https://item.taobao.com/item.htm?id={sku_id}"
        return await self._parse_product_page(url, sku_id)

    async def _parse_product_page(self, url: str, sku_id: str) -> Optional[Product]:
        """解析商品页面"""
        html = await self.fetch(url)
        if not html:
            return None

        try:
            soup = BeautifulSoup(html, "lxml")

            # 尝试从页面元数据提取信息
            name = ""
            image_url = ""
            shop_name = ""

            # 提取商品名称
            title_elem = soup.select_one("title")
            if title_elem:
                name = title_elem.get_text(strip=True).split("-")[0].strip()

            # 尝试从JSON数据中提取
            script_elems = soup.find_all("script")
            for script in script_elems:
                script_text = script.string or ""
                if "TShop.Setup" in script_text or "g_page_config" in script_text:
                    # 尝试解析嵌入的JSON数据
                    json_match = re.search(r"g_page_config\s*=\s*(\{.*?\});", script_text, re.DOTALL)
                    if json_match:
                        try:
                            config = json.loads(json_match.group(1))
                            item_info = config.get("itemDO", {})
                            name = item_info.get("title", name)
                        except json.JSONDecodeError:
                            pass

            # 提取图片
            og_image = soup.find("meta", property="og:image")
            if og_image:
                image_url = og_image.get("content", "")

            return Product(
                platform=Platform.TAOBAO,
                sku_id=sku_id,
                name=name,
                url=url,
                image_url=image_url,
                shop_name=shop_name,
            )
        except Exception as e:
            logger.error(f"解析淘宝商品信息失败: {sku_id}, 错误: {e}")
            return None

    async def get_price(self, product: Product) -> Optional[PriceRecord]:
        """获取商品价格

        注意：淘宝价格获取较为复杂，可能需要：
        1. 使用移动端API
        2. 使用 Playwright 渲染页面
        3. 使用淘宝联盟API（需要申请）
        """
        sku_id = product.sku_id

        # 尝试从移动端H5页面获取
        price_record = await self._get_price_from_h5(sku_id)
        if price_record:
            return price_record

        # 尝试从PC页面获取
        return await self._get_price_from_page(product.url or f"https://item.taobao.com/item.htm?id={sku_id}")

    async def _get_price_from_h5(self, sku_id: str) -> Optional[PriceRecord]:
        """从H5页面获取价格"""
        url = f"https://h5.m.taobao.com/awp/core/detail.htm?id={sku_id}"
        headers = {
            **self.headers,
            "User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 14_0 like Mac OS X) AppleWebKit/605.1.15",
        }
        html = await self.fetch(url, headers=headers)
        if not html:
            return None

        try:
            # 尝试从页面数据中提取价格
            price_match = re.search(r'"price"\s*:\s*"?([\d.]+)"?', html)
            origin_match = re.search(r'"originPrice"\s*:\s*"?([\d.]+)"?', html)

            if price_match:
                price = Decimal(price_match.group(1))
                original_price = Decimal(origin_match.group(1)) if origin_match else price

                # 提取销量
                sales_match = re.search(r'"sellCount"\s*:\s*"?(\d+)"?', html)
                sales_count = int(sales_match.group(1)) if sales_match else 0

                return PriceRecord(
                    price=price,
                    original_price=original_price,
                    sales_count=sales_count,
                )
        except Exception as e:
            logger.warning(f"解析淘宝H5价格失败: {sku_id}, 错误: {e}")

        return None

    async def _get_price_from_page(self, url: str) -> Optional[PriceRecord]:
        """从PC页面获取价格"""
        html = await self.fetch(url)
        if not html:
            return None

        try:
            soup = BeautifulSoup(html, "lxml")

            price = Decimal("0")
            original_price = Decimal("0")

            # 尝试多种选择器
            price_selectors = [
                ".tb-rmb-num",
                ".tm-price",
                ".J_PromoPriceNum",
                '[class*="Price"]',
            ]

            for selector in price_selectors:
                elem = soup.select_one(selector)
                if elem:
                    price_text = elem.get_text(strip=True)
                    price_text = re.sub(r"[^\d.]", "", price_text)
                    if price_text:
                        try:
                            price = Decimal(price_text)
                            break
                        except:
                            pass

            # 尝试从脚本中提取
            if price == 0:
                for script in soup.find_all("script"):
                    script_text = script.string or ""
                    price_match = re.search(r'"price"\s*:\s*"?([\d.]+)"?', script_text)
                    if price_match:
                        price = Decimal(price_match.group(1))
                        break

            return PriceRecord(
                price=price,
                original_price=original_price if original_price > 0 else price,
            )
        except Exception as e:
            logger.error(f"解析淘宝价格页面失败: {url}, 错误: {e}")
            return None
