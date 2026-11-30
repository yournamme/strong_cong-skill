# 骨骼形变与蒙皮权重精修实战（Tripo 41 骨 / AI 自动绑骨）

本文记录在 Blender 4.5 LTS 中处理 AI 自动绑骨 3D 动漫角色时，反复出现且最容易误诊的 6 类形变问题与已验证解法。

---

## 1. 抬手肩膀塌陷 / 消失（最经典翻车）

### 实测根因（三因叠加，锁骨占大头）
1. **锁骨没跟着抬（约 60%）**：
   - 在 Tripo 41 骨体系中，肩头与三角肌区域常有 **900～1,700 个顶点**绑在 `L/R_Clavicle` 上；
   - 更反直觉的是：`L/R_Upperarm` 本身顶点组往往是 **0 个顶点**，整个大臂顶点全绑在子骨 `UpperarmTwist01` 与 `UpperarmTwist02` 上。
   - 如果动画或 IK 只旋转 `Upperarm` 抬高 90°+，把 `Clavicle` 锁死在 `0°` 不动，大臂就会硬生生**反折进僵死的肩壳里**，形成明显凹坑，视觉上就像“肩膀消失了”。
2. **未开保体积蒙皮（约 25%）**：
   - 默认 `Armature` 修改器 `use_deform_preserve_volume = False`（线性混合蒙皮 LBS），大角度抬臂或扭臂时顶点向骨轴塌缩（糖果纸效应）。
3. **自动权重边界断崖 + 缺乏肩臂柔化（约 15%）**：
   - `Spine02 ↔ Clavicle ↔ UpperarmTwist01` 交界处权重跳变生硬，高举时袖根极易起死折发黑。

### 完整根治方案（底模 + 驱动双层同步）
- **驱动层（肩肱节律 Scapulohumeral Rhythm）**：
  - 程序化 `arm()` 或 IK 解算前，先算手腕目标相对肩部静止点的抬升角 `elevation`（相对下垂方向 `-up`）：
    - 抬臂 `0°→45°`：锁骨平滑跟抬 `0°→6°`；
    - 抬臂 `45°→150°`：锁骨继续平滑跟抬至最大 `22°~24°`（上限封顶防止穿入衣领/脖子）；
    - 旋转轴为 `(rest_tip - clav_head).cross(up).normalized()`，并转回锁骨局部基准坐标系写入 `clav.rotation_quaternion` 且做四元数半球连续性检查。
- **底模层**：见配套脚本 [scripts/fix_tripo_shoulder.py](../scripts/fix_tripo_shoulder.py)：
  - 开启保体积蒙皮（**务必配合下面第 2 节检查胸肋脏权重**）；
  - 仅在肩袖过渡带做权重柔化（归一化、每顶点 ≤4 骨、严格排除 `Head / Neck / 脸部形态键`）；
  - 在 `Armature` 后添加局部遮罩版 `CORRECTIVE_SMOOTH`（`LENGTH_WEIGHTED` / `BIND` / `factor=0.45~0.55` / `iterations=5` / `use_only_smooth=True`），并绑定 `Shoulder_CorrectiveMask`（脸、发、手掌权重为 `0`）。

---

## 2. 开保体积后 135°~155° 极限高举“胸口鼓气囊”

### 根因
Dual Quaternion（`use_deform_preserve_volume = True`）遇到**大片胸肋/胸肌顶点同时混有 `Spine02` 和 `UpperarmTwist01` 权重**，且大臂旋转超过 120° 时，会出现经典的四元数体积膨胀，把胸腔侧面顶出一个球状气囊。

### 排查命令（只读验证包围盒）
```python
for gname in ('Spine02', 'R_Clavicle', 'R_UpperarmTwist01', 'R_UpperarmTwist02'):
    gid = mesh.vertex_groups[gname].index
    pts = [to_rig @ v.co for v in mesh.data.vertices
           if any(g.group == gid and g.weight > 0.1 for g in v.groups)]
    print(gname, len(pts), min(p.z for p in pts), max(p.z for p in pts))
```
如果发现 `UpperarmTwist01` 向下延伸到胸肋中下部（明显低于腋窝高度）或向内延伸到前胸中心线附近，说明存在严重的躯干混权。

