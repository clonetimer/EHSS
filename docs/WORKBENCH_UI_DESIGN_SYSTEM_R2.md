# EHSS Workbench UI Design System R2

## 视觉定位

工业工程控制台，而非通用 SaaS 管理后台。信息层级清晰、密度适中、状态明确、设备对象优先。延续 R1 深色设备工作区，但将颜色用途语义化，避免每个组件自行定义颜色。

## 颜色令牌

| Token | 用途 | 初始值 |
|---|---|---|
| `--ehss-bg-canvas` | 应用背景 | `#0d141d` |
| `--ehss-bg-shell` | 顶栏/导航 | `#121d29` |
| `--ehss-bg-panel` | 主卡片 | `#172535` |
| `--ehss-bg-raised` | 弹层/浮起区域 | `#1d3042` |
| `--ehss-bg-input` | 输入控件 | `#0e1924` |
| `--ehss-border` | 普通边框 | `#304457` |
| `--ehss-border-strong` | 强调边框 | `#49677f` |
| `--ehss-text-primary` | 主文字 | `#e8f0f6` |
| `--ehss-text-secondary` | 次级文字 | `#a8bac9` |
| `--ehss-text-muted` | 辅助文字 | `#7f94a7` |
| `--ehss-accent` | 主交互/选中 | `#55b9b0` |
| `--ehss-accent-strong` | 主按钮 | `#087d78` |
| `--ehss-info` | 信息/压力供油视觉 | `#63a9d8` |
| `--ehss-warning` | 警告 | `#d6a04f` |
| `--ehss-danger` | 故障/危险 | `#d56d70` |
| `--ehss-success` | 正常/完成 | `#55b88c` |

颜色只表达语义；状态同时提供文字、图标或形状，不仅依赖颜色。

## 排版与间距

- 字体：Inter + Microsoft YaHei + system-ui；数字/物理量优先使用等宽数字。
- 页面标题 20–24 px；面板标题 14–16 px；正文 13–14 px；辅助说明不低于 11 px。
- 基础间距 4 px；组件间距 8/12/16/24 px。
- 控件高度 34–38 px；主要操作按钮至少 38 px。
- 圆角：控件 5 px、卡片 8 px、弹层 10 px。
- 焦点轮廓 2 px，键盘导航必须可见。

## 组件状态契约

- Button：primary / secondary / quiet / danger；default / hover / active / focus / disabled / loading。
- Input/Select：default / focus / invalid / disabled；单位和范围不应只藏在 placeholder。
- Tab：active / inactive / disabled；active 状态必须与内容面板一一对应。
- Status：idle / ready / running / paused / completed / warning / failed / offline。
- Card：default / selected / warning / fault；选中状态不得只改变微弱边框色。
- Empty/Loading/Error：每个异步区都要有明确反馈和下一步操作。

## 布局规范

- 桌面端：顶栏 + 主导航 + 页面标题/操作区 + 工作区。
- 设备页：设备视图为主，部件/遥测详情为辅；分系统导航与设备视图保持关联。
- 配置页：分组导航 + 参数表单 + 固定操作区。
- 实验页：实验列表/筛选 + 结果视图；不把全部曲线堆在同一屏。
- 数据集页：生成任务、审计摘要、场景浏览分层呈现。
- 页面整体不滚动作为默认目标；内容面板按需独立滚动。小屏幕允许自然纵向滚动，禁止裁切操作。

## 可访问性与可靠性

- 所有可操作控件使用原生 button/input/select 或具备完整键盘语义。
- 不使用没有 handler 的按钮；链接必须导航到有效目标。
- Tab 初始化前校验根节点与必需面板；初始化失败显示可见错误提示。
- 不使用 ID 选择器覆盖 inactive Tab 的隐藏规则。
- 动画提供 reduced-motion 降级；动画不承担唯一状态表达。
- 数值单位、正负方向、测量/真值来源在图表和详情中明确显示。

## 设备注册表数据契约（R2-B）

每个部件至少定义：
- `id`：稳定英文 ID；
- `label`：中文名称；
- `subsystem`：所属分系统；
- `svgSelector`：设备示意图对应节点；
- `parameterGroup`：物理参数组；
- `telemetry`：可展示的 C++ 状态/诊断通道；
- `statusSource`：状态来源及其判定依据；
- `actions`：支持的真实 UI 操作；没有真实动作时只作为详情入口。

禁止把尚未建模的部件或状态显示成真实设备能力。


## 外部设计体系参考（调研依据）

本项目只借鉴设计原则和交互模式，不复制品牌资产或直接引入整套前端框架。

- [Siemens Industrial Experience](https://ix.siemens.io/docs/home/overview)：工业软件设计体系，提供设计指南、组件、图标、样式和主题；其组件分类覆盖应用框架、导航层级、布局、表单、操作、系统反馈和数据展示。
- [Siemens iX Components overview](https://ix.siemens.io/docs/components/overview)：应用框架、Tabs、Cards、Forms、Buttons、Status、Tables、KPI 等组件的组织方式，作为 EHSS 页面结构和组件目录参考。
- [Siemens iX Accessibility](https://ix.siemens.io/docs/guidelines/accessibility/overview)：参考键盘可操作性、可见焦点、颜色与文本双重状态表达、输入反馈和错误恢复原则。

采用原则：
1. iX 作为工业交互主参考，但不直接引入 React/Angular/Web Components 依赖；R1 当前为原生 HTML/CSS/JavaScript，R2 先在现有技术栈建立一致的设计令牌和组件契约。
2. 组件按 EHSS 领域对象重新命名和组合，不照搬 Siemens 品牌配色或专有视觉资产。
3. 设备状态必须同时有文字/图标表达；物理量始终显示单位；参数范围和数据来源可追溯。
