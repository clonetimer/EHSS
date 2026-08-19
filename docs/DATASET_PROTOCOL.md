# EHSS诊断数据集协议1.3

协议标识：`ehss-diagnosis-dataset/1.3`。

## 目录

```text
dataset_root/
├─ dataset_manifest.json
├─ scenario_index.csv
└─ scenarios/<scenario_id>/
   ├─ metadata.json
   └─ timeseries.csv
```

## 标签

每个场景必须记录：`scenario_id`、`split`、`experiment_id`、随机种子、参数档、故障ID/目标/模式/轮廓/起止时间/严重度。时序行记录当前活动故障ID和聚合严重度，故障发生前标记为正常。

## 测量通道

11个测量通道：位置、速度、A/B腔压力、A/B腔温度、供油压力、供油流量、阀芯位置、阀线圈电流、泵轴转速。

每个通道输出：

- `measurement_<name>`；
- `measurement_<name>_valid`；
- `measurement_<name>_updated`。

测量链支持采样保持、时延、比例/偏置、噪声、量化、漂移、丢包和卡死。

## 真值

`truth_*`仅用于标签、解释和监督学习，不应默认作为诊断算法输入。包括26维动态状态、4个阀口代数流量、泵/阀/过滤器/蓄能器/泄漏/能量诊断。

## 场景集

- 默认诊断集：27场景；
- 单激励可辨识性集：40场景；
- 设计多激励可辨识性集：120场景（13类故障×3严重度×3实验 + 3正常场景）。

`experiment_id`取值包括 `motion`、`load_probe`、`supply_probe`。
