# 羊了个羊：星球 · 自动通关

微信小程序《羊了个羊：星球》里两个小游戏的本地自动化通关工具。**纯截图识别 + 模拟输入**，不注入、不修改游戏、不碰网络协议。

| 小游戏 | 玩法 | 成绩 |
|---|---|---|
| **合了个十** | 16×10 数字棋盘，框选矩形使数字和为 10 即消除，限时 2 分钟 | 稳定 108–133 分，曾登顶榜首 |
| **砖了个砖** | 10×14 图标棋盘，把整串砖推入空格，撞上同图案即双双消除 | 140 块全清，实测 20 秒 |

<p align="center">
  <img src="docs/heleshi-128.jpg" width="230" alt="合了个十：128 分登顶">
  <img src="docs/heleshi-run.jpg" width="500" alt="运行中的控制台与棋盘">
</p>
<p align="center">
  <sub>左：128 分登顶结算　·　右：运行中，控制台与棋盘互不干扰</sub>
</p>

## 特性

- **无侵入**：只做窗口截图和鼠标事件，进程零注入、零 hook
- **全自适应**：窗口大小、DPI、缩放都不用配，棋盘位置每局现算
- **安全护栏**：识别不确定就停手不点，星币不足停在商店，不会乱点
- **依赖极轻**：只用 `numpy` / `opencv-python` / `pillow`，不需要 GPU、不需要视觉大模型

## 快速开始

```bash
pip install -r requirements.txt
```

1. 微信里打开《羊了个羊：星球》，进入对应小游戏的棋盘界面
2. 双击对应目录下的 `play.bat`

两个脚本都会先校验识别结果（每种图案必须凑成整数对），确认无误才动手；否则打印原因直接退出。

## 目录

```
.
├── heleshi/                 # 合了个十：数字 OCR + 求解 + 拖拽
│   ├── bot.py               #   截图 / 网格 / 模板 OCR / 求解 / 输入
│   ├── round.py             #   单局流程：长规划 + 扫尾
│   ├── autoplay.py          #   一键入口：页面状态机 + 开局 + 打完
│   ├── runner.py            #   按钮识别与点击
│   ├── setsize.py           #   窗口尺寸统一（可选）
│   ├── bench.py             #   求解策略对比
│   ├── templates.npz        #   1–9 数字模板（9 类）
│   ├── now.png              #   模板来源帧，可用 build_templates 重建
│   ├── play.bat             #   双击入口
│   └── resize.bat           #   只统一窗口尺寸，不开局
│
└── zhuangzhuang/            # 砖了个砖：图标聚类 + 推砖 DFS（基于开源项目改造）
    ├── run.py               #   一键入口：校验 + 调用求解
    ├── play.bat             #   双击入口
    ├── README.md            #   改造说明
    └── vendor/zlgz/         #   改造后的求解器（MIT，见 ATTRIBUTION）
```

## 技术要点

### 合了个十

- **截图**：`PrintWindow(PW_RENDERFULLCONTENT)`，窗口被遮挡、被命令行盖住都不影响
- **网格**：白色方块投影找 10 列 / 16 行中心线；稀疏棋盘退化为橙色底板包围盒推算
- **识别**：二值化取字形包围盒 → 归一化 20×20 → 与 9 类模板最近邻，实测最差距离 0.035
- **求解**：枚举全部子矩形（列压缩 + 滑动窗口），**最小面积优先 + 随机重启**，20 秒约 1700 次试验
- **输入**：`PostMessage` 投递拖拽，**物理鼠标指针不动**，你可以同时用电脑

### 砖了个砖

- **识别**：图标外接框紧裁 → 24×24 → LAB 去均值 → 余弦距离聚类（不用 DINOv2）
- **求解**：整盘 DFS 搜到空盘，140 块 70 步，200ms 内出解
- **输入**：真实鼠标（方块交互只认真实事件，`PostMessage` 不生效）

细节见 [`heleshi/`](heleshi) 与 [`zhuangzhuang/README.md`](zhuangzhuang/README.md)。

## 注意事项

- **运行期间不要动鼠标**（砖了个砖尤其如此），脚本会抢占指针
- **合了个十每局消耗 200 星币**，砖了个砖同样有消耗和每日次数上限
- 换微信号后小程序窗口尺寸会变，脚本自动适配，但**不要在对局途中拖窗口**
- 分数受棋盘随机性影响，同一套参数不保证每局满分

## 免责声明

本项目仅供**学习与研究**用途（计算机视觉、搜索算法、Windows 输入模拟）。自动游玩可能违反游戏用户协议，存在账号风险，请在遵守相关条款的前提下自行判断是否使用。作者不对使用后果负责。

## License

MIT，详见 [LICENSE](LICENSE)。

`zhuangzhuang/vendor/zlgz/` 派生自 [Kevin-HYX/zhuanlegezhuan-solver](https://github.com/Kevin-HYX/zhuanlegezhuan-solver)（MIT），改造点见 [zhuangzhuang/ATTRIBUTION.md](zhuangzhuang/ATTRIBUTION.md)。
