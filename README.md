# Apple Health Data Analyzer

一键解析 Apple Health 导出数据，生成交互式可视化网页 + 结构化分析摘要。

**零依赖** — 纯 Python 标准库，无需 `pip install` 任何包。

## 功能

- 高效解析百万行级 Apple Health XML（SAX 流式解析，内存友好）
- 生成 14 个交互式图表的可视化 Dashboard（Chart.js）
- 自动计算健康指标统计并生成文本摘要，可直接喂给任意 AI 分析
- 自动识别中英文导出文件（`导出.xml` / `export.xml`）

## 截图

![Dashboard Preview](screenshot.png)

## 使用方法

### 1. 导出 Apple Health 数据

iPhone → 健康 App → 右上角头像 → 拉到最下面 → **导出所有健康数据** → 解压 zip

### 2. 运行脚本

将 `apple_health_analyzer.py` 放入解压后的 `apple_health_export` 文件夹（与 `导出.xml` 同级），然后运行：

```bash
cd apple_health_export
python apple_health_analyzer.py
```

### 3. 查看结果

脚本会生成 3 个文件：

| 文件 | 说明 |
|------|------|
| `dashboard.html` | 浏览器打开，交互式可视化图表 |
| `health_summary.txt` | 结构化文本摘要，可直接复制给 AI 分析 |
| `health_data.json` | 完整 JSON 数据，供程序进一步处理 |

## 支持的健康指标

| 类别 | 指标 |
|------|------|
| 活动 | 步数、距离、爬楼层数、活动卡路里、运动时间 |
| 心脏 | 心率（静息/步行/全天范围）、HRV、VO2 Max |
| 呼吸 | 血氧 SpO2、呼吸频率 |
| 睡眠 | 总时长、深睡/浅睡/REM 分期 |
| 身体 | 体重、BMI、体脂率、腕温 |
| 环境 | 户外日照时间、环境音量 |
| 运动 | 步行/跑步/骑行/徒步等运动记录详情 |
| 其他 | 活动目标达成率、步行稳定性、6分钟步行测试 |

## 可视化图表

Dashboard 包含以下图表，颜色编码直观标示达标（绿）/ 警告（黄）/ 异常（红）：

- 每周平均步数
- 静息心率趋势
- 心率范围（最高/平均/最低）
- 心率变异性 HRV
- 血氧饱和度 SpO2
- 睡眠时长 + 睡眠分期
- VO2 Max 趋势
- 运动时间
- 活动目标达成率
- 活动卡路里
- 日照时间
- 呼吸频率
- 体重变化

## AI 分析

`health_summary.txt` 是纯文本格式的结构化健康数据摘要，可以直接复制粘贴给任意 AI 助手（ChatGPT、Gemini、Claude、本地 LLM 等），让 AI 分析你的健康状况并给出建议。

## 系统要求

- Python 3.6+
- 无第三方依赖

## 隐私说明

所有数据处理完全在本地完成，不会上传任何健康数据到网络。生成的 `dashboard.html` 仅引用 CDN 上的 Chart.js 库用于图表渲染，不传输任何用户数据。

## License

MIT
