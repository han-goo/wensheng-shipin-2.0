# 文生视频 3.0 · 一句话分镜与三视图出片

输入 **“小岚在海边奔跑，15 秒，竖屏”**，可以得到起跑、沿岸跟拍、减速三个五秒镜头。只需脚本时，把结果粘贴到 Muse 即可。已有角色正面、正侧面和背面三张图时，还能逐镜检查人物外观，只重做出现偏差的片段。

[查看 15 秒完整脚本](./examples/character-lock-longform.md) · [三视图操作指南](./docs/studio.md) · [技能入口](./SKILL.md)

## 选一种用法

| 目标 | 做法 | 需要准备 |
|---|---|---|
| 写脚本 | 在助手里启用技能，输入一句话 | 无需图片、Python 或密钥 |
| 用 Muse 等工具手动出片 | `plan` 导出分镜，`run --manual` 分步导入、验收、拼接 | 三张图、Python、FFmpeg，生成工具由你操作 |
| 自动生成并检查 | 确认分镜后用 `run --execute` 调用万相和千问 | 同上，另需阿里云百炼北京地域的业务空间与密钥，会传图并可能计费 |

## 安装

为保留旧版的安装路径和调用方式，仓库地址和技能名继续使用 `2.0`、`wensheng-shipin-v2`。已安装的用户可在原目录更新。新安装可在助手的技能目录执行以下命令。

```bash
git clone https://github.com/han-goo/wensheng-shipin-2.0.git wensheng-shipin-v2
cd wensheng-shipin-v2
```

启用技能后试一句“橘猫趴在窗台上晒太阳”。助手会补齐场景、运镜、节拍、声音、风格、一致性和限制。还可以查看[橘猫](./examples/cat.md)、[手表](./examples/product.md)和[雨夜街道](./examples/city-rain.md)示例。

## 三视图快速开始

下面的命令只在本地建档和写分镜。使用 Python 3.11 或更高版本，将三张图片放进 `inputs/` 后在仓库根目录执行。

```bash
python -m pip install -r requirements.txt
python -m scripts.studio plan projects/海边 "小岚在海边奔跑，15秒，竖屏" --name 小岚 --front inputs/front.png --side inputs/side.png --back inputs/back.png
```

打开 `projects/海边/分镜.txt` 预览。准备出片时先安装 FFmpeg 和 ffprobe，再按[手动验收或自动生成步骤](./docs/studio.md)运行。CLI 目前按单人、每镜 2–5 秒设计。多人剧本仍可用技能编写。

## 如何减少角色变化

1. **建档**。保存三图副本、特征和文件摘要。文件校验后，由人或视觉模型核对三张图是否确实展示同一人的三个角度。
2. **先看关键帧**。自动生成每一镜都附上正侧背原图。第二镜起再带上上一镜通过检查的尾帧，用来接续动作和光线。关键帧未通过时不提交该镜视频。
3. **再看视频**。抽出首、中、尾帧，对照原图和关键帧，检查脸型、发型、衣着、体型、配饰以及前后镜头的衔接。证据不足时暂停，避免自动放行。
4. **局部重做**。如果只有第二镜的衣服变色，可用 `retake projects/海边 2 --video-only` 保留关键帧。全部镜头通过后才拼接，旧版本保留在本地。

三视图能提供更多角度的约束，**无法保证每一帧都一致**。模型可能误判，抽帧也有盲区。交付前请完整回放，检查转身、遮挡、口型和声音。更多方法见[人物一致性](./references/character-consistency.md)和[接续与拼接](./references/continuity-and-stitching.md)。

## 验证与贡献

安装上述依赖后可运行离线测试。测试只用合成素材和模拟服务，不需要真实模型密钥。欢迎提交问题、用例或改进。

```bash
python -B -m unittest discover -s evals -v
python -B -m unittest discover -s tests -v
```

[在线评测](./evals/README.md)另行检查文本脚本的完整性和重复生成相似度。它不衡量视频人物识别准确率。

本项目可独立使用。只需要基础短片脚本时也可参考[文生视频 1.0](https://github.com/han-goo/danju-wensheng-shipin-jiaoben)。项目代码采用 [MIT 许可](./LICENSE)。
