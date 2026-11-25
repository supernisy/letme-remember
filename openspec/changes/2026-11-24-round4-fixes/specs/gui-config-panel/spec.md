# GUI spec — 参数面板补全与读取端点

## ADDED Requirements

### Requirement: 参数读取 API
系统 SHALL 提供 `GET /api/settings`，返回当前生效参数（配置文件与默认值合并后的结果），覆盖注入预算上限、最大召回数、新鲜度半衰期、语义混合比、被取代降权、过期降权、访问热度增益、重要度联动强度、排序乘数基准、适用人群加成、适用场景加成、蒸馏开关、模型名。模型密钥 SHALL NOT 出现在响应中，只返回「是否已配置」的布尔标记。

#### Scenario: 页面初始化读到当前值
- **WHEN** 客户端请求 `GET /api/settings`
- **THEN** 返回 200，`settings` 对象含上述 key 的当前值，且不含密钥原文

### Requirement: 参数调试页呈现 10 项参数
参数调试页 SHALL 以中文标签呈现以下 10 项：注入预算上限、最大召回数、新鲜度半衰期、被取代降权系数、过期降权系数、语义关键词混合比、访问热度增益、重要度联动强度、启用大模型蒸馏、模型选择。数值型参数 SHALL 用滑块或数字输入，布尔型 SHALL 用开关，模型选择 SHALL 用下拉。

#### Scenario: 逐项可调
- **WHEN** 用户打开参数调试页
- **THEN** 10 个中文标签全部可见，且每项都有可操作的控件（滑块 / 数字输入 / 开关 / 下拉之一）

#### Scenario: 模型下拉保留当前配置
- **GIVEN** 配置文件里的模型名不在预置列表内
- **WHEN** 用户打开参数调试页
- **THEN** 下拉中出现「当前模型名（当前配置）」选项并被选中，不会显示为空

### Requirement: 参数保存的类型与范围保护
`POST /api/settings/save` SHALL 只接受白名单内的 key，按声明类型转换；非法 key、非法类型 SHALL 返回 400 并给出逐条原因，SHALL NOT 写入配置文件；注入预算与最大召回数 SHALL 有下限保护（分别不低于 256 字节、1 条）；比例类参数 SHALL 钳制在 [0, 1]。

#### Scenario: 非法值被拒
- **WHEN** 客户端提交 `{"max_results": "abc"}`
- **THEN** 返回 400，`details` 含「参数 max_results 需要数值」，配置文件不变

#### Scenario: 越界值被钳制
- **WHEN** 客户端提交 `{"injection_budget_bytes": 10, "semantic_mix": 5}`
- **THEN** 返回 200，落盘值为 256 与 1.0

#### Scenario: 密钥不可经 HTTP 写入
- **WHEN** 客户端提交 `{"llm_key": "sk-xxx"}`
- **THEN** 返回 400，密钥不出现在配置文件中

### Requirement: 参数预览的只读形态
`GET /api/settings/preview` SHALL 返回 200；带 `query` 参数时与 POST 形态等价（Top-5 + 分值分解），不带时返回空结果与当前参数，不得返回 404。

#### Scenario: 只读探活
- **WHEN** 客户端请求 `GET /api/settings/preview`（无 query）
- **THEN** 返回 200，`results` 为空数组
