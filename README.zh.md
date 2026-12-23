[English](README.md) | [Türkçe](README.tr.md) | **简体中文** | [हिन्दी](README.hi.md) | [Español](README.es.md) | [العربية](README.ar.md) | [Français](README.fr.md) | [বাংলা](README.bn.md) | [Português](README.pt.md) | [Bahasa Indonesia](README.id.md) | [Deutsch](README.de.md) | [日本語](README.ja.md) | [License](LICENSE)

# 光学平台

免费的 Blender 插件：先在虚拟光学平台上搭建光路，看清光会走向哪里，再动手搭建真实装置。激光、透镜、反射镜、光栅、干涉和衍射，均按真实尺寸在三维视图中实时计算，界面支持 12 种语言。

![光学平台](docs/images/cover.jpg)

> **试用版。** 在正式发布之前，我们正在寻找从事光学工作的人来试用。请完成 [10 分钟试用](docs/TRIAL.md)（英文），并[告诉我们结果](https://github.com/n2elixai/optical-table/issues/new/choose)，即使一切正常也请反馈。来自 Windows 和 Linux 的反馈，以及与真实装置的对比，对我们帮助最大。

| | |
|---|---|
| ![干涉](docs/images/interferometer.png) 干涉 | ![衍射](docs/images/diffraction.png) 衍射 |
| ![相机和功率计](docs/images/spectrometer.png) 相机和功率计 | ![可打印的布局图](docs/images/layout-plan.png) 可打印的布局图 |

**测试情况：** 在 macOS 上用 Blender 4.2 LTS 和 5.3 测试；在 Windows 和 Linux 上只运行过自动测试，还没有人实际查看过界面。结果已与教科书公式和[文献中的 24 个系统](literature/COMPARISON.md)（英文）对比；尚未与实测装置对比。

## 安装

1. 从[发布页面](https://github.com/n2elixai/optical-table/releases)下载 `optical_table-0.12.0.zip`，不要解压。
2. 在 Blender 中：Edit > Preferences > Get Extensions > 右上角箭头 > **Install from Disk**，选择该文件。
3. 在三维视图中按 **N**，打开 **Optics** 选项卡。用顶部带地球图标的列表选择语言。

## 开始使用

1. 点击 **新建光学平台**，选择空平台或现成示例，例如 **反射镜 + 透镜**。
2. 添加元件：元件会放在离三维游标最近的孔位上。
3. 用 **G** 移动，用 **R Z** 旋转，光线会实时更新。**对齐到孔位** 可把元件对齐到 25 mm 的孔距。
4. 输入数据手册中的尺寸，不要使用缩放（S）。
5. 在 **结果** 中查看屏幕上的位置、光斑大小、功率和光程。

完整说明书：[English](README.md) · [Türkçe](README.tr.md)

## 未包含的内容

- 透镜和反射镜边缘的衍射；只有光阑会产生衍射。
- 很大的衍射角：计算采用傍轴近似。
- 由透镜像差引起的干涉条纹。
- 玻璃内部的吸收。

本译文尚未经母语者审校。[提出修改建议](https://github.com/n2elixai/optical-table/issues/new/choose)。

## 许可证

GPL-3.0-or-later，见 [LICENSE](LICENSE)。附带的玻璃数据为 CC0（refractiveindex.info）。本插件与 Blender 及任何元件制造商均无关联。
