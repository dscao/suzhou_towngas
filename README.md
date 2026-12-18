# 港华燃气 Home Assistant 集成

![港华燃气集成图标](custom_components/towngas/brand/icon.png)

通过苏州港华燃气微信 H5 网上营业厅读取：

- 账户余额
- 欠费金额
- 最近 6 期历史账单
- 上期燃气用量、费用和单价
- 当前累计燃气表读数和当前阶梯气价
- 每日用气量及最近 90 天图表数据
- 最近 6 期及本年度燃气用量、费用汇总

历史账单、用气量、表数、违约金和余额抵扣会作为传感器属性提供。

![效果图](images/6.jpg)

## 认证方式

本集成完全使用苏州港华燃气微信公众号 H5 接口，不再使用桌面网页版令牌。参考了 https://github.com/palafin02back/hztowngas 的实现。

- 配置时在 Home Assistant 页面显示微信 OAuth 二维码
- 使用手机微信扫码并确认授权
- 将授权完成后的最终跳转地址粘贴回配置页面
- 集成自动用 `authCode` 换取 `access_token` 和 `refresh_token`
- 自动获取苏州港华组织信息及该微信用户已绑定的燃气户号
- 独立定时器约每 30 分钟刷新一次令牌，并保存轮换后的 `refresh_token`
- 刷新令牌彻底失效后自动进入重新认证流程，重新扫码即可恢复

## 安装

### 手动安装

1. 将本仓库中的 `custom_components/towngas` 文件夹复制到 Home Assistant 配置目录的 `custom_components` 下。
2. 重启 Home Assistant。
3. 打开 **设置 → 设备与服务 → 添加集成**。
4. 搜索并选择 **港华燃气**。

### HACS

将本仓库作为自定义集成仓库加入 HACS，安装后重启 Home Assistant。

## 配置

首次使用前，请先在苏州港华燃气微信公众号中完成手机号验证和燃气户号绑定。本集成复用该微信用户的 H5 授权，不会代用户关注公众号或绑定户号。

1. 打开 **设置 → 设备与服务 → 添加集成**，选择 **港华燃气**。
2. 页面会显示微信授权二维码。使用手机微信扫码并确认授权。
3. 授权结束后复制最终页面的完整地址，粘贴到下一步。也可以只填写 `authCode` 或 `code` 参数。
   注意：在微信扫码授权时，手机会显示空白页，但实际已经完成了授权。此时“复制链接”粘贴到集成中就行。
4. 如果自动找到已绑定户号，直接从列表中选择要接入的燃气户号。
5. 如果绑定户号列表无法自动读取，可手工填写 H5 户号内部 ID `subsId` 和燃气户号 `subsCode`。
6. 同一个微信用户有多个户号时，可以重复添加多个集成实例。

默认设置：

- 数据刷新间隔：1800 秒
- Token 保活间隔：1800 秒
- 历史和汇总计算使用最近的燃气账单，其中“最近 6 期”汇总不包含营业费等非燃气账单

以上两个间隔可在集成选项中修改。

## 生成的数据

