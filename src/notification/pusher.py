"""消息推送模块"""

import json
import hmac
import hashlib
import base64
import time
import logging
import smtplib
from abc import ABC, abstractmethod
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from email.mime.image import MIMEImage
from typing import List, Dict, Any, Optional
from pathlib import Path
from urllib.parse import quote_plus

import httpx


logger = logging.getLogger(__name__)


class NotificationPusher(ABC):
    """通知推送基类"""

    @abstractmethod
    async def send_text(self, title: str, content: str) -> bool:
        """发送文本消息"""
        pass

    @abstractmethod
    async def send_markdown(self, title: str, content: str) -> bool:
        """发送Markdown消息"""
        pass

    @abstractmethod
    async def send_image(self, title: str, image_path: str, content: str = "") -> bool:
        """发送图片消息"""
        pass

    async def send_price_alert(
        self,
        product_name: str,
        platform: str,
        old_price: float,
        new_price: float,
        change_rate: float,
        url: str = "",
    ) -> bool:
        """发送价格变动提醒"""
        direction = "下降" if change_rate < 0 else "上涨"
        emoji = "📉" if change_rate < 0 else "📈"

        title = f"{emoji} 价格{direction}提醒"
        content = f"""
## {product_name}

**平台**: {platform}
**原价**: ¥{old_price:.2f}
**现价**: ¥{new_price:.2f}
**变化**: {change_rate*100:+.1f}%

{f"[查看商品]({url})" if url else ""}
        """
        return await self.send_markdown(title, content.strip())

    async def send_daily_report(
        self,
        report_data: Dict[str, Any],
        chart_paths: List[str] = None,
    ) -> bool:
        """发送每日报告"""
        title = f"📊 价格追踪日报 ({report_data.get('generated_at', '')[:10]})"

        summary = report_data.get("summary", {})
        content = f"""
## 价格追踪日报

**统计周期**: 近{report_data.get('period_days', 7)}天
**商品组数**: {summary.get('total_groups', 0)}
**商品总数**: {summary.get('total_products', 0)}
**价格下降**: {summary.get('price_drops', 0)}个商品
**价格上涨**: {summary.get('price_rises', 0)}个商品

### 各商品组概况
"""
        for group in report_data.get("groups", [])[:5]:
            content += f"""
#### {group.get('group_name', '未知')}
- 最低价平台: **{group.get('lowest_platform', '-')}** ¥{group.get('lowest_price', 0):.2f}
- 最高价平台: {group.get('highest_platform', '-')} ¥{group.get('highest_price', 0):.2f}
- 价差: ¥{group.get('price_diff', 0):.2f} ({group.get('price_diff_rate', 0)*100:.1f}%)
"""

        # 先发送文本
        result = await self.send_markdown(title, content)

        # 再发送图表
        if chart_paths:
            for chart_path in chart_paths:
                if Path(chart_path).exists():
                    await self.send_image("价格趋势图", chart_path)

        return result


class WebhookPusher(NotificationPusher):
    """通用Webhook推送"""

    def __init__(self, webhook_url: str):
        self.webhook_url = webhook_url

    async def send_text(self, title: str, content: str) -> bool:
        """发送文本消息"""
        payload = {
            "msgtype": "text",
            "text": {
                "content": f"{title}\n\n{content}"
            }
        }
        return await self._send(payload)

    async def send_markdown(self, title: str, content: str) -> bool:
        """发送Markdown消息"""
        payload = {
            "msgtype": "markdown",
            "markdown": {
                "title": title,
                "text": content
            }
        }
        return await self._send(payload)

    async def send_image(self, title: str, image_path: str, content: str = "") -> bool:
        """发送图片（需要图片URL，本地文件需要先上传）"""
        # Webhook通常需要图片URL，这里简化处理
        logger.warning("Webhook不支持直接发送本地图片，请使用其他推送方式")
        return False

    async def _send(self, payload: dict) -> bool:
        """发送请求"""
        try:
            async with httpx.AsyncClient() as client:
                resp = await client.post(
                    self.webhook_url,
                    json=payload,
                    headers={"Content-Type": "application/json"},
                    timeout=10,
                )
                if resp.status_code == 200:
                    result = resp.json()
                    if result.get("errcode", 0) == 0:
                        logger.info("Webhook消息发送成功")
                        return True
                    logger.error(f"Webhook返回错误: {result}")
                else:
                    logger.error(f"Webhook请求失败: {resp.status_code}")
        except Exception as e:
            logger.error(f"Webhook发送异常: {e}")
        return False


