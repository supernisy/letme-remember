# Observability spec — 口径前置与总览响应预算

## MODIFIED Requirements

### Requirement: SLO 指标卡片自带计算口径
四张 SLO 指标卡片 SHALL 在折叠态直接展示计算式（如「覆盖率 = 有来源链条目 / 总活跃条目」「蒸馏成功率 = 已入库蒸馏 / 蒸馏总数（N/M）」），用户无需展开即可理解指标怎么算；展开后仍 SHALL 提供分子分母明细与行动建议。

#### Scenario: 不展开也能看懂口径
- **WHEN** 用户首次打开 SLO 指标页（未点击任何卡片）
- **THEN** 页面上出现各指标的计算式文本

## ADDED Requirements

### Requirement: 总览接口响应预算
`GET /api/overview` SHALL 在 400ms 内返回（本机、739 条记忆规模），以便页面首屏判定区不必长时间停留在「加载中」。实现上允许对既有耗时探测结果做短时缓存，但缓存 SHALL NOT 超过 5 秒，避免状态长期失真。

#### Scenario: 首屏不再卡在加载态
- **WHEN** 浏览器打开总览页并等待 400ms
- **THEN** 健康判定与类型分布已渲染，不再显示「加载中…」

### Requirement: 召回服务状态探测有缓存
常驻召回服务的端口探测结果 SHALL 缓存不超过 5 秒；端口连不上时 SHALL 依据状态文件区分「空闲自退/正常关闭」与「异常」。

#### Scenario: 连续刷新不重复付探测成本
- **WHEN** 客户端在 3 秒内连续请求两次 `/api/overview`
- **THEN** 第二次耗时显著低于第一次（不重复付出端口探测超时）