| 实体 | 状态 | 主要属性 |
| --- | --- | --- |
| `sensor.*_account_balance` | 账户余额，单位 CNY | 欠费金额、费用类型、户号 |
| `sensor.*_arrears` | 待缴欠费金额，单位 CNY | 是否有欠费、余额、费用类型 |
| `sensor.*_latest_bill` | 最近一期账单金额，单位 CNY | `history` 历史账单列表、账单月份、用气量、表数、未缴金额、违约金 |
| `sensor.*_bill_history` | 最近 6 期燃气用气概述，多行文本 | `summary` 用气概述、`bills` 历史账单列表、燃气账单数、最新账单月份 |
| `sensor.*_gas_meter_reading` | 当前累计燃气表读数，单位 m³，`total_increasing` | `historyBills` 最近 12 期图表数据、表号、抄表日期 |
| `sensor.*_current_gas_price` | 按累计购气量匹配的当前阶梯气价，单位 CNY/m³ | 当前阶梯、累计购气量、完整阶梯价格表 |
| `sensor.*_daily_gas_usage` | 最近一条抄表记录的每日用气量，单位 m³ | 日期、单价、起止表数、`historyDailyUsage` 最近 90 天数据 |
| `sensor.*_previous_gas_usage` | 最近一期账单用气量，单位 m³ | 账单月份、本期表数、上期表数 |
| `sensor.*_previous_gas_cost` | 最近一期账单费用，单位 CNY | 未缴金额、违约金、余额抵扣、结清状态 |
| `sensor.*_previous_gas_unit_price` | 最近一期最高阶梯单价，单位 CNY/m³ | 阶梯明细、加权平均单价、单价来源 |
| `sensor.*_recent_year_gas_usage` | 最近 6 期燃气用量合计，单位 m³ | 账单期数、账单月份 |
| `sensor.*_recent_year_gas_cost` | 最近 6 期燃气费用合计，单位 CNY | 账单期数、账单月份 |
| `sensor.*_current_year_gas_usage` | 最近 6 期中当前年份的燃气用量合计，单位 m³ | 年份、账单期数、账单月份 |
| `sensor.*_current_year_gas_cost` | 最近 6 期中当前年份的燃气费用合计，单位 CNY | 年份、账单期数、账单月份 |

“上期燃气单价”在账单跨阶梯时显示账单中最后一个实际使用的阶梯单价。完整阶梯拆分和按费用除以用气量得到的加权平均单价保存在实体属性中。

## 能源页与历史账单图表

“燃气表读数”使用 `gas` 设备类型、`m³` 单位和 `total_increasing` 状态类型，可以直接加入 Home Assistant 能源页的天然气用量。

“当前气价”使用 `CNY/m³`，可以在能源页配置燃气费用时选择该实体作为实时价格来源。

“燃气表读数”的 `historyBills` 属性包含最近 12 期账单，字段与杭州版一致，包括：

```text
yrMonth, currReading, lastReading, amount, chrgSum,
lastRecordDate, currRecordDate, feetype, state
```

可用于支持属性数据的图表卡片显示历史用气量、账单金额和表数变化。

### 历史账单图表

使用 ApexCharts Card (HASC 中安装) 和持久化合并后的 `bill_history.bills` 数据，可显示用气量柱状图、费用折线图以及可左右拖动的刷选缩略轴：

![历史账单图表](images/1.jpg)