### 修复思路
1. **先剥离胸肋脏权重**：按空间位置（低于腋下阈值且位于肩关节内侧的胸廓顶点）把 `UpperarmTwist01/02` 权重平滑转移回 `Spine02` / `Spine01`，再重新归一化；
2. 必要时对 1-ring 平滑执行 **3~6 轮受控迭代**（仅在肩窝外侧三角肌过渡带，不扩散进胸腹与领口），比单轮 1-ring 更能揉平 `Clavicle ↔ UpperarmTwist01` 的权重台阶；
3. 跑完后必看 `155°` 双臂过顶高举图，确认胸廓轮廓完全平顺不鼓包。

---

## 3. 举手时下身裙摆 / 长衫侧摆跟着飞起

### 根因
AI 自动绑骨大多在 **A-Pose** 下按几何距离分配权重：古风长裙、广袖或宽衣摆两侧距离下垂的手腕/小臂很近，导致裙摆边缘顶点被错误刷上 `L/R_Forearm`、`L/R_UpperarmTwist02` 或 `L/R_Hand` 权重。平时下垂看不出来，一举手裙子侧边就横着飞起来。

### 排查与修复
- 过滤所有位于**腰部（`Waist` / `Pelvis`）以下**、却带有任何手臂骨骼（`Upperarm* / Forearm* / Hand`）权重的顶点；
- 将这些非法手臂权重清零，按剩余腿/骨盆权重（`Pelvis / Waist / L_Thigh / R_Thigh`）重新归一化（若清零后无剩余权重则回退到最近的 `Pelvis / Thigh` 骨）。

---

## 4. `UpperarmTwist01 / 02` 扭转骨层级防坑（严禁正向叠转！）

在 Tripo 41 骨结构中，常见父子链是：
```text
Clavicle → Upperarm → UpperarmTwist01 → UpperarmTwist02 → Forearm
```
**关键陷阱**：`UpperarmTwist01` 已经是 `Upperarm` 的子骨，天然**继承 100% `Upperarm` 旋转**！
- **绝对不要**盲目给 `UpperarmTwist01` 加正向 `COPY_ROTATION`（那会导致 150%~200% 双倍拧麻花，直接把袖子拧断！）；
- 若要让肩根少拧、肘部补足，正确数学关系是让 `UpperarmTwist01` 沿自身局部纵轴做 **负向反向减扭**（例如 `-0.45 × twist`），再让 `UpperarmTwist02` 补回 `+0.45 × twist`，并且务必先通过 0° / 90° / 135° 旋转测试确认局部纵轴（通常为局部 Y 轴）方向无误，否则优先保持原生继承链并用保体积 + 局部平滑兜底。

---

## 5. 长颈鹿脖子（单骨硬仰 > 35°）

### 根因
抬头看高空目标时，如果直接把整段俯仰角（例如 45°）全塞给 `NeckTwist01` 或 `Head` 单根骨头，脖子会被拉长变形、下巴像断掉一样戳出去。

### 正确做法
- 将视线俯仰与左右偏航按解剖比例拆分：
  - `NeckTwist01` 承担 **35%**
  - `Head` 承担 **65%**
- 两者合计仰角封顶控制在 **约 19°～22°**；需要更高仰视感时，靠略微后仰 `Spine02`（3°～6°）和调低机位完成，不要硬掰脖子。

---

## 6. 手腕 150° 反折 / 外翻

### 常见两类诱因
1. **程序化 `rotate_to` 向量写反**：手掌骨朝向目标向量（如“掌心朝前推光球”）若未基于静止姿态真实掌面法线和指尖轴拟合正交标架，极易导致手腕向手背方向反折 150°。
   - **解法**：从静止网格中提取 `L/R_Hand` 权重 > 0.5 的顶点做 PCA（`np.linalg.eigh(np.cov(xyz.T))`），精确算出静止掌面法线 `normal` 与指尖方向 `finger`，用该刚体标架求解目标掌心朝向与指尖朝向，同时锁定手腕绕前臂轴的 Roll。
2. **重定向漏掉末端继承**：见 [retargeting-and-mocap.md](./retargeting-and-mocap.md) 中的 `INHERIT_COMP_PARENT` 规则。
