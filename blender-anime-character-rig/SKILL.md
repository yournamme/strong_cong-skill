---
name: blender-anime-character-rig
description: >-
  Blender 4.x 三渲二（3-to-2）AI 生成 3D 动漫角色（如 Tripo 41 骨 / 自动绑骨人物）的骨骼修复、蒙皮权重精修、零抖动动捕重定向（Mixamo / Bandai / LAFAN1 / RGB MoCap）、配角换装裂变、12fps 表情口型与 EEVEE Next 渲染避坑指南。当用户遇到 AI 3D 人物“抬手肩膀消失/塌陷、腋下黑折、胸口鼓包、裙摆被手带飞、手腕反折、长颈鹿脖子、踮脚飘浮、动捕重定向慢或反转抖动、换色把眼白染黑、人物没影子或发光特效投出黑影”等问题，或需要系统性打磨 Blender 动漫角色与动作管线时使用。
---

# Blender 三渲二动漫角色骨骼与动画精修指南

把 AI 生成的 3D 动漫角色（典型为 Tripo 自动绑骨 41 骨 A-Pose 单网格人物）从“勉强能站”打磨到“可稳定拍打戏与长片”的一线实战手册。所有条目均来自真实 Blender 4.5 LTS（EEVEE Next）制片踩坑与逐帧验收。

---

## 核心铁律（动任何角色 `.blend` 前必守）

1. **只读保护定稿母版**：严禁直接覆盖已验收的角色定稿 `.blend`。所有权重/骨架/材质修改一律输出到带版本号的新副本，**必须通过多角度姿态压力测试拼图肉眼验收后**才允许转正。
2. **不破坏 41 骨契约**：严禁随意增删或重命名标准骨架骨骼，保证与现有 `retarget.py`、表情驱动及历史动作 100% 兼容。
3. **脸部与头颈零污染红线**：做肩部/躯干权重平滑或添加 `Corrective Smooth` 时，必须显式排除 `Head`、`NeckTwist01/02` 与所有脸部形态键受影响顶点，严禁把二次元尖锐发丝、五官或衣领糊软。
4. **先量数据、再动代码**：遇到形变怪异，先跑只读 Blender 脚本打印目标骨骼的 `head_local / tail_local`、实际顶点组数量与坐标包围盒，**禁止盲猜权重名**（典型坑：Tripo 的 `R_Upperarm` 本身常为 **0 顶点**，大臂顶点全绑在子骨 `R_UpperarmTwist01/02` 上！）。
5. **验收必看图**：凡涉及骨骼、蒙皮、重定向、光照或阴影修复，必须渲染多角度 / 极限姿态对比拼图并逐格目检，不能只看脚本 exit 0。

---

## 症状速查表（按需查阅 `references/`）

遇到具体翻车现象时，直接查对应诊断与解法，不必一次全读：

| 画面症状 | 最高频根因 | 查阅文档 / 工具 |
|---|---|---|
| **抬手肩膀塌陷 / 消失 / 腋下凹折** | ① 锁骨 `Clavicle` 锁死未跟抬（肩头 900+ 顶点绑在锁骨）；② `preserve_volume=False` 线性塌缩；③ `Clavicle ↔ UpperarmTwist01` 权重断崖 | [rigging-and-deformation-fixes.md](./references/rigging-and-deformation-fixes.md) · [fix_tripo_shoulder.py](./scripts/fix_tripo_shoulder.py) |
| **开保体积后 135°~155° 高举胸口鼓气囊** | AI 自动绑骨把胸肋/胸肌大片顶点错刷进 `UpperarmTwist01`，双四元数高举直接顶胀胸腔 | [rigging-and-deformation-fixes.md](./references/rigging-and-deformation-fixes.md) |
| **举手时下身裙摆/衣角跟着飞起** | A-Pose 下手腕/小臂离裙侧太近，自动绑骨把裙摆顶点错刷给 `Forearm / Hand` | [rigging-and-deformation-fixes.md](./references/rigging-and-deformation-fixes.md) |
| **长颈鹿脖子 / 抬头折断感** | 整段抬头角度全压在单根 `Head` 或 `NeckTwist01` 上（>35°） | [rigging-and-deformation-fixes.md](./references/rigging-and-deformation-fixes.md) |
| **手腕 150° 反折 / 外翻拧巴** | 程序化摆臂 `hand` 向量反向，或重定向末端手骨未继承父骨 T→A 轴向补偿 | [rigging-and-deformation-fixes.md](./references/rigging-and-deformation-fixes.md) |
| **站立踮脚、脚底打滑、人物半身晃成不倒翁** | 动捕残余脚踝 pitch 未归零，或未对下肢/上身围绕均值姿态做分层阻尼 | [retargeting-and-mocap.md](./references/retargeting-and-mocap.md) |
| **重定向慢到 5~10 分钟/人，或角色 180° 翻转** | 在重场景里反复 `view_layer.update()` 触发全场景 depsgraph 重算；或拿动作帧而非规范 Rest Pose 算对齐矩阵 | [retargeting-and-mocap.md](./references/retargeting-and-mocap.md) |
| **换装改色把眼白染黑、发冠飘在头顶** | 贴图重绘按亮度筛白色时没排除脸部遮罩；头饰未绑到 `Head` 骨或未紧贴头顶顶点 | [shading-reskin-and-qa.md](./references/shading-reskin-and-qa.md) |
| **人物地上没影子，或发光能量球在地上投出大黑影** | ViewLayer 排除了 `Hero` 集合导致无间接投影；发光特效网格没关 `visible_shadow` | [shading-reskin-and-qa.md](./references/shading-reskin-and-qa.md) |
| **AI 人物说话加速变调 / 像花栗鼠** | 用 `ffmpeg atempo` 硬压配音适配短镜头，正确做法是 1.0× 原声驱动镜头时长 | [shading-reskin-and-qa.md](./references/shading-reskin-and-qa.md) |

