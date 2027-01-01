# xfinance

个人股票查看器。同一只股票，可以换成人民币、美元、日元看，也可以换成多少盎司黄金、多少克上金所金、多少桶 WTI 或布伦特来看。

FastAPI + Vue 3 + lightweight-charts。uv 管理后端依赖，SQLite 本地缓存，一条命令启动开发环境。

![总览](docs/screenshot-overview.png)

## 功能

- **行情总览**：8 个主要指数（上证、深成、创业板、上证50、标普500、纳斯达克、道琼斯、恒生）、自选股、8 个汇率卡片（DXY、EURUSD、USDJPY、GBPUSD、USDCNY、CNYHKD、USDHKD、USDCHF）、黄金 / 白银 / WTI / 布伦特 / 上金所金 / COMEX 铜、美债 1 / 2 / 5 / 10 / 30 年期收益率、收益率曲线和各期限走势。每 10 秒刷新，卡片点击进入 K 线。自选股最多显示 7 行，滚动条隐藏，鼠标滚轮可用。
- **股票查看**：A 股、ETF、LOF、指数、道琼斯、S&P 500、纳斯达克、恒生、港股、美元指数、美元/瑞郎、离岸人民币和 COMEX 铜搜索。实时快照与五档盘口，日 / 周 / 月 K 线，前复权 / 后复权 / 不复权，区间可选 1 年、3 年、5 年、8 年、10 年、20 年和全部。
- **市场估值**：顶部“估值”页展示主要指数（沪深300、上证50、中证500、中证1000、中证800、中证A500）的市盈率（TTM）走势、历史均值与 ±1σ 参考线、8 年周频历史分位和当前估值区间。
- **公司基本面**：A 股正股详情页拆分为“公司行情”和“基本面”。基本面上方展示总市值、营收 TTM、PE、净利率、毛利率、ROE、资产负债率、股息率等核心指标与近五年营收/利润/净资产/市值 CAGR，下方提供业绩趋势、利润趋势、公司分红、资产负债、估值分析（PE/PS/PB/股息率）五个子页签。
- **主题切换**：右上角提供深色/浅色主题切换按钮，选择保存在浏览器本地。
- **计价切换**：人民币、美元、日元、欧元、英镑、港币、瑞郎、黄金（美元/盎司）、上金所金（人民币/克）、白银、WTI、布伦特。支持起点归一化。切换标的时默认跟随标的原生货币，找不到对应计价物时回到人民币，工具栏提供一键重置。
- **技术指标**：主图 MA / BOLL，副图成交量、MACD，可选 RSI / KDJ。偏好保存在浏览器本地。
- **图表类型**：数据源提供真实 OHLC 的 A 股、指数、商品、LOF 和离岸人民币默认使用 K 线；只有单一收盘值的汇率、美债收益率和自定义指数使用曲线。
- **自定义指数**：安全的四则运算表达式，例如 `XAUUSD / WTIUSD`。支持 `@名称` 引用已有指数，显示滚动分位与全历史分位，区间与详情页一致。价格序列按各标的原币计算，不做汇率折算，跨币种含义由使用者判断。
- **金融工具**：定投回测、相关性矩阵、复利计算器。全部走同一套服务端计价函数。
- **数据健壮性**：真实数据优先，失败时使用已有真实缓存或报错，不回退、不写入演示数据；演示数据仅在显式 `demo` 模式下使用。测试全部离线。

![标的详情](docs/screenshot-instrument.png)

![市场估值](docs/screenshot-valuation.png)

![公司基本面](docs/screenshot-fundamentals.png)

![基本面估值分析](docs/screenshot-fundamentals-valuation.png)

![浅色主题](docs/screenshot-valuation-light.png)

![自定义指数](docs/screenshot-custom-index.png)

![工具箱](docs/screenshot-tools.png)

## 快速开始