class DingTalkPusher(NotificationPusher):
    """钉钉机器人推送"""

    def __init__(self, webhook_url: str, secret: str = ""):
        self.webhook_url = webhook_url
        self.secret = secret

    def _get_sign(self) -> tuple:
        """生成签名"""
        if not self.secret:
            return ("", "")

        timestamp = str(round(time.time() * 1000))
        secret_enc = self.secret.encode("utf-8")
        string_to_sign = f"{timestamp}\n{self.secret}"
        string_to_sign_enc = string_to_sign.encode("utf-8")
        hmac_code = hmac.new(secret_enc, string_to_sign_enc, digestmod=hashlib.sha256).digest()
        sign = quote_plus(base64.b64encode(hmac_code))
        return (timestamp, sign)

    def _get_url(self) -> str:
        """获取带签名的URL"""
        if not self.secret:
            return self.webhook_url

        timestamp, sign = self._get_sign()
        return f"{self.webhook_url}&timestamp={timestamp}&sign={sign}"

    async def send_text(self, title: str, content: str) -> bool:
        """发送文本消息"""
        payload = {
            "msgtype": "text",
            "text": {
                "content": f"{title}\n\n{content}"
            }
        }
        return await self._send(payload)

    async def send_markdown(self, title: str, content: str) -> bool:
        """发送Markdown消息"""
        payload = {
            "msgtype": "markdown",
            "markdown": {
                "title": title,
                "text": content
            }
        }
        return await self._send(payload)

    async def send_image(self, title: str, image_path: str, content: str = "") -> bool:
        """发送图片（钉钉需要图片URL）"""
        # 钉钉不支持直接发送本地图片，需要先上传到图床
        logger.warning("钉钉不支持直接发送本地图片")
        return False

    async def send_action_card(
        self,
        title: str,
        content: str,
        buttons: List[Dict[str, str]],
    ) -> bool:
        """发送卡片消息

        Args:
            title: 标题
            content: Markdown内容
            buttons: 按钮列表 [{"title": "按钮文字", "actionURL": "跳转链接"}]
        """
        payload = {
            "msgtype": "actionCard",
            "actionCard": {
                "title": title,
                "text": content,
                "btnOrientation": "1",  # 横向排列
                "btns": buttons
            }
        }
        return await self._send(payload)

    async def _send(self, payload: dict) -> bool:
        """发送请求"""
        try:
            async with httpx.AsyncClient() as client:
                resp = await client.post(
                    self._get_url(),
                    json=payload,
                    headers={"Content-Type": "application/json"},
                    timeout=10,
                )
                if resp.status_code == 200:
                    result = resp.json()
                    if result.get("errcode", 0) == 0:
                        logger.info("钉钉消息发送成功")
                        return True
                    logger.error(f"钉钉返回错误: {result}")
                else:
                    logger.error(f"钉钉请求失败: {resp.status_code}")
        except Exception as e:
            logger.error(f"钉钉发送异常: {e}")
        return False


