"""爬虫基类"""

import asyncio
import logging
from abc import ABC, abstractmethod
from typing import Optional, Dict, Any, Type
from decimal import Decimal
from datetime import datetime

import httpx
from fake_useragent import UserAgent

from ..models.product import Product, Platform
from ..models.price_record import PriceRecord


logger = logging.getLogger(__name__)


class BaseCrawler(ABC):
    """爬虫基类"""

    platform: Platform = None

    def __init__(self, config: Dict[str, Any] = None):
        self.config = config or {}
        self.request_interval = self.config.get("request_interval", 2)
        self.timeout = self.config.get("timeout", 30)
        self.max_retries = self.config.get("max_retries", 3)
        self.use_proxy = self.config.get("use_proxy", False)
        self.proxy_pool_url = self.config.get("proxy_pool_url", "")
        self._ua = UserAgent()
        self._last_request_time = 0

    @property
    def headers(self) -> Dict[str, str]:
        """获取请求头"""
        return {
            "User-Agent": self._ua.random,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
            "Accept-Encoding": "gzip, deflate, br",
            "Connection": "keep-alive",
        }

    async def _rate_limit(self):
        """请求频率控制"""
        now = asyncio.get_event_loop().time()
        elapsed = now - self._last_request_time
        if elapsed < self.request_interval:
            await asyncio.sleep(self.request_interval - elapsed)
        self._last_request_time = asyncio.get_event_loop().time()

    async def _get_proxy(self) -> Optional[str]:
        """从代理池获取代理"""
        if not self.use_proxy or not self.proxy_pool_url:
            return None
        try:
            async with httpx.AsyncClient() as client:
                resp = await client.get(self.proxy_pool_url)
                return resp.text.strip()
        except Exception as e:
            logger.warning(f"获取代理失败: {e}")
            return None

    async def fetch(self, url: str, **kwargs) -> Optional[str]:
        """发送HTTP请求"""
        await self._rate_limit()

        proxy = await self._get_proxy()
        proxies = {"all://": proxy} if proxy else None

        for attempt in range(self.max_retries):
            try:
                async with httpx.AsyncClient(
                    timeout=self.timeout,
                    proxies=proxies,
                    follow_redirects=True,
                ) as client:
                    headers = {**self.headers, **kwargs.pop("headers", {})}
                    resp = await client.get(url, headers=headers, **kwargs)
                    resp.raise_for_status()
                    return resp.text
            except httpx.TimeoutException:
                logger.warning(f"请求超时 (尝试 {attempt + 1}/{self.max_retries}): {url}")
            except httpx.HTTPStatusError as e:
                logger.warning(f"HTTP错误 {e.response.status_code} (尝试 {attempt + 1}/{self.max_retries}): {url}")
            except Exception as e:
                logger.warning(f"请求失败 (尝试 {attempt + 1}/{self.max_retries}): {url}, 错误: {e}")

            if attempt < self.max_retries - 1:
                await asyncio.sleep(2 ** attempt)  # 指数退避

        return None

    async def fetch_json(self, url: str, **kwargs) -> Optional[Dict]:
        """发送HTTP请求并返回JSON"""
        await self._rate_limit()

        proxy = await self._get_proxy()
        proxies = {"all://": proxy} if proxy else None

        for attempt in range(self.max_retries):
            try:
                async with httpx.AsyncClient(
                    timeout=self.timeout,
                    proxies=proxies,
                    follow_redirects=True,
                ) as client:
                    headers = {**self.headers, **kwargs.pop("headers", {})}
                    resp = await client.get(url, headers=headers, **kwargs)
                    resp.raise_for_status()
                    return resp.json()
            except Exception as e:
                logger.warning(f"JSON请求失败 (尝试 {attempt + 1}/{self.max_retries}): {url}, 错误: {e}")
                if attempt < self.max_retries - 1:
                    await asyncio.sleep(2 ** attempt)

        return None

    @abstractmethod
    async def get_product_info(self, sku_id: str) -> Optional[Product]:
        """获取商品信息"""
        pass

    @abstractmethod
    async def get_price(self, product: Product) -> Optional[PriceRecord]:
        """获取商品价格"""
        pass

    @abstractmethod
    def parse_sku_from_url(self, url: str) -> Optional[str]:
        """从URL解析SKU ID"""
        pass

    async def crawl(self, product: Product) -> Optional[PriceRecord]:
        """爬取商品价格"""
        try:
            price_record = await self.get_price(product)
            if price_record:
                price_record.product_id = product.id
                price_record.crawled_at = datetime.now()
                logger.info(f"爬取成功: {product.name} @ {product.platform_name} = ¥{price_record.price}")
            return price_record
        except Exception as e:
            logger.error(f"爬取失败: {product.name} @ {product.platform_name}, 错误: {e}")
            return None


class CrawlerFactory:
    """爬虫工厂"""

    _crawlers: Dict[Platform, Type[BaseCrawler]] = {}

    @classmethod
    def register(cls, platform: Platform):
        """注册爬虫装饰器"""
        def decorator(crawler_cls: Type[BaseCrawler]):
            cls._crawlers[platform] = crawler_cls
            return crawler_cls
        return decorator

    @classmethod
    def create(cls, platform: Platform, config: Dict[str, Any] = None) -> BaseCrawler:
        """创建爬虫实例"""
        crawler_cls = cls._crawlers.get(platform)
        if not crawler_cls:
            raise ValueError(f"不支持的平台: {platform}")
        return crawler_cls(config)

    @classmethod
    def get_all_platforms(cls) -> list:
        """获取所有支持的平台"""
        return list(cls._crawlers.keys())