需要 Python 3.12+、[uv](https://docs.astral.sh/uv/)、Node 20.19+ 或 22.12+。

```bash
uv sync

# 一条命令同时启动 FastAPI 和 Vite
uv run python scripts/devserver.py
```

打开 `http://127.0.0.1:5173`。`/api` 由 Vite 代理到 `http://127.0.0.1:28473`，浏览器只看到一个源。

## 一键启动

仓库根目录提供三个双击/直接运行即可的脚本：

| 系统 | 脚本 | 使用方式 |
| --- | --- | --- |
| Windows | `start-windows.bat` | 双击运行 |
| macOS | `start-mac.command` | 在 Finder 中双击；首次被拦截时右键选择“打开” |
| Linux | `start-linux.sh` | `chmod +x start-linux.sh && ./start-linux.sh` |

脚本会依次：

1. 检查 `uv`，没有则调用官方安装脚本安装。
2. 执行 `uv sync` 安装 Python 依赖。
3. 如果 `app/frontend-build` 不存在，调用 `npm install` 和 `npm run build` 构建前端。首次构建需要 Node.js 20.19+ 或 22.12+。
4. 以单端口启动 `xfinance-app`，默认打开 `http://127.0.0.1:28473`。

常用环境变量：

```bash
XFINANCE_PORT=28474 XFINANCE_DATA_MODE=demo ./start-linux.sh
XFINANCE_DATA_DIR=/path/to/data ./start-linux.sh
```

macOS / Linux 也可以把额外参数直接传给应用，例如 `./start-linux.sh --no-browser`。

脚本把 uv、Python 和 npm 缓存放在项目内的 `.uvcache`、`.uvpython`、`.npmcache`，不污染用户目录。需要前端热更新时仍使用 `uv run python scripts/devserver.py`；一键脚本启动的是生产单端口版本。

按 `Ctrl+C` 停止。

想先不连外网：

```bash
uv run python scripts/devserver.py --data-mode demo
```

### 只跑后端

```bash
uv run python -m app --port 28473
# 或
uv run xfinance-app
```

如果没有 `app/frontend-build`，根路径会显示一段启动说明，API 仍可用，文档在 `/docs`。

### 生产构建

```bash
cd frontend
npm install
npm run build
cd ..
uv run xfinance-app
```

构建产物写入 `app/frontend-build`，FastAPI 直接托管，SPA 深链接会回退到 `index.html`。

### 打包成 wheel

```bash
uv build
uv tool install dist/xfinance-0.1.0-py3-none-any.whl
xfinance-app
```

Hatch 构建钩子会先构建前端再打 wheel，静态资源随包分发。

## 计价模型

一条纯函数把任何价格换算成任何计价物：

```
asset_usd  = price_in_asset_currency * fx(asset_currency -> USD)
quoted     = asset_usd / numeraire_value_usd
normalized = quoted / quoted[window_start]
```

`numeraire_value_usd` 只由注册表决定。USD 为 1；CNY / JPY / EUR 取 `1 / USDXXX`；黄金取 `XAUUSD`；上金所金取 `AU9999 / USDCNY`；原油取 `WTIUSD` 或 `BRENTUSD`。

汇率、商品、美债都按日期对齐并向前填充。缺少某段计价序列时跳过该日期，而不是编造价格。

## 数据源

| 数据 | 主源 | 失败时 |
| --- | --- | --- |
| A 股 / ETF / 指数 K 线、快照 | eltdx（通达信 7709，服务端复权） | 真实缓存或报错 |
| 证券代码表 | eltdx 代码表，12 小时缓存；LOF 按名称和代码段识别 | 内置目录 |
| 美元兑主要货币日线 | Frankfurter（ECB，含 HKD、CHF，1999 年起） | 真实缓存或报错 |
| 人民币/港币日线与快照 | 新浪 `fx_scnyhkd`（直连行情，不做交叉换算） | 真实缓存或报错 |
| 道琼斯 / 标普 500 / 恒生 / 美元指数 / 中国海洋石油 / 离岸人民币日线 | 东方财富图表接口 | 真实缓存或报错 |
| 纳斯达克综合日线 | 新浪美股历史接口（2004 年起） | 真实缓存或报错 |
| 上述全球标的快照 | 新浪 `gb_*` / `DINIW` / `hk*` / `fx_susdcnh` / `fx_scnyhkd` / `fx_seurusd` / `fx_sgbpusd` / `fx_susdhkd` / `fx_susdchf` | 日线最后两根 |
| 黄金 / 白银 / 铜 / WTI / 布伦特 / 上金所 Au99.99 日线 | 东方财富图表接口 | 真实缓存或报错 |
| 商品实时快照 | 新浪 `hf_*` / `SGE_AU9999` | 日线最后两根 |
| 美债收益率 | 美国财政部 CSV（1990 年起） | 真实缓存或报错 |
| A 股公司财报、分红与资产负债表 | 东方财富数据中心（营收、毛利率、扣非净利、经营现金流、资产负债科目） | 真实缓存或报错 |
| 主要指数市盈率历史（沪深300 / 上证50 / 中证500 / 中证1000 / 中证800 / 中证A500） | 中证指数官网 | 真实缓存或报错 |

`XFINANCE_DATA_MODE=auto|live|demo`。`auto` 与 `live` 只访问真实数据源，失败时使用已有真实缓存或报错，不回退也不写入演示数据；`demo` 不访问外网，仅用于离线体验和测试。非 `demo` 模式启动时会自动清理此前混入缓存的演示数据行。

## 项目结构

```
.
├── frontend/                   Vue 3 + Vite
│   ├── src/
│   │   ├── views/              总览、市场估值、标的详情、自定义指数、工具箱
│   │   ├── components/         K 线、基本面看板、SVG 组合图、收益率曲线、搜索、弹窗、迷你走势
│   │   └── composables/        图表偏好、主题切换、提示
│   ├── vite-plugin-fastapi.js  开发时把 /api 代理到 FastAPI
│   └── package.json
├── app/                        Python 包
│   ├── __main__.py             CLI 入口，内嵌 uvicorn
│   ├── app.py                  应用装配、静态资源、异常处理
│   ├── api/                    HTTP 边界
│   ├── services/               用例编排
│   ├── domain/                 纯函数：计价、指标、DSL、统计
│   ├── repositories/           SQLAlchemy 仓储与 Alembic 迁移
│   ├── infrastructure/         外部数据源、缓存
│   └── frontend-build/         Vue 构建产物，随 wheel 分发
├── scripts/
│   ├── devserver.py            同时启动 Vite 与 FastAPI
│   └── fastapi-vue/
│       ├── buildhook.py        Hatch 构建钩子
│       ├── buildutil.py        前端构建
│       └── devutil.py          子进程与健康检查
├── start-windows.bat           Windows 一键启动
├── start-mac.command           macOS 一键启动
├── start-linux.sh              Linux 一键启动
├── tests/                      离线测试
├── alembic.ini
├── pyproject.toml
└── PLAN.md
```

分层方向是 `api -> services -> domain <- repositories`。`domain` 不依赖 FastAPI、SQLAlchemy 或 httpx，因此计价、指标、表达式、回测都可以脱离框架测试。

## 配置

pydantic-settings 读取环境变量和 `.env`，前缀 `XFINANCE_`。

| 变量 | 默认 | 说明 |
| --- | --- | --- |
| `XFINANCE_DATA_DIR` | `~/.xfinance` | SQLite 与数据目录 |
| `XFINANCE_DATABASE_URL` | `sqlite+pysqlite:///{data_dir}/xfinance.db` | 覆盖数据库地址 |
| `XFINANCE_DATA_MODE` | `auto` | `auto` / `live` 只访问真实数据源；`demo` 使用离线演示数据 |
| `XFINANCE_HOST` | `127.0.0.1` | 监听地址 |
| `XFINANCE_PORT` | `28473` | 监听端口 |
| `XFINANCE_UPSTREAM_TIMEOUT` | `8` | 外部请求超时秒数 |
| `XFINANCE_SNAPSHOT_TTL` | `5` | 股票快照缓存秒数 |
| `XFINANCE_FUNDAMENTALS_TTL` | `86400` | 财报与分红缓存秒数 |
| `XFINANCE_BENCHMARK_TTL` | `86400` | 沪深300市盈率缓存秒数 |
| `XFINANCE_DEMO_AS_OF` | 今天 | 演示数据截止日，测试用 |
| `XFINANCE_FRONTEND_BUILD` | 包内 `frontend-build` | 静态资源目录 |
| `XFINANCE_LOG_LEVEL` | `INFO` | 日志级别 |

命令行参数覆盖对应配置：

```bash
uv run python -m app --host 0.0.0.0 --port 28474 \
  --data-mode demo --data-dir ./data --no-browser
```

## API

所有 JSON 响应形如 `{"data": ..., "meta": {"source": ..., "generated_at": ...}}`，错误形如 `{"error": {"code": ..., "message": ...}}`。

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/overview` | 总览卡片、市场状态、数据源 |
| GET | `/api/valuations` | 市场整体估值：主要指数 PE(TTM) 周频序列、均值、±1σ 与历史分位 |
| GET | `/api/search?q=` | 代码或名称搜索 |
| GET | `/api/instruments/{symbol}` | 标的元信息 |
| GET | `/api/instruments/{symbol}/snapshot` | 快照与五档 |
| GET | `/api/instruments/{symbol}/chart` | K 线、指标、计价、归一化 |
| GET | `/api/instruments/{symbol}/ratios` | A 股正股的市盈率（含沪深300市盈率对比）、股息率、ROE 曲线 |
| GET | `/api/instruments/{symbol}/fundamentals` | A 股正股基本面：摘要指标、五年 CAGR、业绩/利润/分红/资产负债、PE/PS/PB/股息率估值序列 |
| GET | `/api/watchlist` | 自选股列表 |
| POST/DELETE | `/api/watchlist/{symbol}` | 加入 / 移出自选 |
| GET | `/api/custom-indices` | 自定义指数列表 |
| POST | `/api/custom-indices` | 新建自定义指数 |
| DELETE | `/api/custom-indices/{id}` | 删除自定义指数 |
| POST | `/api/custom-indices/validate` | 表达式校验 |
| GET | `/api/custom-indices/{id}/chart` | 表达式图表与分位 |
| GET | `/api/tools/dca` | 定投回测 |
| GET | `/api/tools/correlation` | 相关性矩阵 |
| POST | `/api/tools/compound` | 复利计算 |

图表参数：`timeframe=1d|1w|1m`、`adjust=none|qfq|hfq`、`numeraire=CNY|USD|XAU|XAU_CNY_G|WTI|...`、`normalize=true|false`、`range=1y|3y|5y|8y|10y|20y|max`、`indicators=ma:20,ma:60,boll:20,macd,rsi:14,kdj`。`/ratios` 接受相同的 `range` 参数。

示例：

```bash
curl 'http://127.0.0.1:28473/api/instruments/SH600519/chart?numeraire=XAU&range=1y&normalize=true'
```

## 性能

总览每 10 秒轮询。`/api/overview` 只读取已有缓存并立即返回；缺失或过期的数据由后台线程按同步键去重刷新，不再阻塞页面加载。自定义指数卡片在总览只读缓存，不触发网络请求；快照回退也不会在总览请求中同步抓取缺失 K 线。后端按标的开市状态刷新，已收盘的标的跳过快照请求和同步。卡片 sparkline 只读取最近 45 根日线，主页响应只保留卡片实际使用的字段，不返回完整历史。

## 测试

```bash
uv run pytest
```

全部用例离线运行：计价换算、指标、表达式 DSL、统计与回测、降采样、公司估值计算与卡片一致性、API 生命周期、自选股、自定义指数、工具接口、时间戳与错误响应、外部数据源解析与演示缓存清理。测试固定 `demo_as_of`，不访问通达信、ECB、新浪、东方财富或中证指数。

## 开发工具

- `frontend/vite-plugin-fastapi.js`：把 `/api` 代理到 `FASTAPI_URL`，默认 `http://127.0.0.1:28473`。
- `scripts/devserver.py`：安装前端依赖、启动两个进程、等待健康检查、退出时清理子进程。`--build-only` 只构建前端。
- `scripts/fastapi-vue/buildhook.py`：Hatch 自定义构建钩子，在 wheel 构建前运行 Vite 并把 `app/frontend-build/**` 加入产物。
- `alembic.ini`：`uv run alembic upgrade head` 可用。运行时也会自动执行同一套迁移。

## 边界

- 行情覆盖 A 股、ETF、LOF、A 股指数、道琼斯、S&P 500、纳斯达克、恒生、美元指数、离岸人民币、人民币/港币、美元/瑞郎、COMEX 铜和港股中国海洋石油；不包含美股个股。海外历史区间受上游数据起点限制。
- 公司基本面与估值仅支持 A 股正股。PE、PS、ROE 按归母口径和滚动 12 个月计算，PB 按归母净资产计算，股息率按近 12 个月税前现金分红除以股价计算，财报数据以公告日为准；亏损公司的 PE 不绘制。
- eltdx 使用非商业研究许可，使用前请阅读其许可与免责声明。
- 市场状态按 A 股、美国、香港本地交易时段判断，不识别三地法定节假日。
- 自定义指数只支持数字、序列引用、`@名称`、四则运算、乘方和 `abs/min/max`，不做任意代码执行。
- 本项目仅供个人学习与研究，不构成任何投资建议。行情可能延迟、缺失或错误，请以交易所和官方数据为准。
- SQLite 适合个人单机查看，不面向多用户并发写入。
- 演示数据是确定性的合成序列，只用于离线体验和测试，不代表任何真实行情。

## 许可

代码以 MIT 许可发布。第三方组件与数据源许可见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。界面页脚保留 TradingView Lightweight Charts 的署名链接。