```yaml
type: custom:apexcharts-card
graph_span: 6y
span:
  end: month
header:
  show: true
  title: 历史燃气账单
  show_states: true
brush:
  selection_span: 12mo
  apex_config:
    xaxis:
      type: datetime
      tickPlacement: true
      labels:
        datetimeUTC: false
        format: yyyyMM
series:
  - entity: sensor.gang_hua_ran_qi_bill_history
    name: 用气量
    type: column
    unit: m³
    yaxis_id: usage
    color: '#22C9AE'
    opacity: 0.75
    stroke_width: 0
    data_generator: |
      const bills = (entity.attributes.bills || [])
        .filter((bill) => bill.fee_type === "G")
        .map((bill) => {
          const digits = String(bill.billing_month || "").replace(/\D/g, "");
          const usage = Number(bill.gas_usage_m3);
          const amount = Number(bill.amount);

          if (
            digits.length < 6 ||
            !Number.isFinite(usage) ||
            !Number.isFinite(amount)
          ) {
            return null;
          }

          return {
            timestamp: new Date(
              Number(digits.slice(0, 4)),
              Number(digits.slice(4, 6)) - 1,
              1
            ).getTime(),
            usage,
            amount
          };
        })
        .filter(Boolean)
        .sort((a, b) => a.timestamp - b.timestamp);

      return bills.map((bill) => [bill.timestamp, bill.usage]);
  - entity: sensor.gang_hua_ran_qi_bill_history
    name: 燃气费用
    type: line
    unit: CNY
    yaxis_id: cost
    color: '#F59E0B'
    stroke_width: 3
    curve: straight
    data_generator: |
      const bills = (entity.attributes.bills || [])
        .filter((bill) => bill.fee_type === "G")
        .map((bill) => {
          const digits = String(bill.billing_month || "").replace(/\D/g, "");
          const usage = Number(bill.gas_usage_m3);
          const amount = Number(bill.amount);

          if (
            digits.length < 6 ||
            !Number.isFinite(usage) ||
            !Number.isFinite(amount)
          ) {
            return null;
          }

          return {
            timestamp: new Date(
              Number(digits.slice(0, 4)),
              Number(digits.slice(4, 6)) - 1,
              1
            ).getTime(),
            usage,
            amount
          };
        })
        .filter(Boolean)
        .sort((a, b) => a.timestamp - b.timestamp);

      return bills.map((bill) => [bill.timestamp, bill.amount]);
  - entity: sensor.gang_hua_ran_qi_bill_history
    name: 用气量概览
    type: line
    unit: m³
    color: '#22C9AE'
    stroke_width: 1
    curve: straight
    show:
      in_chart: false
      in_brush: true
      in_header: false
      in_legend: false
    data_generator: |
      const bills = (entity.attributes.bills || [])
        .filter((bill) => bill.fee_type === "G")
        .map((bill) => {
          const digits = String(bill.billing_month || "").replace(/\D/g, "");
          const usage = Number(bill.gas_usage_m3);
          const amount = Number(bill.amount);

          if (
            digits.length < 6 ||
            !Number.isFinite(usage) ||
            !Number.isFinite(amount)
          ) {
            return null;
          }

          return {
            timestamp: new Date(
              Number(digits.slice(0, 4)),
              Number(digits.slice(4, 6)) - 1,
              1
            ).getTime(),
            usage,
            amount
          };
        })
        .filter(Boolean)
        .sort((a, b) => a.timestamp - b.timestamp);

      return bills.map((bill) => [bill.timestamp, bill.usage]);
yaxis:
  - id: usage
    min: 0
    decimals: 1
    opposite: false
    apex_config:
      title:
        text: 用气量 m³
  - id: cost
    min: 0
    decimals: 2
    opposite: true
    apex_config:
      title:
        text: 费用 CNY
apex_config:
  chart:
    height: 320
    toolbar:
      show: false
  legend:
    show: false
  xaxis:
    type: datetime
    tickPlacement: true
    labels:
      datetimeUTC: false
      format: M月
  tooltip:
    shared: true
    intersect: false
    x:
      format: yyyy-MM
    custom: |
      EVAL:function({ dataPointIndex, w }) {
        const names = w.globals.seriesNames;
        const usageIndex = names.indexOf("用气量");
        const costIndex = names.indexOf("燃气费用");

        const usage = (w.globals.series[usageIndex] || [])[dataPointIndex];
        const cost = (w.globals.series[costIndex] || [])[dataPointIndex];

        const timestamp =
          (w.globals.seriesX[usageIndex] || [])[dataPointIndex] ??
          (w.globals.seriesX[costIndex] || [])[dataPointIndex];

        if (timestamp == null) {
          return "";
        }

        const date = new Date(timestamp);
        const month =
          date.getFullYear() +
          "-" +
          String(date.getMonth() + 1).padStart(2, "0");

        const format = (value, digits, unit) =>
          value == null || !Number.isFinite(Number(value))
            ? "—"
            : Number(value).toFixed(digits) + unit;

        return `
          <div style="padding:8px 10px;min-width:155px">
            <div style="font-weight:600;margin-bottom:6px">${month}</div>

            <div style="display:flex;justify-content:space-between;gap:20px">
              <span style="color:#22C9AE">用气量</span>
              <strong>${format(usage, 2, " m³")}</strong>
            </div>

            <div style="display:flex;justify-content:space-between;gap:20px;margin-top:4px">
              <span style="color:#F59E0B">燃气费用</span>
              <strong>${format(cost, 2, " 元")}</strong>
            </div>
          </div>
        `;
      }
  plotOptions:
    bar:
      columnWidth: 65%
grid_options:
  rows: auto
section_mode: false
```

