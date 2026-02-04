"""爬虫模块"""

from .base import BaseCrawler, CrawlerFactory
from .jd import JDCrawler
from .taobao import TaobaoCrawler
from .pdd import PDDCrawler
from .douyin import DouyinCrawler

__all__ = [
    "BaseCrawler",
    "CrawlerFactory",
    "JDCrawler",
    "TaobaoCrawler",
    "PDDCrawler",
    "DouyinCrawler",
]