class EmailPusher(NotificationPusher):
    """邮件推送"""

    def __init__(
        self,
        smtp_host: str,
        smtp_port: int,
        username: str,
        password: str,
        recipients: List[str],
        use_ssl: bool = True,
    ):
        self.smtp_host = smtp_host
        self.smtp_port = smtp_port
        self.username = username
        self.password = password
        self.recipients = recipients
        self.use_ssl = use_ssl

    async def send_text(self, title: str, content: str) -> bool:
        """发送文本邮件"""
        return self._send_email(title, content, is_html=False)

    async def send_markdown(self, title: str, content: str) -> bool:
        """发送Markdown邮件（转换为HTML）"""
        # 简单的Markdown转HTML
        html_content = self._markdown_to_html(content)
        return self._send_email(title, html_content, is_html=True)

    async def send_image(self, title: str, image_path: str, content: str = "") -> bool:
        """发送带图片的邮件"""
        return self._send_email_with_image(title, content, image_path)

    def _markdown_to_html(self, md_content: str) -> str:
        """简单的Markdown转HTML"""
        html = md_content
        # 标题
        import re
        html = re.sub(r"^### (.+)$", r"<h3>\1</h3>", html, flags=re.MULTILINE)
        html = re.sub(r"^## (.+)$", r"<h2>\1</h2>", html, flags=re.MULTILINE)
        html = re.sub(r"^# (.+)$", r"<h1>\1</h1>", html, flags=re.MULTILINE)
        # 粗体
        html = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", html)
        # 链接
        html = re.sub(r"\[(.+?)\]\((.+?)\)", r'<a href="\2">\1</a>', html)
        # 列表
        html = re.sub(r"^- (.+)$", r"<li>\1</li>", html, flags=re.MULTILINE)
        # 换行
        html = html.replace("\n", "<br>\n")

        return f"""
        <html>
        <head>
            <style>
                body {{ font-family: Arial, sans-serif; padding: 20px; }}
                h1, h2, h3 {{ color: #333; }}
                strong {{ color: #e53935; }}
            </style>
        </head>
        <body>{html}</body>
        </html>
        """

    def _send_email(self, subject: str, content: str, is_html: bool = False) -> bool:
        """发送邮件"""
        try:
            msg = MIMEMultipart()
            msg["Subject"] = subject
            msg["From"] = self.username
            msg["To"] = ", ".join(self.recipients)

            if is_html:
                msg.attach(MIMEText(content, "html", "utf-8"))
            else:
                msg.attach(MIMEText(content, "plain", "utf-8"))

            if self.use_ssl:
                with smtplib.SMTP_SSL(self.smtp_host, self.smtp_port) as server:
                    server.login(self.username, self.password)
                    server.sendmail(self.username, self.recipients, msg.as_string())
            else:
                with smtplib.SMTP(self.smtp_host, self.smtp_port) as server:
                    server.starttls()
                    server.login(self.username, self.password)
                    server.sendmail(self.username, self.recipients, msg.as_string())

            logger.info("邮件发送成功")
            return True
        except Exception as e:
            logger.error(f"邮件发送失败: {e}")
            return False

    def _send_email_with_image(self, subject: str, content: str, image_path: str) -> bool:
        """发送带图片的邮件"""
        try:
            msg = MIMEMultipart()
            msg["Subject"] = subject
            msg["From"] = self.username
            msg["To"] = ", ".join(self.recipients)

            # 添加文本内容
            html_content = f"""
            <html>
            <body>
                <p>{content}</p>
                <img src="cid:chart_image">
            </body>
            </html>
            """
            msg.attach(MIMEText(html_content, "html", "utf-8"))

            # 添加图片
            with open(image_path, "rb") as f:
                img = MIMEImage(f.read())
                img.add_header("Content-ID", "<chart_image>")
                msg.attach(img)

            if self.use_ssl:
                with smtplib.SMTP_SSL(self.smtp_host, self.smtp_port) as server:
                    server.login(self.username, self.password)
                    server.sendmail(self.username, self.recipients, msg.as_string())
            else:
                with smtplib.SMTP(self.smtp_host, self.smtp_port) as server:
                    server.starttls()
                    server.login(self.username, self.password)
                    server.sendmail(self.username, self.recipients, msg.as_string())

            logger.info("带图邮件发送成功")
            return True
        except Exception as e:
            logger.error(f"带图邮件发送失败: {e}")
            return False


def create_pusher(config: Dict[str, Any]) -> Optional[NotificationPusher]:
    """根据配置创建推送器"""
    push_type = config.get("type", "webhook")

    if push_type == "webhook":
        url = config.get("webhook", {}).get("url", "")
        if url:
            return WebhookPusher(url)

    elif push_type == "dingtalk":
        dingtalk_config = config.get("dingtalk", {})
        url = dingtalk_config.get("webhook_url", "")
        secret = dingtalk_config.get("secret", "")
        if url:
            return DingTalkPusher(url, secret)

    elif push_type == "email":
        email_config = config.get("email", {})
        if email_config.get("smtp_host"):
            return EmailPusher(
                smtp_host=email_config.get("smtp_host", ""),
                smtp_port=email_config.get("smtp_port", 465),
                username=email_config.get("username", ""),
                password=email_config.get("password", ""),
                recipients=email_config.get("recipients", []),
            )

    logger.warning(f"无法创建推送器: {push_type}")
    return None
