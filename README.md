# QuickBlast — Blender 极速影视拍屏预览插件

[![Blender](https://img.shields.io/badge/Blender-4.2%20--%205.3%2B-orange.svg)](https://www.blender.org/)
[![License](https://img.shields.io/badge/License-GPL--3.0--or--later-blue.svg)](LICENSE)

**QuickBlast** 是一款面向 Blender 4.2 – 5.3+ 的开源独立拍屏插件（零外部依赖，开箱即用）。它通过隔离保护原场景参数、原生 Video Sequencer 合成与 NumPy 子帧采样，将“切换预览模式 → 导出预览视频 → 恢复正式渲染设置 → 叠加帧号/水印/遮幅”的繁琐流程浓缩为 **一键拍屏**。

---

## 核心特性 / Features

- **非破坏性状态保护**：拍屏前自动快照当前场景的渲染引擎（如 Cycles）、分辨率、采样、输出格式与视口叠加层，拍屏结束后无条件原样恢复。
- **一键交付预设（Presets）**：
  - `实体极速 (Solid Fast)`：Workbench + 720p H.264 MP4 + 帧号叠加
  - `每日样片 (Dailies)`：Workbench + 1080p H.264 MP4 + 四角信息叠加
  - `客户审核 (Client Review)`：EEVEE + 1080p H.264 MP4 + 信息叠加 + 半透明审核水印
  - `最终交付 (Final)`：EEVEE + 1080p ProRes MOV + 干净无叠加输出
  - 支持保存/删除自定义 JSON 预设。
- **画面信息叠加 (Burn-in / HUD)**：
  - 支持中文字体自动检测（优先 `SimHei` / `Microsoft YaHei`），四角多行自定义内容。
  - 支持动态占位符：`{project}` `{shot}` `{department}` `{artist}` `{camera}` `{focal_length}` `{frame}` `{range}` `{fps}` `{date}` `{scene}` `{timecode}`。
- **水印与遮幅参考线**：
  - 支持文本或透明 PNG 图片水印（5 方位、缩放、不透明度调节）。
  - 支持电影宽银幕遮幅（`2.39:1` / `1.85:1` / `16:9` / `4:3` / `1:1` / 自定义比例）与三分法构图网格，支持在 3D 视口内实时绘制预览及成片烧录。
- **多视图分屏对比**：支持单视图、双视图左右并排、双视图上下堆叠、四宫格分屏对比。
- **纯 NumPy 子帧动态模糊**：不依赖 Pillow/第三方 FFmpeg，利用 Blender 原生子帧求值与 NumPy 浮点和混合（支持 2–8 次采样与自定义快门角度）。
- **自动版本递增**：自动生成 `_v001.mp4`、`_v002.mp4`，避免误覆盖审片版本；支持音频轨道直通合流与一键播放最近输出视频。

---

## 安装方法 / Installation

1. 下载 Release 压缩包 `QuickBlast-v1.0.0.zip`（或克隆本仓库并打包 `quickblast/` 目录）。
2. 打开 **Blender**（支持 `4.2` ~ `5.3+`）。
3. 进入 `编辑 (Edit) → 偏好设置 (Preferences) → 插件 (Add-ons)`，点击右上角下拉菜单选择 **从磁盘安装 (Install from Disk...)** 并选中 `QuickBlast-v1.0.0.zip`。
4. 勾选启用 **Render: QuickBlast**。
5. 在 3D 视口按 **`N`** 键打开侧边栏，切换到 **`QuickBlast`** 标签页即可使用。

---

## 打包发布 / Build Release ZIP

```bash
python scripts/build_release.py
```

生成的安装包位于 `dist/QuickBlast-v1.0.0.zip`。