### 历史账单表格（Flex Table Card）

安装 HACS 前端卡片 **Flex Table Card** 后，可以直接将持久化合并后的 `bill_history.bills` 展开为可排序、可固定表头并在卡片内部滚动的账单表格：

![历史账单表格](images/2.jpg)

```yaml
type: custom:flex-table-card
title: 历史燃气账单
entities:
  - sensor.gang_hua_ran_qi_bill_history
sort_by: month-
max_height: 480px
freeze_row: 1
columns:
  - name: 账期
    id: month
    data: bills
    modify: x.billing_month || ""
  - name: 用气量 (m³)
    data: bills
    align: right
    modify: 'x.gas_usage_m3 != null ? Number(x.gas_usage_m3).toFixed(1) : "-"'
  - name: 费用 (CNY)
    data: bills
    align: right
    modify: 'x.amount != null ? Number(x.amount).toFixed(2) : "-"'
  - name: 单价 (CNY/m³)
    data: bills
    align: right
    modify: >-
      x.unit_price_cny_per_m3 != null ?
      Number(x.unit_price_cny_per_m3).toFixed(2) : "-"
```

### 每日用气图表

“每日用气量”从 `/gasConsumption/queryNbuserRecordreport` 读取 NB 远传表日抄表记录。集成首次读取最近 90 天，之后每 6 小时更新一次，并按日期合并到持久化历史中，最多保留最近 365 天。实体属性 `historyDailyUsage` 只输出最近 90 天，供图表卡片使用：

![每日用气图表](images/3.jpg)

```yaml
type: custom:apexcharts-card
graph_span: 90d
span:
  end: day
header:
  show: true
  title: 每日用气量
  show_states: true
brush:
  selection_span: 7d
  apex_config:
    xaxis:
      type: datetime
      tickPlacement: true
      labels:
        datetimeUTC: false
        format: yyyyMM
series:
  - entity: sensor.gang_hua_ran_qi_daily_gas_usage
    name: 每日用气量
    type: column
    unit: m³
    color: '#38BDF8'
    opacity: 0.8
    show:
      in_brush: true
    data_generator: |
      return (entity.attributes.historyDailyUsage || [])
        .map((row) => {
          const value = Number(row.gas_usage_m3);
          const time = new Date(row.date + "T00:00:00").getTime();
          return Number.isFinite(value) && Number.isFinite(time)
            ? [time, value]
            : null;
        })
        .filter(Boolean);
yaxis:
  - id: usage
    min: 0
    decimals: 2
apex_config:
  chart:
    height: 320
  xaxis:
    type: datetime
    labels:
      datetimeUTC: false
      format: MM-dd
  tooltip:
    x:
      format: yyyy-MM-dd
grid_options:
  rows: auto
hours_12: false
```

使用前请把实体 ID 替换为实际的 `daily_gas_usage` 实体。某些传统表或未授权户号可能不提供日抄表数据，此时传感器保留已有缓存；没有缓存时状态为未知。

### 每日用气表格（Flex Table Card）

安装 Flex Table Card 后，可以直接把 `daily_gas_usage` 实体的 `historyDailyUsage` 属性展开为最近 90 天的每日用气表格，并按日期倒序显示：

![每日用气表格](images/4.jpg)