---

## 标准排错与精修工作流（5 步闭环）

### 第 1 步：只读体检（30 秒摸清底细）
在修改任何 `.blend` 前，先用无头 Blender 读取以下 5 项基线：
- 角色总高（用**评估后世界顶点 `zmax - zmin`**，禁止用 `obj.dimensions.z` 避免骨架/空物体缩放误判）、站地 `Z=0`、朝向（统一 `-Y` 或约定朝向）。
- 骨骼总数与命名体系（确认 `Clavicle / Upperarm / UpperarmTwist01 / UpperarmTwist02 / Forearm / Hand` 实际父子链）。
- 每个肩臂顶点组的**真实非零顶点数与坐标包围盒**（一眼揪出 `Upperarm` 0 顶点、胸肋混权、裙摆混权）。
- `Armature` 修改器的 `use_deform_preserve_volume` 状态及修改器栈顺序（确保法线/描边修改器不被打乱）。

### 第 2 步：底模蒙皮与形变精修
- 按 [rigging-and-deformation-fixes.md](./references/rigging-and-deformation-fixes.md) 与 [fix_tripo_shoulder.py](./scripts/fix_tripo_shoulder.py) 执行：
  1. 清理明显跨区脏权重（胸肋上的手臂权重、裙摆上的手腕权重）；
  2. 仅对肩袖过渡带做受控权重柔化（保持归一化、单顶点 ≤4 组影响、零波及头脸形态键）；
  3. 合理开启保体积蒙皮（若胸肋仍带大量手臂混权则先清权重再开，防止高举胀胸）；
  4. 在 `Armature` 后紧接添加局部遮罩版 `CORRECTIVE_SMOOTH`（`LENGTH_WEIGHTED` + `BIND` + 羽化肩臂遮罩，头脸严格为 `0.0`），并在 `temp_override` 下调用 `correctivesmooth_bind` 验证 `mod.is_bind == True`。

### 第 3 步：动作驱动与重定向加固
- **程序化摆臂 / IK**：高举手臂超过 45° 时必须按**肩肱节律**同步平滑抬起 `L/R_Clavicle`（约 6°→24°），抬头角度拆给 `NeckTwist01 (35%) + Head (65%)` 且总仰角封顶 ~20°。
- **外部动捕重定向**（Mixamo / Bandai / LAFAN1 / RGB MoCap）：
  - 全程放进临时空场景 `bpy.data.scenes.new("TmpRetarget")` 内执行，速度可从 **5~10 分钟/人降到 2~4 秒/人**；
  - 开启温和的 `clavicle_assist` 兜底（源动捕已带锁骨抬升时不叠加打架）；
  - 静态对话镜头锁平双脚并围绕均值姿态阻尼上身。详见 [retargeting-and-mocap.md](./references/retargeting-and-mocap.md)。

### 第 4 步：极限姿态压力测试（不可跳过）
每次底模精修后，必须渲染一张 **修复前 vs 修复后** 的多姿态对比拼图，至少覆盖：
1. `45°` 前斜举
2. `90°` 侧举 / 伸手喝止
3. `135°` 高举施法 / 蓄力
4. `155°` 极限过顶高举 + 双掌前推硬扛

同时做数值断言：纯 `Head` 权重顶点在各姿态下与修复前偏差 `< 1e-6`，且修改器重新打开 `.blend` 后依然保持 `is_bind == True`。

### 第 5 步：实景镜头同帧对比验收
把精修底模放进真实镜头，保留旧帧作为上排、新帧作为下排，拼接**含局部放大的同帧对照图**，逐项过关后再决定是否转正为新母版：
- [ ] 肩线在 45°~155° 连续饱满、无凹陷黑折、无胸口鼓气囊
- [ ] 高举手臂时下身裙摆/衣摆不动不穿模
- [ ] 脸部、眼白、发丝轮廓、口型形态键完全无损
- [ ] 脚底真实踩地并带有正确地面投影，发光特效不投出黑影
- [ ] 配音为 1.0× 原速原声，无 `atempo` 变调失真

---

## 配套文件索引

- [references/rigging-and-deformation-fixes.md](./references/rigging-and-deformation-fixes.md)：肩部塌陷、胸口鼓包、裙摆扯飞、长颈鹿脖子、折腕与扭转骨层级数学细节
- [references/retargeting-and-mocap.md](./references/retargeting-and-mocap.md)：零抖动四元数重定向、TmpRetarget 空场景百倍加速、脚底防飘阻尼与 RTX 4070 本地 RGB MoCap 接入清单
- [references/shading-reskin-and-qa.md](./references/shading-reskin-and-qa.md)：8K Smart-UV 与配角裂变防染眼白、头饰绑骨、12fps 二次元拍二口型、EEVEE Next 阴影与真发光特效避坑、1.0× 配音对轨规范
- [scripts/fix_tripo_shoulder.py](./scripts/fix_tripo_shoulder.py)：可直接复用的 Blender 4.x Tripo 41 骨肩部蒙皮精修脚本模块
