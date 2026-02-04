# 商品价格追踪平台

跨平台商品价格监控工具，支持京东、淘宝、拼多多、抖音电商。

## 功能特性

- **多平台支持**：京东、淘宝/天猫、拼多多、抖音电商
- **定时爬取**：自动定时爬取商品价格
- **SKU映射**：支持同一商品在不同平台的关联映射
- **价格统计**：时间序列统计、价格趋势分析
- **图表生成**：价格走势图、跨平台对比图、汇总仪表板
- **消息推送**：支持钉钉、邮件、Webhook等推送方式
- **价格预警**：价格异常变动自动提醒

## 项目结构

```
.
├── config/
│   └── config.yaml          # 配置文件
├── src/
│   ├── models/              # 数据模型
│   │   ├── product.py       # 商品模型
│   │   ├── price_record.py  # 价格记录
│   │   └── sku_mapping.py   # SKU映射
│   ├── crawlers/            # 爬虫模块
│   │   ├── base.py          # 爬虫基类
│   │   ├── jd.py            # 京东爬虫
│   │   ├── taobao.py        # 淘宝爬虫
│   │   ├── pdd.py           # 拼多多爬虫
│   │   └── douyin.py        # 抖音爬虫
│   ├── storage/             # 数据存储
│   │   └── database.py      # 数据库操作
│   ├── analytics/           # 统计分析
│   │   └── statistics.py    # 统计计算
│   ├── visualization/       # 可视化
│   │   └── charts.py        # 图表生成
│   ├── notification/        # 消息推送
│   │   └── pusher.py        # 推送器
│   └── scheduler/           # 调度器
│       └── tasks.py         # 定时任务
├── data/                    # 数据目录
├── output/charts/           # 图表输出
├── logs/                    # 日志目录
├── requirements.txt
├── main.py                  # 主入口
└── README.md
```

## 安装

```bash
# 安装依赖
pip install -r requirements.txt

# 如果需要使用 Playwright 进行浏览器模拟
playwright install chromium
```

## 配置

编辑 `config/config.yaml` 配置文件：

```yaml
# 数据库配置
database:
  type: sqlite
  path: data/price_tracker.db

# 爬虫配置
crawler:
  request_interval: 2      # 请求间隔(秒)
  timeout: 30              # 超时时间
  max_retries: 3           # 重试次数

# 定时任务配置
scheduler:
  crawl_interval_hours: 6  # 爬取间隔(小时)
  report_cron: "0 9 * * *" # 报告时间(每天9点)

# 推送配置
notification:
  type: dingtalk           # webhook/dingtalk/email
  dingtalk:
    webhook_url: "https://oapi.dingtalk.com/robot/send?access_token=xxx"
    secret: "SEC..."
```

## 使用方法

### 1. 创建商品组

商品组用于关联同一商品在不同平台的SKU：

```bash
python main.py add-group -n "iPhone 16 Pro 256GB" -b "Apple" -m "A3096"
```

### 2. 添加商品

从商品URL自动识别平台并添加：

```bash
# 添加京东商品
python main.py add -u "https://item.jd.com/100038004347.html" -g 1

# 添加淘宝商品
python main.py add -u "https://item.taobao.com/item.htm?id=xxx" -g 1

# 添加拼多多商品
python main.py add -u "https://mobile.yangkeduo.com/goods.html?goods_id=xxx" -g 1
```

### 3. 查看商品列表

```bash
python main.py list
python main.py list-groups
```

### 4. 启动定时任务服务

```bash
python main.py run
```

### 5. 手动执行爬取

```bash
python main.py crawl
```

### 6. 查看价格历史

```bash
python main.py history 1 -l 50
```

### 7. 跨平台价格对比

```bash
python main.py compare -g 1 -d 30
```

### 8. 生成图表

```bash
# 生成商品组对比图
python main.py chart -g 1

# 生成所有图表
python main.py chart
```

## SKU映射说明

不同平台同一商品的SKU不同，需要手动建立映射关系：

1. 创建商品组（代表一个实际商品）
2. 将各平台的商品添加到同一商品组
3. 系统自动进行跨平台价格对比

示例：
```bash
# 创建商品组
python main.py add-group -n "小米14 Ultra 16+512G"

# 添加各平台商品到组（假设组ID为1）
python main.py add -u "https://item.jd.com/xxx.html" -g 1
python main.py add -u "https://item.taobao.com/item.htm?id=xxx" -g 1
python main.py add -u "https://mobile.yangkeduo.com/goods.html?goods_id=xxx" -g 1
```

## 注意事项

1. **反爬限制**：各电商平台有反爬机制，建议：
   - 设置合理的请求间隔
   - 使用代理IP池
   - 必要时使用 Playwright 模拟浏览器

2. **数据准确性**：爬取的价格可能与实际页面略有差异（如登录用户专享价）

3. **合规使用**：请遵守各平台的使用条款，仅用于个人价格监控

## License

MIT