```yaml
type: custom:flex-table-card
title: 每日用气量
entities:
  - sensor.gang_hua_ran_qi_daily_gas_usage
sort_by: day-
max_height: 480px
freeze_row: 1
columns:
  - name: 日期
    id: day
    data: historyDailyUsage
    modify: 'x.date || ""'

  - name: 用气量 (m³)
    data: historyDailyUsage
    align: right
    modify: 'x.gas_usage_m3 != null ? Number(x.gas_usage_m3).toFixed(2) : "-"'

  - name: 单价 (CNY/m³)
    data: historyDailyUsage
    align: right
    modify: 'x.unit_price_cny_per_m3 != null ? Number(x.unit_price_cny_per_m3).toFixed(2) : "-"'

  - name: 当日费用 (CNY)
    data: historyDailyUsage
    align: right
    modify: '(x.gas_usage_m3 != null && x.unit_price_cny_per_m3 != null) ? (Number(x.gas_usage_m3) * Number(x.unit_price_cny_per_m3)).toFixed(2) : "-"'
```

其中“当日费用”由日用气量乘以单价估算，仅用于图表展示，不替代燃气账单金额。

## 历史账单持久化

集成使用 Home Assistant 的本地 `Store` 为每个配置条目单独保存历史账单，文件位于 `.storage` 目录下。每次成功读取账单后会：

- 按账单月份、费用类型和账单 ID 合并新旧数据
- 新数据优先，同时保留旧账单中仍然有效的阶梯明细和表数日期
- 最多保留最近 36 条账单记录
- Home Assistant 重启后自动加载缓存
- 历史账单接口暂时失败时继续使用缓存数据

`bill_history` 传感器的 `bills` 属性最多提供最近 36 条记录；燃气表读数的 `historyBills` 属性继续以最近 12 条记录适配历史图表。删除集成配置条目时，对应的账单缓存也会一并删除。

每日用气使用独立的 `.storage/towngas.<entry_id>_daily_usage` 文件，按日期去重合并，最多保留最近 365 天。Home Assistant 重启后从该文件恢复，历史接口短时失败时继续提供缓存数据。删除集成配置条目时，日用量缓存也会一并删除。

## 系统维护窗口

每天北京时间（CST）23:30–次日 00:30 为港华燃气系统维护窗口。在此期间：

- 已有上一次数据时，集成跳过全部业务数据请求
- 协调器直接返回上一次完整快照，传感器保持原读数
- 历史账单和每日用气缓存不会丢失
- Token 保活定时器不受维护窗口影响，仍按配置周期刷新

如果 Home Assistant 恰好在维护窗口内首次启动、尚未取得任何历史数据，集成仍会尝试完成一次初始读取，以免新配置的实体为空。

“历史账单”传感器使用综合平均单价生成最近 6 期概述，例如：

```text
202612：3.02/m³ x 38.0m³ = ￥114.76
202610：3.02/m³ x 29.0m³ = ￥87.58
```

如果希望仪表盘稳定显示为多行，可以使用 Markdown 卡片：

```yaml
type: markdown
content: |
  ### 最近 6 期用气概述
  {{ state_attr('sensor.towngas_bill_history', 'summary') }}
```

## 令牌失效与重新认证

`access_token` 的短期有效时间由 OAuth 响应中的 `expires_in` 决定。集成同时通过独立定时器持续刷新 `refresh_token`，以降低刷新令牌因长期闲置而失效的概率。

如果网络暂时不可用，保活任务会保留现有令牌并在下个周期重试。如果服务端明确判定 `refresh_token` 失效，Home Assistant 会提示需要重新认证，重新展示二维码并扫码确认即可。

安全提示：`access_token` 和 `refresh_token` 均等同账户登录凭证。集成不会在日志中输出令牌，诊断信息也会隐藏令牌及户号标识。

## 从旧版升级

旧版桌面网页版令牌不能兑换为微信 H5 令牌。配置条目升级到版本 2 后，原有的桌面令牌会被移除，集成会要求重新进行微信扫码授权。授权后，已绑定的苏州户号会自动匹配。

## 限制

- 微信扫码授权必须在手机微信内完成。
- 扫码后需要把最终跳转地址粘贴回 Home Assistant；这是当前公众号 OAuth 回调方式的限制。
- 本集成是只读的，不会缴费、充值、修改户号或提交业务。
- 官网 H5 接口没有公开稳定性承诺；如果官方改版，响应字段可能需要同步更新。
