# 零抖动四元数动捕重定向与本地视频动捕接入指南

适用于将 **Mixamo FBX**、**Bandai Namco BVH**、**Ubisoft LAFAN1 BVH** 或 **RGB MoCap 导出 FBX** 稳定、高速、无翻转地重定向到 Tripo 41 骨动漫角色。

---

## 1. 通用四元数重定向 4 条核心原则

1. **根骨落位 `Hip`**：Tripo 41 骨中 `Pelvis` 往往只挂双腿、`Waist` 挂在 `Hip` 下，因此源骨架 `Hips` 必须映射到 `Hip` 而非 `Pelvis`。
2. **规范基准算对齐矩阵 `R_align`（杜绝 180° 背面翻转）**：
   - Mixamo 锁死 **Rest 静态 T-Pose** 计算对齐矩阵；
   - Bandai / LAFAN1 BVH 保持标准 Z-Up 恒等基准；
   - **绝不拿第 1 帧动作姿态算 `R_align`**，否则开场人物转身或弯腰会导致整段动作上下/前后倒置。
3. **全三轴 Swing + Roll 补偿 & 末端父骨继承**：
   - 大臂/小臂锁前向拇指轴、大腿/小腿锁前向膝盖弯曲平面，避免单轴 `rotation_difference` 丢失轴向滚转；
   - 末端骨（`Head`、`L/R_Hand`、`L/R_ToeBase`）统一继承父骨（`NeckTwist01`、`L/R_Forearm`、`L/R_Foot`）的 T→A 补偿矩阵，彻底根治 60° 折腕外翻与膝盖拧巴。
4. **父到子逐帧解算 + 四元数半球连续性锁定**：
   - 严格按层级从根到梢写入每一帧；
   - 写关键帧前检查 `if q.dot(prev_q) < 0: q = -q`，避免插值中途 360° 抽搐翻转。

---

## 2. `TmpRetarget` 空场景百倍加速技巧（必用！）

### 坑点
如果直接在几百 MB 的重场景（含大量古建、植被、体积雾、EEVEE 灯光）里跑逐帧重定向，几千次 `view_layer.update()` 会反复触发整张重场景的 depsgraph 重算，导致**一个人重定向耗时 5～10 分钟**。

### 解法（耗时直接降到 2～4 秒/人）
重定向期间把源骨架和目标骨架临时挂到一个全新的空场景：
```python
orig_scene = bpy.context.window.scene
tmp_scene = bpy.data.scenes.new("TmpRetarget")
tmp_scene.collection.objects.link(src_rig)
tmp_scene.collection.objects.link(dst_rig)
bpy.context.window.scene = tmp_scene
try:
    # 在几乎零开销的空场景里跑逐帧解算与打帧
    run_retarget_loop(src_rig, dst_rig)
finally:
    bpy.context.window.scene = orig_scene
    bpy.data.scenes.remove(tmp_scene)
```

---

## 3. 动捕重定向肩锁保底（`clavicle_assist`）

- 真实人体动捕（如 RGB MoCap 或高质量光学动捕）抬手时通常自带 `LeftShoulder / RightShoulder`（映射到 `L/R_Clavicle`）抬升；
- 部分轻量或老动捕（如某些 Mixamo 循环）锁骨几乎不动，高举手臂仍会压塌肩窝。
- **最佳实践**：重定向模块提供可选参数 `clavicle_assist=True`：
  - 仅在大臂相对下垂方向抬升超过 **55°** 时介入；
  - 仅在源锁骨自身抬升不足目标比例时补齐差额（补偿上限封顶 **20°**），保证不与真实动捕锁骨数据打架、不超限穿衣领。

---

## 4. 站立对话防“芭蕾踮脚 + 不倒翁摇晃”

很多 `Standing_Idle` 类动捕直接套到动漫角色上会出现两个穿帮：脚尖翘起/踩空像跳芭蕾、待机呼吸晃动太大导致配角或对话主角左右摇摆。

### 实测有效参数
1. **换掉深蹲式待机**：优先选重心平稳的 `Breathing_Idle` 类动作，避开重心大幅上下蹲的 `Standing_Idle_02`。
2. **下肢贴地锁稳**：将 `L_Foot / R_Foot / L_ToeBase` 旋转幅度压至 `0.0`（脚掌完全平贴地面），`Hip / L_Thigh / R_Thigh / L_Calf / R_Calf` 波动阻尼压至 `0.05`。
3. **上身围绕均值姿态阻尼**：对 `Waist / Spine01 / Spine02 / Clavicle / Upperarm` 不归零到僵硬 T-Pose，而是围绕整段动作的**均值四元数姿态**缩放到 `0.22～0.30` 倍，既保留自然微呼吸，又彻底消除晃成不倒翁的廉价感。
4. **贴地校准**：基于动作第 1 帧评估后世界网格最低顶点 `zmin` 调整父空物体 Z 偏移，绝不靠目测或 `dimensions.z` 估算。

---

## 5. 本地离线视频动捕接入清单（8GB 显存友好）

当复杂打斗、结印、闪身落地等动作靠手 K 或老 Mixamo 库不够自然时，推荐用开源桌面端视频动捕 **RGB MoCap（`toyxyz/toyxyz_RGBMocap`）**：

- **显存适配**：RTX 4070 8GB 显存开启 **Low-memory mode** 后，ExMR 峰值约 3.9 GB、FlowHMR 约 2.8 GB，可与 Blender 预览共存。
- **硬盘预留**：完整运行环境 + 模型权重约需 40～60 GB，建议安装到空间充足的数据盘。
- **导出对接要点**：
  1. 勾选 **Foot and palm contact correction**（足部/手掌接触校正），源头消除滑步；
  2. 精细手势（结印、握剑）可选开 HaMeR 手部精修；
  3. 导出通用 **Mixamo 骨骼 `.fbx`**，直接喂给 `retarget.py`（搭配 `TmpRetarget` 空场景加速）即可无缝驱动 Tripo 41 骨动漫角色。
